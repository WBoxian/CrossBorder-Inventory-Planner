"""Integer replenishment allocations and one-hop cross-fulfilment."""

from dataclasses import dataclass

import numpy as np
from ortools.graph.python import min_cost_flow

# Relative lane friction in IE/FR/DE/NL order; illustrative points, never money.
LANE = np.array([[0, 3, 3, 3], [3, 0, 2, 2], [3, 2, 0, 1], [3, 2, 1, 0]], dtype=np.int64)


def apportion(request, available):
    """Largest remainder with stable item/hub tie-breaks, never over-order."""
    total = int(request.sum())
    if available < 0 or (request < 0).any():
        raise ValueError("Invalid allocation")
    if total <= available:
        return request.copy()
    grants, residue = np.divmod(request * int(available), total)
    n = int(available - grants.sum())
    if n:
        grants.flat[np.argsort(-residue.ravel(), kind="stable")[:n]] += 1
    return grants


@dataclass
class Flow:
    sent: np.ndarray
    received: np.ndarray
    lanes: np.ndarray


def redirect(spare, shortage, capacity, *, greedy=False):
    """Maximize same-week units met, then minimize lane points at that flow."""
    if spare.shape != shortage.shape or spare.shape[1] != len(LANE):
        raise ValueError("Expected one row per product with four markets")
    if (
        capacity < 0
        or np.any(spare < 0)
        or np.any(shortage < 0)
        or np.any((spare > 0) & (shortage > 0))
    ):
        raise ValueError("Surplus and shortage must be nonnegative and disjoint")
    result = Flow(np.zeros_like(spare), np.zeros_like(spare), np.zeros_like(LANE))
    if not capacity:
        return result
    # Every SKU has its own nodes. No flow can silently substitute products.
    sku, src, dst = np.nonzero((spare[:, :, None] > 0) & (shortage[:, None, :] > 0))
    if not len(sku):
        return result
    if greedy:
        # Compare with an ordinary nearest-lane-first queue under the same quota.
        for k in np.argsort(LANE[src, dst], kind="stable"):
            i, a, b = sku[k], src[k], dst[k]
            units = min(
                spare[i, a] - result.sent[i, a],
                shortage[i, b] - result.received[i, b],
                capacity,
            )
            result.sent[i, a] += units
            result.received[i, b] += units
            result.lanes[a, b] += units
            capacity -= units
            if not capacity:
                break
        return result
    send = sku * 4 + src
    take = sku * 4 + dst
    sources = np.unique(send)
    sinks = np.unique(take)
    g = min_cost_flow.SimpleMinCostFlow()
    origin = spare.size
    dest = origin + 1
    g.add_arcs_with_capacity_and_unit_cost(
        np.full_like(sources, origin),
        sources,
        spare.ravel()[sources],
        np.zeros_like(sources),
    )
    g.add_arcs_with_capacity_and_unit_cost(
        sinks, np.full_like(sinks, dest), shortage.ravel()[sinks], np.zeros_like(sinks)
    )
    arcs = g.add_arcs_with_capacity_and_unit_cost(
        send, take, np.minimum(spare[sku, src], shortage[sku, dst]), LANE[src, dst]
    )
    g.set_node_supply(origin, int(capacity))
    g.set_node_supply(dest, -int(capacity))
    if g.solve_max_flow_with_min_cost() != g.OPTIMAL:
        raise RuntimeError("Cross-fulfilment solver did not finish; refusing partial metrics")
    flow = g.flows(arcs)
    np.add.at(result.sent, (sku, src), flow)
    np.add.at(result.received, (sku, dst), flow)
    np.add.at(result.lanes, (src, dst), flow)
    return result
