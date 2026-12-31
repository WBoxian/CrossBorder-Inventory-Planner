"""Build auditable aggregates only. No invoices, addresses, or customer keys are published."""

import json
from collections import Counter, defaultdict
from dataclasses import replace
from datetime import date
from io import BytesIO
from zipfile import ZipFile

import numpy as np
import pandas as pd
from python_calamine import CalamineWorkbook

from .forecast import NAMES, forecast
from .inventory import early_gap, order, simulate
from .source import CACHE, CODES, HORIZON, MARKETS, ROOT, TRAIN, VALID, WEEKS, archive, code
from .study import MART, stamp

SITE = ROOT / "docs"
CN = {"IE": "爱尔兰", "FR": "法国", "DE": "德国", "NL": "荷兰"}


def labels(skus):
    """Display labels from year-one product descriptions, never used for prediction."""
    p = CACHE / "labels.json"
    if not p.exists():
        with ZipFile(archive()) as z:
            book = CalamineWorkbook.from_filelike(BytesIO(z.read("online_retail_II.xlsx")))
        sheet = book.get_sheet_by_index(0, load_merged_cells=False)
        counter = defaultdict(Counter)
        start, end = (date.fromisoformat(stamp(t)) for t in (0, TRAIN))
        for i, s, d, q, t, v, _, c in sheet.iter_rows():
            if (
                c in MARKETS
                and q > 0
                and v > 0
                and start <= t.date() < end
                and code(i).isdigit()
            ):
                label = " ".join(str(d).split())
                if label and label[0] not in "=+@-":
                    counter[code(s)][label] += 1
        p.write_text(
            json.dumps({k: v.most_common(1)[0][0] for k, v in counter.items()}), encoding="utf8"
        )
    names = json.loads(p.read_text(encoding="utf8"))
    return [names.get(s, s) for s in skus]


def report_weeks(panel, paths, runs):
    base = runs["base"].history
    fixed = runs["fixed"].history
    final = runs["plan"].history
    predicted = paths.pred[runs["plan"].policy.model]
    rows = []
    for i, t in enumerate(range(VALID, WEEKS)):
        for j, k in enumerate(CODES):

            def value(series, week=i, hub=j):
                return int(series[week, :, hub].sum())

            actual = value(final["actual"])
            observed = t + HORIZON <= WEEKS
            rows.append(
                {
                    "week": i + 1,
                    "date": stamp(t),
                    "hub": k,
                    "units": actual,
                    "base_miss": value(base["miss"]),
                    "fixed_miss": value(fixed["miss"]),
                    "fixed_stock2": value(fixed["opening"]) + value(fixed["closing"]),
                    "fixed_sent": value(fixed["sent"]),
                    "fixed_received": value(fixed["received"]),
                    "fixed_purchase": value(fixed["buy"]),
                    "plan_miss": value(final["miss"]),
                    "base_stock2": value(base["opening"]) + value(base["closing"]),
                    "plan_stock2": value(final["opening"]) + value(final["closing"]),
                    "sent": value(final["sent"]),
                    "received": value(final["received"]),
                    "purchase": value(final["buy"]),
                    "inbound": value(final["arrival"]),
                    "real4": int(panel.units[t : t + HORIZON, :, j].sum())
                    if observed
                    else None,
                    "base4": round(float(paths.pred["ma8"][i, :, j].sum()), 4)
                    if observed
                    else None,
                    "plan4": round(float(predicted[i, :, j].sum()), 4) if observed else None,
                    "base_error": round(
                        float(
                            np.abs(
                                paths.pred["ma8"][i, :, j]
                                - panel.units[t : t + HORIZON, :, j].sum(0)
                            ).sum()
                        ),
                        4,
                    )
                    if observed
                    else None,
                    "plan_error": round(
                        float(
                            np.abs(
                                predicted[i, :, j] - panel.units[t : t + HORIZON, :, j].sum(0)
                            ).sum()
                        ),
                        4,
                    )
                    if observed
                    else None,
                }
            )
    return rows


def projections(panel, run):
    """Decide week 105 before any of its transactions, using the ending pipeline."""
    rule = run.policy
    path = forecast(panel.units, WEEKS, WEEKS + 1)
    pred = path.pred[rule.model][0]
    hand = run.state.hand + run.state.inbound[0]
    scheduled = run.state.inbound[1:]
    transit = sum(scheduled, start=np.zeros_like(hand))
    first, gap = early_gap(hand, scheduled, pred.round(2))
    target, buy = order(hand + transit, pred, path.sigma[0], panel.abc, rule, run.cap)
    demand = run.history["actual"].sum(0)
    lost = run.history["miss"].sum(0)
    names = labels(panel.sku)
    records = []
    for i, sku in enumerate(panel.sku):
        for j, hub in enumerate(CODES):
            records.append(
                {
                    "sku": sku,
                    "name": names[i],
                    "hub": hub,
                    "segment": str(panel.abc[i] + panel.xyz[i]),
                    "quantity": int(demand[i, j]),
                    "lost": int(lost[i, j]),
                    "on_hand": int(hand[i, j]),
                    "in_transit": int(transit[i, j]),
                    "forecast": round(float(pred[i, j]), 2),
                    "reorder_to": int(target[i, j]),
                    "request": max(0, int(target[i, j] - hand[i, j] - transit[i, j])),
                    "buy": int(buy[i, j]),
                    "unit_retail": round(float(panel.price[i]), 4),
                    **{
                        f"due_{w}": int(arrival[i, j]) for w, arrival in enumerate(scheduled, 1)
                    },
                    "first_gap": int(first[i, j]),
                    "gap": int(gap[i, j]),
                }
            )
    return records


def experiments(panel, paths, base, final):
    """Sensitivity only. Never reselect the locked policy using these results."""
    grid = []
    for lead in (1, 3, 5):
        for cover in (4, 6, 8):
            controls = simulate(panel, paths, replace(base, lead=lead, cover=cover)).metrics(
                panel.price
            )
            for cross in (0.05, 0.15, 0.30):
                trial = simulate(
                    panel, paths, replace(final, lead=lead, cover=cover, cross=cross)
                ).metrics(panel.price)
                keys = (
                    "fill",
                    "lost",
                    "stock",
                    "cross_ship",
                    "units_ordered",
                    "cap",
                    "cross_cap",
                )
                grid.append(
                    {
                        "lead": lead,
                        "cover": cover,
                        "cross": round(cross * 100),
                        "base": {k: controls[k] for k in keys},
                        "plan": {k: trial[k] for k in keys},
                    }
                )
    return grid


def publish(panel, lock, summary, paths, runs):
    SITE.mkdir(exist_ok=True)
    hist = runs["plan"].history
    forecast_rows = []
    for i, t in enumerate(range(VALID, WEEKS - HORIZON + 1)):
        observed = panel.units[t : t + HORIZON].sum((0, 2))
        values = {"date": stamp(t), "actual": int(observed.sum())}
        for name, series in paths.pred.items():
            values[name] = round(float(np.abs(observed - series[i].sum(1)).sum()), 5)
        forecast_rows.append(values)
    week = report_weeks(panel, paths, runs)
    buy = projections(panel, runs["plan"])
    for name, rows in (("weekly", week), ("orders", buy), ("forecast", forecast_rows)):
        df = pd.DataFrame(rows)
        if name == "weekly":
            df["real4"] = df["real4"].astype("Int64")
        df.to_csv(MART / (name + ".csv"), index=False, lineterminator="\n")
    grid = experiments(panel, paths, runs["base"].policy, runs["plan"].policy)
    pd.json_normalize(grid, sep="_").to_csv(
        MART / "scenarios.csv", index=False, lineterminator="\n"
    )
    lanes = hist["lanes"].sum(0).tolist()
    pd.DataFrame(lanes, columns=CODES, index=CODES).to_csv(
        MART / "lanes.csv", index_label="from_hub", lineterminator="\n"
    )
    data = {
        "hubs": CN,
        "weeks": week,
        "lanes": lanes,
        "fixed_lanes": runs["fixed"].history["lanes"].sum(0).tolist(),
        "test": summary,
        "asof": stamp(WEEKS),
        "eta": stamp(WEEKS + runs["plan"].policy.lead),
        "caseGrid": grid,
        "models": NAMES,
        "validation": lock["scores"],
        "errors": forecast_rows,
        "fields": list(buy[0]),
        "orders": [list(r.values()) for r in buy],
    }
    payload = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    (SITE / "data.js").write_text(
        "window.PLANNER=" + payload + ";\n", encoding="utf8", newline="\n"
    )
