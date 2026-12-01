#!/usr/bin/env python3
"""Deterministic electricity price forecasting lab (grade D synthetic data).

Zero third-party dependencies: the point is to show the full workflow --
synthetic series, seasonal naive, similar-day average, OLS with lag features,
empirical residual quantiles, and point/interval metrics -- in one readable
file. All numbers come from a fixed LCG, so `--selftest` can lock them.

This is a teaching tool, not a forecasting product. The synthetic series has
no relation to any real market, load, or settlement.
"""

from __future__ import annotations

import argparse
import json
import math

HOURS_PER_DAY = 24
DAYS = 60
N = HOURS_PER_DAY * DAYS
TEST_HOURS = 14 * HOURS_PER_DAY
TRAIN_END = N - TEST_HOURS
FEATURE_START = 7 * HOURS_PER_DAY  # first week provides lags


class Lcg:
    """Small deterministic uniform generator (no random module state)."""

    def __init__(self, seed: int = 20261127) -> None:
        self.state = seed & 0xFFFFFFFF

    def next(self) -> float:
        self.state = (1664525 * self.state + 1013904223) & 0xFFFFFFFF
        return self.state / 0x100000000

    def uniform(self, low: float, high: float) -> float:
        return low + (high - low) * self.next()


def synthetic_prices() -> list[float]:
    """60 days of hourly prices with daily shape, weekday effect and AR noise."""
    rng = Lcg()
    prices: list[float] = []
    noise = 0.0
    for t in range(N):
        day = t // HOURS_PER_DAY
        hour = t % HOURS_PER_DAY
        weekday = day % 7
        level = 260.0 + 0.35 * day
        daily = 95.0 * math.sin(2.0 * math.pi * (hour - 8) / 24.0)
        daily += 45.0 * math.sin(4.0 * math.pi * (hour - 8) / 24.0)
        evening = 55.0 if 18 <= hour <= 21 else 0.0
        weekly = -50.0 if weekday >= 5 else (15.0 if weekday == 0 else 0.0)
        if weekday == 4:
            weekly += 8.0
        noise = 0.6 * noise + rng.uniform(-12.0, 12.0)
        prices.append(max(5.0, level + daily + evening + weekly + noise))
    return prices


def seasonal_naive(prices: list[float]) -> list[float]:
    return [prices[t - HOURS_PER_DAY] if t >= HOURS_PER_DAY else float("nan") for t in range(N)]


def similar_day(prices: list[float], weeks: int = 4) -> list[float]:
    """Average the same hour on the same weekday over previous weeks."""
    out: list[float] = []
    for t in range(N):
        values = [
            prices[t - 7 * HOURS_PER_DAY * k]
            for k in range(1, weeks + 1)
            if t - 7 * HOURS_PER_DAY * k >= 0
        ]
        out.append(sum(values) / len(values) if values else float("nan"))
    return out


def _solve(matrix: list[list[float]], rhs: list[float]) -> list[float]:
    """Gaussian elimination with partial pivoting for small dense systems."""
    n = len(rhs)
    a = [row[:] + [rhs[i]] for i, row in enumerate(matrix)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(a[r][col]))
        if abs(a[pivot][col]) < 1e-12:
            raise ValueError("singular normal equations")
        a[col], a[pivot] = a[pivot], a[col]
        div = a[col][col]
        for j in range(col, n + 1):
            a[col][j] /= div
        for r in range(n):
            if r == col:
                continue
            factor = a[r][col]
            if factor == 0.0:
                continue
            for j in range(col, n + 1):
                a[r][j] -= factor * a[col][j]
    return [a[i][n] for i in range(n)]


def _features(prices: list[float], t: int) -> list[float]:
    hour = t % HOURS_PER_DAY
    weekday = (t // HOURS_PER_DAY) % 7
    return [
        1.0,
        prices[t - 24],
        prices[t - 48],
        prices[t - 168],
        math.sin(2.0 * math.pi * hour / 24.0),
        math.cos(2.0 * math.pi * hour / 24.0),
        1.0 if weekday >= 5 else 0.0,
    ]


def ols_forecast(prices: list[float]) -> list[float]:
    """OLS on lag-1d, lag-2d, lag-7d, hour harmonics and a weekend dummy."""
    rows = [t for t in range(FEATURE_START, TRAIN_END) if t >= 168]
    x = [_features(prices, t) for t in rows]
    y = [prices[t] for t in rows]
    k = len(x[0])
    xtx = [[0.0] * k for _ in range(k)]
    xty = [0.0] * k
    for row, target in zip(x, y):
        for i in range(k):
            xty[i] += row[i] * target
            for j in range(k):
                xtx[i][j] += row[i] * row[j]
    for i in range(k):
        xtx[i][i] += 1e-9
    beta = _solve(xtx, xty)
    out: list[float] = [float("nan")] * N
    for t in range(168, N):
        out[t] = max(0.0, sum(b * v for b, v in zip(beta, _features(prices, t))))
    return out


def residual_quantiles(prices: list[float], forecast: list[float]) -> dict[float, float]:
    residuals = [prices[t] - forecast[t] for t in range(168, TRAIN_END)]
    residuals.sort()
    out: dict[float, float] = {}
    for q in (0.1, 0.5, 0.9):
        pos = q * (len(residuals) - 1)
        lo = int(math.floor(pos))
        hi = int(math.ceil(pos))
        weight = pos - lo
        out[q] = residuals[lo] * (1.0 - weight) + residuals[hi] * weight
    return out


def metrics(actual: list[float], forecast: list[float], start: int = TRAIN_END) -> dict:
    pairs = [(actual[t], forecast[t]) for t in range(start, N) if math.isfinite(forecast[t])]
    errors = [a - f for a, f in pairs]
    mae = sum(abs(e) for e in errors) / len(errors)
    rmse = math.sqrt(sum(e * e for e in errors) / len(errors))
    mape = sum(abs(e) / max(abs(a), 1.0) for a, e in zip((a for a, _ in pairs), errors)) / len(errors)
    return {
        "n": len(pairs),
        "mae": mae,
        "rmse": rmse,
        "mape": mape,
        "bias": sum(errors) / len(errors),
    }


def pinball(actual: list[float], forecast: list[float], q: float, start: int = TRAIN_END) -> float:
    total = 0.0
    count = 0
    for t in range(start, N):
        if not math.isfinite(forecast[t]):
            continue
        error = actual[t] - forecast[t]
        total += max(q * error, (q - 1.0) * error)
        count += 1
    return total / count


def interval_metrics(actual: list[float], lower: list[float], upper: list[float]) -> dict:
    covered = 0
    width = 0.0
    count = 0
    for t in range(TRAIN_END, N):
        covered += 1 if lower[t] <= actual[t] <= upper[t] else 0
        width += upper[t] - lower[t]
        count += 1
    return {"coverage": covered / count, "mean_width": width / count, "n": count}


def run() -> dict:
    prices = synthetic_prices()
    naive = seasonal_naive(prices)
    similar = similar_day(prices)
    ols = ols_forecast(prices)
    q = residual_quantiles(prices, ols)
    lower = [ols[t] + q[0.1] if t >= 168 else float("nan") for t in range(N)]
    upper = [ols[t] + q[0.9] if t >= 168 else float("nan") for t in range(N)]
    median = [ols[t] + q[0.5] if t >= 168 else float("nan") for t in range(N)]

    results = {
        "data": {
            "hours": N,
            "train_hours": TRAIN_END,
            "test_hours": TEST_HOURS,
            "mean_price": sum(prices) / N,
            "min_price": min(prices),
            "max_price": max(prices),
        },
        "methods": {
            "seasonal_naive": metrics(prices, naive),
            "similar_day": metrics(prices, similar),
            "ols": metrics(prices, ols),
        },
        "quantiles": {str(k): v for k, v in q.items()},
        "interval_80": interval_metrics(prices, lower, upper),
        "pinball": {
            "q10": pinball(prices, lower, 0.1),
            "q50": pinball(prices, median, 0.5),
            "q90": pinball(prices, upper, 0.9),
        },
        "sample": {
            "hour": list(range(TRAIN_END, TRAIN_END + 24)),
            "actual": [round(prices[t], 2) for t in range(TRAIN_END, TRAIN_END + 24)],
            "ols": [round(ols[t], 2) for t in range(TRAIN_END, TRAIN_END + 24)],
            "similar_day": [round(similar[t], 2) for t in range(TRAIN_END, TRAIN_END + 24)],
        },
    }
    return results


def selftest() -> None:
    data = run()
    assert data["data"]["hours"] == 1440
    assert data["data"]["test_hours"] == 336
    methods = data["methods"]
    for name in ("seasonal_naive", "similar_day", "ols"):
        for key in ("mae", "rmse", "mape", "bias"):
            assert math.isfinite(methods[name][key]), f"{name}.{key} not finite"
    assert methods["ols"]["mae"] < methods["seasonal_naive"]["mae"], "OLS should beat seasonal naive"
    assert methods["similar_day"]["mae"] < methods["seasonal_naive"]["mae"], "similar-day should beat naive"
    q = data["quantiles"]
    assert float(q["0.1"]) <= float(q["0.5"]) <= float(q["0.9"]), "quantiles must be ordered"
    assert 0.70 <= data["interval_80"]["coverage"] <= 0.90, "80% interval coverage out of range"
    assert data["pinball"]["q10"] > 0 and data["pinball"]["q90"] > 0
    assert len(data["sample"]["actual"]) == 24
    # Lock a few numbers so accidental model changes fail loudly.
    assert abs(methods["ols"]["mae"] - 8.63) < 0.5, "OLS MAE drifted"
    assert abs(data["interval_80"]["coverage"] - 0.8601) < 0.05, "coverage drifted"
    json.dumps(data, ensure_ascii=False)
    print("selftest ok")


def main() -> None:
    parser = argparse.ArgumentParser(description="Deterministic electricity price forecasting lab")
    parser.add_argument("--json", action="store_true", help="print JSON")
    parser.add_argument("--selftest", action="store_true", help="run assertions")
    args = parser.parse_args()
    if args.selftest:
        selftest()
        return
    data = run()
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return
    print("Electricity price forecasting lab (grade D synthetic data)")
    print("=" * 58)
    print("hours:", data["data"]["hours"], "train:", data["data"]["train_hours"], "test:", data["data"]["test_hours"])
    print("price range:", round(data["data"]["min_price"], 2), "-", round(data["data"]["max_price"], 2))
    print("\nPoint forecast metrics (test 14 days):")
    for name, m in data["methods"].items():
        print(f"  {name:16s} MAE {m['mae']:7.2f} RMSE {m['rmse']:7.2f} MAPE {m['mape']*100:5.2f}% bias {m['bias']:7.2f}")
    print("\nResidual quantiles:", {k: round(v, 2) for k, v in data["quantiles"].items()})
    print("80% interval coverage:", round(data["interval_80"]["coverage"], 4),
          "width:", round(data["interval_80"]["mean_width"], 2))
    print("Pinball q10/q50/q90:", {k: round(v, 2) for k, v in data["pinball"].items()})


if __name__ == "__main__":
    main()
