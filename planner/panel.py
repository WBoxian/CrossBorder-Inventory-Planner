"""Freeze a replenishable assortment before comparing models."""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .source import CODES, TRAIN, WEEKS


@dataclass
class Panel:
    sku: list[str]
    units: np.ndarray
    price: np.ndarray
    abc: np.ndarray
    xyz: np.ndarray
    seen: np.ndarray


def cohort(weekly: pd.DataFrame) -> Panel:
    train = weekly.loc[weekly.week < TRAIN]
    agg = train.groupby("sku").agg(
        markets=("hub", "nunique"),
        active=("week", "nunique"),
        pieces=("units", "sum"),
        pence=("pence", "sum"),
    )
    agg = agg.loc[(agg.active >= 12) & (agg.markets >= 2)].sort_index()
    if agg.empty:
        raise ValueError("No eligible products")
    skus = agg.index.tolist()
    frame = weekly[weekly.sku.isin(skus)]
    index = pd.MultiIndex.from_product(
        [range(WEEKS), skus, CODES], names=["week", "sku", "hub"]
    )
    values = frame.set_index(["week", "sku", "hub"]).units.reindex(index, fill_value=0)
    y = values.to_numpy(dtype=np.int64).reshape(WEEKS, len(skus), len(CODES))
    if y.min() < 0 or y.sum() != frame.units.sum():
        raise ValueError("Lost or negative quantities in panel")
    # Previous cumulative share keeps the crossing SKU in the higher service class.
    sales = agg.pence.sort_values(ascending=False, kind="stable")
    share = ((sales.cumsum() - sales) / sales.sum()).reindex(agg.index).to_numpy()
    abc = np.select([share < 0.80, share < 0.95], ["A", "B"], default="C")
    periods = y[:TRAIN].sum(2).reshape(13, 4, -1).sum(1)
    cv = periods.std(axis=0) / periods.mean(axis=0)
    xyz = np.select([cv <= 0.5, cv <= 1.0], ["X", "Y"], default="Z")
    price = (agg.pence / agg.pieces / 100).to_numpy()
    return Panel(skus, y, price, abc, xyz, periods.sum(0))


def demand_lines(lines, skus):
    # Allocate projected fulfilled units in invoice order inside each week/sku/market.
    allowed = lines[lines.sku.isin(skus)].copy()
    allowed["end"] = allowed.groupby(["week", "sku", "hub"]).units.cumsum()
    return (
        allowed.week.to_numpy(),
        pd.Index(skus).get_indexer(allowed.sku),
        pd.Index(CODES).get_indexer(allowed.hub),
        allowed.end.to_numpy(),
    )
