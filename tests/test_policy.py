from dataclasses import replace

import duckdb
import numpy as np
import pandas as pd
import pytest

from planner.forecast import Forecasts, forecast, reconcile, sba, score
from planner.inventory import Policy, early_gap, order, simulate
from planner.network import LANE, apportion, redirect
from planner.panel import Panel, cohort
from planner.source import ROOT
from planner.study import validate


def test_overlap_counts_real_multiplicity():
    with duckdb.connect() as con:
        con.execute("""CREATE TABLE invoice_lines AS
        SELECT n AS source_sheet,'123456' AS invoice,'11223' AS sku,
               TIMESTAMP '2010-12-04 08:00' AS sold_at,2.5 AS price,3 AS units,'France' AS market
        FROM (VALUES (0),(0),(1)) AS tabs(n)""")
        con.execute((ROOT / "sql/orders.sql").read_text(encoding="utf8"))
        assert dict(
            con.execute("SELECT disposition,count(*) FROM tagged GROUP BY 1").fetchall()
        ) == {"kept": 2, "sheet_overlap": 1}


def test_cohort_is_frozen_on_first_year():
    df = pd.DataFrame(
        [(w, "DE" if w % 2 else "NL", "10001", 5, 75) for w in range(12)]
        + [(w, "DE" if w % 2 else "NL", "20002", 100, 1500) for w in range(55, 90)],
        columns=["week", "hub", "sku", "units", "pence"],
    )
    assert cohort(df).sku == ["10001"]
    assert cohort(df).units.sum() == 60


def test_no_future_data_in_features_or_fit():
    y = np.random.default_rng(9).poisson(3, size=(61, 6, 4))
    past = forecast(y, 52, 55)
    y[53:] = 10000
    perturbed = forecast(y, 52, 55)
    for m in past.pred:
        assert np.array_equal(past.pred[m][:2], perturbed.pred[m][:2])
    assert np.array_equal(past.sigma[:2], perturbed.sigma[:2])


def test_metrics_and_empty_series():
    x = np.zeros((30, 2, 4))
    assert not sba(x).any()
    assert score(x, x)["wape"] is None
    assert score(np.array([3, 0]), np.array([2, 2])) == {"wape": 1.0, "bias": 1 / 3}
    assert np.array_equal(reconcile(x[0], np.ones((2, 4))), np.ones((2, 4)))


def test_integer_grants_conserve_capacity():
    rng = np.random.default_rng(12)
    for _ in range(80):
        req = rng.integers(0, 80, (8, 4))
        room = int(rng.integers(0, 2000))
        grant = apportion(req, room)
        assert grant.sum() == min(room, req.sum())
        assert (grant >= 0).all() and (grant <= req).all()
        assert np.array_equal(grant, apportion(req, room))
    with pytest.raises(ValueError):
        apportion(req, -1)


def test_no_inventory_substitution_and_min_cost():
    spare = np.array([[4, 0, 4, 0], [3, 0, 0, 0]])
    shortage = np.array([[0, 0, 0, 5], [0, 0, 0, 0]])
    flow = redirect(spare, shortage, 4)
    assert flow.sent.sum() == flow.received.sum() == 4
    assert flow.lanes[2, 3] == 4
    assert (flow.lanes * LANE).sum() == 4
    assert redirect(spare, shortage, 0).lanes.sum() == 0
    assert redirect(spare, shortage, 99).lanes.sum() == 5
    assert not redirect(spare, np.zeros_like(spare), 8).sent.any()


def test_no_double_ordering_of_in_transit_stock():
    p = np.array([[3, 2, 1, 4]])
    target, buy = order(p, p * 1.0, np.zeros_like(p), np.array(["A"]), Policy("ma8"), 100)
    assert np.array_equal(target, p)
    assert not buy.any()


def mini():
    rng = np.random.default_rng(25)
    units = rng.poisson(4, size=(65, 5, 4))
    panel = Panel(
        ["1", "2", "3", "4", "5"],
        units,
        np.ones(5),
        np.array(list("ABCAB")),
        np.array(list("XYZYX")),
        units[:52].sum((0, 2)),
    )
    f = Forecasts(52, 65, {"ma8": np.full((13, 5, 4), 15.0)}, np.full((13, 5, 4), 3.0))
    return panel, f


@pytest.mark.parametrize("lead", [1, 3, 5])
def test_stock_balance_arrivals_and_decision_timing(lead):
    p, f = mini()
    policy = Policy("ma8", 0.15, lead=lead)
    r = simulate(p, f, policy)
    h = r.history
    assert not h["arrival"][:lead].any()
    np.testing.assert_array_equal(h["arrival"][lead:], h["buy"][:-lead])
    np.testing.assert_array_equal(h["opening"][1:], h["closing"][:-1] + h["arrival"][1:])
    np.testing.assert_array_equal(
        h["opening"] + h["received"] - h["sent"] - h["actual"] + h["miss"], h["closing"]
    )
    np.testing.assert_array_equal(h["sent"].sum(2), h["received"].sum(2))
    assert (h["position"].sum((1, 2)) <= r.cap).all()
    assert (h["sent"].sum((1, 2)) <= r.cross_cap).all()
    y = p.units.copy()
    y[52] = 0
    control = simulate(replace(p, units=y), f, policy)
    assert np.array_equal(h["buy"][0], control.history["buy"][0])


def test_lock_detects_drift():
    validate({"plan": 1.0}, {"plan": 1.00000002})
    with pytest.raises(ValueError):
        validate({"plan": 1.0}, {"plan": 2.0})


def test_same_po_control_and_deliveries():
    panel, paths = mini()
    base = simulate(panel, paths, Policy("ma8"))
    po = base.history["buy"]
    shared = simulate(panel, paths, Policy("ma8", 0.15), fixed_orders=po)
    for key in ("buy", "arrival", "actual", "transit"):
        np.testing.assert_array_equal(base.history[key], shared.history[key])
    assert np.array_equal(base.history["opening"][0], shared.history["opening"][0])
    assert (shared.history["closing"] <= base.history["closing"]).all()
    for invalid in (po[:-1], po.astype(float), po - 100):
        with pytest.raises(ValueError, match="baseline purchase"):
            simulate(panel, paths, Policy("ma8", 0.15), fixed_orders=invalid)


def test_shortage_before_receipt_is_not_erased_by_later_receipts():
    first, gap = early_gap(
        np.array([0, 10, 6, 0]),
        [np.array([10, 0, 1, 0]), np.array([0, 0, 0, 10])],
        np.array([8.0, 8.0, 12.0, 1.5]),
    )
    assert first.tolist() == [1, 0, 3, 1]
    assert gap.tolist() == [2, 0, 2, 1]
