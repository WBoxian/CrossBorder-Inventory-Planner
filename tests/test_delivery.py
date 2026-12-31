"""Check all public outputs independently of raw transactions, including Power Query data."""

import json
import re
import zlib
from base64 import b64decode
from itertools import product
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pandas as pd
import pytest

from planner.bi import package
from planner.metrics import SLUG, TABLES
from planner.publish import SITE
from planner.study import LOCK, MART

summary = json.loads((MART / "results.json").read_text("utf8"))
site = json.loads(
    (SITE / "data.js")
    .read_text("utf8")
    .strip()
    .removeprefix("window.PLANNER=")
    .removesuffix(";")
)
report = summary["results"]


def test_reconcile_public_results_with_forecasts():
    assert summary == site["test"]
    assert 0 < summary["cohort"]["test"] <= summary["source"]["test_market_units"]
    lock = json.loads(LOCK.read_text("utf8"))
    assert lock["chosen"] == report["plan"]["policy"]
    assert lock["baseline"] == report["base"]["policy"]
    assert lock["scores"] == site["validation"]
    assert sum(summary["source"]["filter"].values()) == summary["source"]["source_rows"]
    f = pd.read_csv(MART / "forecast.csv")
    assert f.date.nunique() == len(f) == 23
    pd.testing.assert_frame_equal(pd.DataFrame(site["errors"]), f, check_dtype=False)
    for model, scores in summary["scores"].items():
        assert f[model].sum() / f.actual.sum() == pytest.approx(scores["sku"]["wape"])
    weekly = pd.read_csv(MART / "weekly.csv")
    pd.testing.assert_frame_equal(pd.DataFrame(site["weeks"]), weekly, check_dtype=False)
    assert len(weekly) == 26 * 4 == len(weekly[["week", "hub"]].drop_duplicates())
    assert not weekly[weekly.week > 23].real4.notna().any()
    for key in ("base", "plan"):
        assert weekly[key + "_error"].sum() / weekly.real4.sum() == pytest.approx(
            summary["scores"][report[key]["policy"]["model"]]["lane"]["wape"]
        )


def test_network_flows_and_mart():
    w = pd.DataFrame(site["weeks"])
    assert report["base"]["units_ordered"] == report["fixed"]["units_ordered"]
    for k in ("base", "fixed", "plan"):
        assert w.units.sum() == report[k]["demand"]
        assert w[k + "_miss"].sum() == report[k]["lost"]
        assert w[k + "_stock2"].sum() / 52 == pytest.approx(report[k]["stock"])
        assert 1 - w[k + "_miss"].sum() / w.units.sum() == pytest.approx(report[k]["fill"])
        assert report[k]["position_peak"] <= report[k]["cap"]
        if k == "base":
            continue
        pre = "fixed_" if k == "fixed" else ""
        assert w[pre + "purchase"].sum() == report[k]["units_ordered"]
        sent = w.groupby("week")[pre + "sent"].sum()
        assert sent.sum() == report[k]["cross_ship"]
        assert sent.max() <= report[k]["cross_cap"]
        assert sent.equals(w.groupby("week")[pre + "received"].sum())
        lanes = np.array(site[pre + "lanes"])
        assert np.trace(lanes) == 0
        hubs = w.groupby("hub").sum(numeric_only=True).loc[list(site["hubs"])]
        np.testing.assert_array_equal(lanes.sum(1), hubs[pre + "sent"])
        np.testing.assert_array_equal(lanes.sum(0), hubs[pre + "received"])
    csv = pd.read_csv(MART / "lanes.csv", index_col=0)
    assert list(csv.index) == list(csv.columns) == list(site["hubs"])
    np.testing.assert_array_equal(csv, site["lanes"])
    assert (
        w.groupby("week").inbound.sum()
        == w.groupby("week").purchase.sum().shift(3, fill_value=0)
    ).all()


def test_order_snapshot():
    o = pd.read_csv(MART / "orders.csv", dtype={"sku": str})
    pd.testing.assert_frame_equal(
        pd.DataFrame(site["orders"], columns=site["fields"]), o, check_dtype=False
    )
    assert (
        len(o) == o[["sku", "hub"]].drop_duplicates().shape[0] == 4 * summary["cohort"]["skus"]
    )
    assert (o.request == (o.reorder_to - o.on_hand - o.in_transit).clip(lower=0)).all()
    assert (o.due_1 + o.due_2 == o.in_transit).all()
    assert (
        o.quantity.sum() == report["plan"]["demand"] and o.lost.sum() == report["plan"]["lost"]
    )
    assert (o.buy <= o.request).all() and (o.buy >= 0).all()
    assert (o.on_hand + o.in_transit + o.buy).sum() == report["plan"]["cap"]
    assert not o.name.str.match(r"^\s*[=+@\-\t]").any()
    assert o.sku.str.fullmatch("[0-9]{5}[A-Z]*").all()
    assert ((o.first_gap == 0) == (o.gap == 0)).all()
    assert o.first_gap.between(0, 3).all()
    # Independent check using maximum cumulative deficit, including previous lost sales.
    observed = np.maximum.reduce(
        [
            o.forecast / 4 - o.on_hand,
            o.forecast / 2 - o.on_hand - o.due_1,
            o.forecast * 0.75 - o.on_hand - o.in_transit,
        ]
    )
    np.testing.assert_array_equal(o.gap, np.ceil(np.maximum(observed, 0) - 1e-9))


def test_grid_includes_main_plan():
    actual = pd.read_csv(MART / "scenarios.csv")
    pd.testing.assert_frame_equal(
        pd.json_normalize(site["caseGrid"], sep="_"), actual, check_dtype=False
    )
    assert set(zip(actual.lead, actual.cover, actual.cross, strict=True)) == set(
        product((1, 3, 5), (4, 6, 8), (5, 15, 30))
    )
    default = next(
        x for x in site["caseGrid"] if (x["lead"], x["cover"], x["cross"]) == (3, 6, 15)
    )
    for policy in ("base", "plan"):
        for k, v in default[policy].items():
            assert v == report[policy][k]
    assert (actual.groupby(["lead", "cover"]).base_fill.nunique() == 1).all()


def unpack(archive):
    config = {}
    with ZipFile(archive) as z:
        assert z.testzip() is None
        assert f"{SLUG}.pbip" in z.namelist()
        for name in z.namelist():
            assert ".pbi" not in Path(name).parts and ".." not in Path(name).parts
            raw = z.read(name).decode("utf8")
            assert not re.search(
                r"[A-Z]:\\\\|/Users/|File\.Contents|Web\.Contents|localhost", raw, re.I
            )
            config[name] = json.loads(raw) if name != "README.txt" else raw
    model = config[f"{SLUG}.SemanticModel/model.bim"]["model"]
    for table in model["tables"]:
        key = next(k for k, v in TABLES.items() if table["name"] == v)
        code = table["partitions"][0]["source"]["expression"]
        packed = re.search('FromText\\("([A-Za-z0-9/+=]+)"', code[1]).group(1)
        assert (
            zlib.decompress(b64decode(packed, validate=True), wbits=-15)
            == (MART / (key + ".csv")).read_bytes()
        )
        code[1] = code[1].replace(packed, "<csv>")
    return config


def test_powerbi_rebuild_embedded_data_and_bindings(tmp_path):
    out = tmp_path / "powerbi.zip"
    package(out)
    config = unpack(out)
    assert config == unpack(SITE / (SLUG + ".zip"))
    tables = config[f"{SLUG}.SemanticModel/model.bim"]["model"]["tables"]
    fields = {
        t["name"]: {f["name"] for group in ("columns", "measures") for f in t[group]}
        for t in tables
    }
    assert set(fields) == set(TABLES.values())
    root = f"{SLUG}.Report/definition/pages/"
    pages = config[root + "pages.json"]["pageOrder"]
    assert len(pages) == 3
    for p in pages:
        page = config[root + p + "/page.json"]
        kinds = []
        for name, obj in config.items():
            if not name.startswith(root + p + "/visuals/"):
                continue
            pos = obj["position"]
            assert (
                pos["x"] + pos["width"] <= page["width"]
                and pos["y"] + pos["height"] <= page["height"]
            )
            vis = obj["visual"]
            kinds.append(vis["visualType"])
            for projection in vis.get("query", {}).get("queryState", {}).values():
                for x in projection["projections"]:
                    col = next(iter(x["field"].values()))
                    assert col["Property"] in fields[col["Expression"]["SourceRef"]["Entity"]]
        assert kinds.count("cardVisual") == 4 and "tableEx" in kinds
        assert sum(k.endswith("Chart") for k in kinds) == 2
