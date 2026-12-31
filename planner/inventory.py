"""Counterfactual weekly lost-sales model. Exogenous events are observed unit sales."""

from dataclasses import asdict, dataclass

import numpy as np

from .network import LANE, apportion, redirect
from .source import HORIZON, TRAIN


@dataclass(frozen=True)
class Policy:
    model: str
    cross: float = 0
    reserve: float = 0
    safety: str = "flat"
    cover: int = 6
    lead: int = 3
    greedy: bool = False

    def __post_init__(self):
        if (
            self.lead < 1
            or self.cover < 1
            or min(self.cross, self.reserve) < 0
            or self.safety not in ("flat", "abc")
        ):
            raise ValueError("Invalid replenishment policy")

    def limits(self, units):
        mean = units[:TRAIN].sum() / TRAIN
        return round(mean * self.cover), round(mean * self.cross)


def order(position, pred, sigma, abc, policy, ceiling):
    # For lead sensitivity extrapolate the same four-week rate to L+1 weeks.
    cycle = policy.lead + 1
    z = (
        np.select([abc == "A", abc == "B"], [1.25, 1.0], default=0.75)[:, None]
        if policy.safety == "abc"
        else 1.0
    )
    buffer = z * sigma * np.sqrt(cycle)
    target = np.ceil(pred * (cycle / HORIZON) + buffer - 1e-9).astype(np.int64)
    request = np.maximum(target - position, 0)
    po = apportion(request, ceiling - int(position.sum()))
    return target, po


def early_gap(hand, scheduled, prediction):
    """Earliest local shortfall and cumulative lost units before a new PO can arrive.

    The released four-week total is spread evenly across weeks. Scheduled receipts
    arrive at the beginning of each future week. A later arrival cannot undo a loss.
    """
    balance = hand.astype(float)
    first = np.zeros_like(hand)
    lost = np.zeros_like(balance)
    for week in range(len(scheduled) + 1):
        if week:
            balance += scheduled[week - 1]
        balance -= prediction / HORIZON
        first[(balance < -1e-9) & (first == 0)] = week + 1
        lost += np.maximum(0, -balance)
        balance = np.maximum(balance, 0)
    return first, np.ceil(lost - 1e-9).astype(np.int64)


@dataclass
class State:
    hand: np.ndarray
    inbound: list[np.ndarray]

    def receive(self):
        arrival = self.inbound.pop(0)
        self.hand = self.hand + arrival
        return arrival

    def transit(self):
        return sum(self.inbound, start=np.zeros_like(self.hand))


@dataclass
class Run:
    policy: Policy
    start: int
    cap: int
    cross_cap: int
    state: State
    history: dict

    def metrics(self, price, lines=None):
        h = self.history
        demand = int(h["actual"].sum())
        unfilled = int(h["miss"].sum())
        mean = (h["opening"] + h["closing"]) * 0.5
        avg = float(mean.sum() / len(mean))
        served = demand - unfilled
        m = {
            "demand": demand,
            "filled": served,
            "lost": unfilled,
            "fill": served / demand if demand else None,
            "stock": avg,
            "inventory_days": avg * 7 * len(mean) / demand if demand else None,
            "stock_retail": float((mean * price[None, :, None]).sum() / len(mean)),
            "position_peak": int(h["position"].sum((1, 2)).max()),
            "units_ordered": int(h["buy"].sum()),
            "cross_ship": int(h["received"].sum()),
            "lane_points": int((h["lanes"] * LANE).sum()),
            "cap": self.cap,
            "cross_cap": self.cross_cap,
            "policy": asdict(self.policy),
        }
        if lines is not None:
            week, sku, hub, threshold = lines
            valid = (week >= self.start) & (week < self.start + len(mean))
            key = (week[valid] - self.start, sku[valid], hub[valid])
            complete = (h["actual"] - h["miss"])[key] >= threshold[valid]
            m.update(
                lines=int(complete.size),
                whole_lines=int(complete.sum()),
                line_fill=float(complete.mean()) if complete.size else None,
            )
        return m


def initial(panel, start, policy):
    cap, _ = policy.limits(panel.units)
    planned = np.rint(panel.units[start - 13 : start].mean(0) * (policy.lead + 1)).astype(
        np.int64
    )
    hand = apportion(planned, cap)
    return State(hand, [np.zeros_like(hand) for _ in range(policy.lead)])


def simulate(panel, paths, policy, *, fixed_orders=None):
    if fixed_orders is not None and (
        fixed_orders.shape != paths.pred[policy.model].shape
        or not np.issubdtype(fixed_orders.dtype, np.integer)
        or np.any(fixed_orders < 0)
    ):
        raise ValueError("Invalid baseline purchase schedule")
    cap, cross_cap = policy.limits(panel.units)
    state = initial(panel, paths.start, policy)
    rows = []
    for i, t in enumerate(range(paths.start, paths.stop)):
        # The PO is fixed before revealing sales in this week.
        arrival = state.receive()
        opening = state.hand
        pipeline = state.transit()
        pred = paths.pred[policy.model][i]
        target, buy = order(opening + pipeline, pred, paths.sigma[i], panel.abc, policy, cap)
        if fixed_orders is not None:
            buy = fixed_orders[i]
        state.inbound.append(buy)
        position = opening + pipeline + buy
        actual = panel.units[t]
        local = np.minimum(actual, opening)
        spare = opening - local
        short = actual - local
        floor = np.ceil(pred * (policy.reserve / HORIZON)).astype(np.int64)
        flow = redirect(np.maximum(0, spare - floor), short, cross_cap, greedy=policy.greedy)
        state.hand = spare - flow.sent
        miss = short - flow.received
        if state.hand.min() < 0 or miss.min() < 0 or position.sum() > cap:
            raise RuntimeError("Infeasible inventory state")
        rows.append(
            {
                "arrival": arrival,
                "opening": opening,
                "transit": pipeline,
                "buy": buy,
                "target": target,
                "position": position,
                "actual": actual,
                "miss": miss,
                "sent": flow.sent,
                "received": flow.received,
                "lanes": flow.lanes,
                "closing": state.hand,
            }
        )
    return Run(
        policy,
        paths.start,
        cap,
        cross_cap,
        state,
        {k: np.stack([r[k] for r in rows]) for k in rows[0]},
    )
