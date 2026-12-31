"""Freeze on development data before generating any held-out score."""

import json
from dataclasses import asdict, replace
from datetime import date, timedelta
from hashlib import sha256

import numpy as np
import pandas as pd

from .forecast import choose, compare, forecast
from .inventory import Policy, simulate
from .panel import cohort, demand_lines
from .source import CACHE, CODES, DIGEST, ROOT, START, TRAIN, VALID, WEEKS, prepare

MART = ROOT / "data/mart"
LOCK = ROOT / "study-lock.json"


def stamp(t):
    return (date.fromisoformat(START) + timedelta(weeks=int(t))).isoformat()


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, allow_nan=False, ensure_ascii=False, indent=2) + "\n",
        encoding="utf8",
        newline="\n",
    )


def digest(items):
    return sha256("\n".join(items).encode()).hexdigest()


def inputs():
    weekly, audit, train_stats = prepare()
    panel = cohort(weekly)
    # The four eligible markets, decided from the first 52 weeks only.
    if {r[0] for r in train_stats if r[2] >= 100} != {
        "France",
        "Germany",
        "Netherlands",
        "EIRE",
    }:
        raise ValueError("Market eligibility changed")
    lines = demand_lines(pd.read_csv(CACHE / "lines.csv", dtype={"sku": str}), panel.sku)
    return panel, lines, audit


def select(panel):
    # The scoring loop has no reference to a test-week demand observation.
    dev = replace(panel, units=panel.units[:VALID])
    paths = forecast(dev.units, TRAIN, VALID)
    scores = compare(dev.units, paths)
    name = choose(scores)
    grid = []
    for safety in ("flat", "abc"):
        for reserve in (0, 0.5, 1.0, 2.0):
            rule = Policy(name, 0.15, reserve, safety)
            r = simulate(dev, paths, rule).metrics(panel.price)
            grid.append(
                {
                    "policy": asdict(rule),
                    "fill": r["fill"],
                    "lost": r["lost"],
                    "stock": r["stock"],
                    "lane_points": r["lane_points"],
                }
            )
    chosen = min(grid, key=lambda r: (r["lost"], r["lane_points"], r["stock"]))
    return {
        "archive": DIGEST,
        "assortment_sha256": digest(panel.sku),
        "sku_count": len(panel.sku),
        "hubs": list(CODES),
        "validation": [stamp(TRAIN), stamp(VALID - 1)],
        "test": [stamp(VALID), stamp(WEEKS - 1)],
        "scores": scores,
        "grid": grid,
        "chosen": chosen["policy"],
        "baseline": asdict(Policy("ma8")),
    }


def validate(lock, actual):
    def match(left, right):
        if isinstance(left, dict):
            return left.keys() == right.keys() and all(
                match(v, right[k]) for k, v in left.items()
            )
        if isinstance(left, list):
            return len(left) == len(right) and all(
                match(x, y) for x, y in zip(left, right, strict=True)
            )
        if isinstance(left, float):
            return np.isclose(left, right, atol=1e-7, rtol=1e-6)
        return left == right

    if not match(lock, actual):
        raise ValueError(
            "Validation differs from study-lock.json. Investigate before evaluating."
        )


def policies(base, final):
    return {
        "base": base,
        "forecast": replace(final, cross=0),
        "share": replace(base, cross=final.cross),
        "greedy": replace(final, greedy=True),
        "plan": final,
    }


def stress(panel, paths, base, final):
    rows = []
    for key, levels in (
        ("lead", (1, 3, 5)),
        ("cover", (4, 6, 8)),
        ("cross", (0.05, 0.15, 0.30)),
    ):
        for level in levels:
            pair = {}
            for name, rule in (("base", base), ("plan", final)):
                scoped = (
                    rule if name == "base" and key == "cross" else replace(rule, **{key: level})
                )
                m = simulate(panel, paths, scoped).metrics(panel.price)
                pair[name] = {k: m[k] for k in ("fill", "lost", "stock", "cross_ship")}
            rows.append(dict(factor=key, value=level, **pair))
    return rows


def run(lock, panel, lines, audit):
    base, final = Policy(**lock["baseline"]), Policy(**lock["chosen"])
    paths = forecast(panel.units, VALID, WEEKS)
    scores = compare(panel.units, paths)
    runs = {k: simulate(panel, paths, pol) for k, pol in policies(base, final).items()}
    reports = {k: r.metrics(panel.price, lines) for k, r in runs.items()}
    summary = {
        "source": audit,
        "cohort": {
            "skus": len(panel.sku),
            "train": int(panel.units[:TRAIN].sum()),
            "valid": int(panel.units[TRAIN:VALID].sum()),
            "test": int(panel.units[VALID:].sum()),
            "positive_weeks": int((panel.units[:TRAIN] > 0).sum()),
            "train_cells": panel.units[:TRAIN].size,
        },
        "scores": scores,
        "results": reports,
        "sensitivity": stress(panel, paths, base, final),
    }
    return summary, paths, runs


if __name__ == "__main__":
    panel, lines, audit = inputs()
    selected = select(panel)
    if LOCK.exists():
        validate(json.loads(LOCK.read_text(encoding="utf8")), selected)
    else:
        write_json(LOCK, selected)
    print("Validation only", selected["chosen"])
