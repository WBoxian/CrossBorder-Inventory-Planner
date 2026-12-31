"""Forecast next four weeks at weekly origins. All inputs end at origin - 1."""

from dataclasses import dataclass

import lightgbm as lgb
import numpy as np

from .source import HORIZON

NAMES = {
    "last4": "最近 4 周",
    "ma8": "8 周移动平均",
    "ma13": "13 周移动平均",
    "ses": "指数平滑",
    "sba": "Croston SBA",
    "lgbm": "LightGBM",
    "mix26": "分层预测 · 26 周",
    "mix39": "分层预测 · 39 周",
    "mix52": "分层预测 · 52 周",
    "mixses": "分层预测 · 指数平滑",
}
MODELS = tuple(NAMES)


def smooth(history, alpha=0.12):
    # Use a short mean to avoid anchoring on an unusually large first week.
    mean = history[:4].mean(0)
    for y in history[4:]:
        mean = mean + alpha * (y - mean)
    return mean


def sba(history, alpha=0.1):
    """Syntetos–Boylan correction to separate demand size & inter-arrival time."""
    size = np.zeros_like(history[0], dtype=float)
    gap = np.zeros_like(size)
    age = np.ones_like(size)
    for y in history:
        sale = y > 0
        gain = np.where(gap == 0, 1.0, alpha)
        size[sale] += gain[sale] * (y[sale] - size[sale])
        gap[sale] += gain[sale] * (age[sale] - gap[sale])
        age = np.where(sale, 1, age + 1)
    return (1 - alpha / 2) * size / np.maximum(gap, 1)


def features(history):
    """Pooled model across products and hubs, with network-level features."""
    n, h = history.shape[1:]
    blocks = [
        np.broadcast_to(np.arange(h), (n, h)),
        history[-1],
        np.argmax(np.concatenate([history[::-1] > 0, np.ones((1, n, h), bool)]), axis=0),
    ]
    for win in (4, 8, 13, 26):
        y = history[-win:]
        mean = y.mean(0)
        total = mean.sum(1, keepdims=True)
        blocks.extend(
            [
                mean,
                y.std(0),
                (y > 0).mean(0),
                y.max(0),
                mean / (total + 1),
                np.broadcast_to(total, (n, h)),
                np.broadcast_to(mean.mean(0), (n, h)),
            ]
        )
    return np.column_stack([x.ravel() for x in blocks])


def fit(train):
    # A label is usable only after the entire four-week target is already known.
    if len(train) < 26 + HORIZON:
        raise ValueError("Insufficient completed training windows")
    origins = range(26, len(train) - HORIZON + 1)
    x = np.vstack([features(train[:t]) for t in origins])
    y = np.concatenate([train[t : t + HORIZON].sum(0).ravel() for t in origins])
    ds = lgb.Dataset(x, label=y, categorical_feature=[0], free_raw_data=True)
    return lgb.train(
        {
            "objective": "tweedie",
            "tweedie_variance_power": 1.35,
            "learning_rate": 0.055,
            "num_leaves": 15,
            "min_data_in_leaf": 110,
            "max_bin": 63,
            "lambda_l2": 15,
            "num_threads": 3,
            "verbosity": -1,
            "seed": 42,
            "deterministic": True,
            "force_col_wise": True,
        },
        ds,
        num_boost_round=70,
    )


def reconcile(mix, base):
    # Long-run item mix reconciled to the most recent eight weeks of hub sales.
    total = mix.sum(axis=0)
    weight = np.divide(mix, total, out=np.zeros_like(mix, dtype=float), where=total > 0)
    return np.where(total > 0, weight * base.sum(0), base)


def predict(model, history):
    scale = HORIZON
    base = history[-8:].mean(0) * scale
    exp = smooth(history) * scale
    return {
        "last4": history[-4:].sum(0).astype(float),
        "ma8": base,
        "ma13": history[-13:].mean(0) * scale,
        "ses": exp,
        **{f"mix{w}": reconcile(history[-w:].sum(0), base) for w in (26, 39, 52)},
        "mixses": reconcile(exp, base),
        "sba": sba(history) * scale,
        "lgbm": np.maximum(
            0,
            model.predict(features(history), num_threads=3).reshape(history.shape[1:]),
        ),
    }


@dataclass
class Forecasts:
    start: int
    stop: int
    pred: dict
    sigma: np.ndarray


def forecast(y, start, stop):
    if not (30 <= start < stop <= len(y) + 1):
        raise ValueError("Invalid origins")
    model = fit(y[:start])
    paths = {m: [] for m in MODELS}
    sigmas = []
    for t in range(start, stop):
        history = y[:t]
        for m, f in predict(model, history).items():
            paths[m].append(f)
        sigmas.append(history[-26:].std(axis=0))
    return Forecasts(start, stop, {k: np.stack(v) for k, v in paths.items()}, np.stack(sigmas))


def score(actual, predicted):
    """Aggregate absolute unit error. Signed bias is positive for over-forecasting."""
    total = actual.sum()
    if total == 0:
        return {"wape": None, "bias": None}
    e = predicted - actual
    return {"wape": float(np.abs(e).sum() / total), "bias": float(e.sum() / total)}


def compare(y, paths):
    n = paths.stop - paths.start - HORIZON + 1
    actual = np.stack([y[t : t + HORIZON].sum(0) for t in range(paths.start, paths.start + n)])
    results = {}
    for m, f in paths.pred.items():
        results[m] = {
            "sku": score(actual.sum(2), f[:n].sum(2)),
            "lane": score(actual, f[:n]),
            "market": score(actual.sum(1), f[:n].sum(1)),
            "network": score(actual.sum((1, 2)), f[:n].sum((1, 2))),
        }
    return results


def choose(results):
    # Penalize severe systematic under-forecasting on intermittent series.
    return min(
        MODELS,
        key=lambda m: results[m]["sku"]["wape"] + 0.5 * abs(results[m]["sku"]["bias"]),
    )
