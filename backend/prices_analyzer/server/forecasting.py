from math import sqrt

import numpy as np
import pandas as pd

MINIMUM_HISTORY = {
    "naive": (3, 14),
    "moving_average": (7, 14),
    "weighted_moving_average": (7, 14),
    "linear_regression": (10, 21),
    "exponential_smoothing": (14, 28),
    "holt": (28, 35),
}


def available_methods(series):
    span = (series.index[-1] - series.index[0]).days if len(series) else 0
    methods = [
        method
        for method, (count, days) in MINIMUM_HISTORY.items()
        if len(series) >= count and span >= days
    ]
    if "holt" in methods and (
        len(series) / (span + 1) < 0.75
        or series.index.to_series().diff().dt.days.max() > 3
    ):
        methods.remove("holt")
    return methods


def naive(series, dates):
    return np.full(len(dates), series.iloc[-1]), {}


def moving_average(series, dates, window=7):
    values = series.iloc[-window:]
    return np.full(len(dates), values.mean()), {"window": len(values)}


def weighted_moving_average(series, dates, window=7):
    values = series.iloc[-window:]
    weights = np.arange(1, len(values) + 1, dtype=float)
    weights /= weights.sum()
    return np.full(len(dates), np.dot(values, weights)), {
        "window": len(values),
        "weights": weights.tolist(),
    }


def linear_regression(series, dates):
    days = (series.index - series.index[0]).days
    slope, intercept = np.polyfit(days, series.to_numpy(), deg=1)
    future = (dates - series.index[0]).days
    fitted = slope * future + intercept
    return np.maximum(0, fitted), {
        "slope_per_day": float(slope),
        "intercept": float(intercept),
        "origin": series.index[0].isoformat(),
        "clamped": bool(np.any(fitted < 0)),
    }


def smooth(series, alpha, beta=0):
    level = series.iloc[0]
    trend = 0.0
    error = 0.0
    gaps = (series.index[1:] - series.index[:-1]).days
    for gap, value in zip(gaps, series.iloc[1:], strict=True):
        expected = level + gap * trend
        error += abs(expected - value)
        weight = 1 - (1 - alpha) ** gap
        updated = weight * value + (1 - weight) * expected
        trend = beta * (updated - level) / gap + (1 - beta) * trend
        level = updated
    return error, level, trend


def exponential_smoothing(series, dates):
    _, alpha, level = min(
        (error, alpha, level)
        for alpha in (0.2, 0.4, 0.6, 0.8, 1.0)
        for error, level, _ in [smooth(series, alpha)]
    )
    return np.full(len(dates), level), {"alpha": alpha}


def holt(series, dates):
    _, alpha, beta, level, trend = min(
        (error, alpha, beta, level, trend)
        for alpha in (0.2, 0.5, 0.8)
        for beta in (0.1, 0.3, 0.5)
        for error, level, trend in [smooth(series, alpha, beta)]
    )
    fitted = level + (dates - series.index[-1]).days * trend
    return np.maximum(0, fitted), {
        "alpha": alpha,
        "beta": beta,
        "slope_per_day": float(trend),
        "clamped": bool(np.any(fitted < 0)),
    }


METHODS = {
    function.__name__: function
    for function in (
        naive,
        moving_average,
        weighted_moving_average,
        linear_regression,
        exponential_smoothing,
        holt,
    )
}


def validate_forecasts(series, methods, horizon, window):
    # Evaluate exact horizon endpoints only. All candidates use the same origins.
    cases = []
    for index in range(len(series) - 1, max(2, len(series) // 2) - 1, -1):
        date = series.index[index] + pd.Timedelta(days=horizon)
        if date in series.index:
            cases.append((index, date))
        if len(cases) == 24:
            break
    if len(cases) < 3:
        return None
    eligible = set(available_methods(series.iloc[: cases[-1][0] + 1]))
    metrics = {}
    actual = np.array([series.loc[date] for _, date in cases], dtype=float)
    for method in methods:
        if method not in eligible:
            continue
        predictions = [
            fit(series.iloc[: index + 1], pd.DatetimeIndex([date]), method, window)[0][
                0
            ]
            for index, date in cases
        ]
        errors = np.asarray(predictions) - actual
        absolute = np.abs(errors)
        squared = float(np.mean(errors**2))
        denominator = np.abs(predictions) + np.abs(actual)
        symmetric = np.divide(
            absolute * 200,
            denominator,
            out=np.zeros_like(absolute),
            where=denominator != 0,
        )
        metrics[method] = {
            "mae": float(absolute.mean()),
            "mse": squared,
            "rmse": sqrt(squared),
            "mape": float(np.mean(absolute / actual) * 100)
            if all(actual != 0)
            else None,
            "smape": float(symmetric.mean()),
            "test_observations": len(cases),
            "training_observations": cases[-1][0] + 1,
            "horizon": horizon,
            "test_dates": [date.isoformat() for _, date in reversed(cases)],
        }
    return metrics or None


def fit(series, dates, method, window=7):
    if method in {"moving_average", "weighted_moving_average"}:
        return METHODS[method](series, dates, window)
    return METHODS[method](series, dates)
