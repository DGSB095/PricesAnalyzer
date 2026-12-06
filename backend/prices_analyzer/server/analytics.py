from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from statistics import median, pstdev

import pandas as pd

from .forecasting import (
    METHODS,
    MINIMUM_HISTORY,
    available_methods,
    fit,
    validate_forecasts,
)
from .storage import utcnow


def comparable_history(
    history: list[dict], start=None, end=None, currency=None, unit=None
) -> list[dict]:
    result = []
    for row in history:
        stamp = datetime.fromisoformat(row["observed_at"])
        if stamp.tzinfo is None:
            raise ValueError("Observation timestamps must have a timezone")
        if (
            start
            and stamp < start
            or end
            and stamp > end
            or stamp > datetime.now(timezone.utc)
        ):
            continue
        if row.get("price") is None or row.get("price_kind", "exact") != "exact":
            continue
        try:
            price = Decimal(row["price"])
        except (InvalidOperation, ValueError):
            continue
        if not price.is_finite() or price < 0:
            continue
        if not row.get("currency") or not row.get("price_unit"):
            continue
        if (
            currency
            and row["currency"] != currency
            or unit
            and row["price_unit"] != unit
        ):
            continue
        result.append(row)
    groups = {(row["currency"], row["price_unit"]) for row in result}
    if len(groups) > 1:
        raise ValueError(
            "History contains different currencies or price units; select currency and unit"
        )
    return sorted(result, key=lambda row: datetime.fromisoformat(row["observed_at"]))


def statistics(history: list[dict], **filters) -> dict:
    rows = comparable_history(history, **filters)
    quantity_rows = []
    for row in history:
        stamp = datetime.fromisoformat(row["observed_at"])
        if stamp.tzinfo is None:
            raise ValueError("Observation timestamps must have a timezone")
        if filters.get("start") and stamp < filters["start"]:
            continue
        if filters.get("end") and stamp > filters["end"]:
            continue
        if stamp > datetime.now(timezone.utc) or row.get("quantity") is None:
            continue
        selected_unit = filters.get("unit") or (
            rows[-1]["price_unit"] if rows else None
        )
        if selected_unit and row.get("price_unit") != selected_unit:
            continue
        quantity_rows.append(row)
    quantity_rows.sort(key=lambda row: datetime.fromisoformat(row["observed_at"]))
    quantity_change = None
    quantity_units = {row.get("price_unit") for row in quantity_rows}
    if (
        len(quantity_rows) > 1
        and len(quantity_units) == 1
        and None not in quantity_units
    ):
        quantity_change = str(
            Decimal(quantity_rows[-1]["quantity"])
            - Decimal(quantity_rows[0]["quantity"])
        )
    stock = (
        [Decimal(row["quantity"]) for row in quantity_rows]
        if len(quantity_units) == 1 and None not in quantity_units
        else []
    )
    quantity_stats = {
        "current": str(stock[-1]) if stock else None,
        "minimum": str(min(stock)) if stock else None,
        "maximum": str(max(stock)) if stock else None,
        "observation_count": len(stock),
        "change": quantity_change,
        "unit": next(iter(quantity_units)) if stock else None,
        "message": None if stock else "No quantities with a common known unit",
    }
    if not rows:
        return {
            **dict.fromkeys(
                (
                    "current_price",
                    "minimum",
                    "maximum",
                    "average",
                    "median",
                    "absolute_change",
                    "percentage_change",
                    "first_observed_at",
                    "last_observed_at",
                    "history_days",
                    "previous_change",
                    "standard_deviation",
                    "volatility",
                    "currency",
                    "price_unit",
                )
            ),
            "period_changes": dict.fromkeys(("7", "30", "90")),
            "quantity": quantity_stats,
            "observation_count": 0,
            "quantity_change": quantity_change,
            "message": "No comparable exact prices in this period",
        }
    prices = [Decimal(row["price"]) for row in rows]
    change = prices[-1] - prices[0] if len(prices) > 1 else None
    first = datetime.fromisoformat(rows[0]["observed_at"])
    last = datetime.fromisoformat(rows[-1]["observed_at"])
    changes = {}
    for days in (7, 30, 90):
        anchor = next(
            (
                Decimal(row["price"])
                for row in reversed(rows)
                if datetime.fromisoformat(row["observed_at"])
                <= last - timedelta(days=days)
            ),
            None,
        )
        changes[str(days)] = str(prices[-1] - anchor) if anchor is not None else None
    deviation = pstdev(prices) if len(prices) > 1 else None
    average = sum(prices) / len(prices)
    return {
        "quantity": quantity_stats,
        "history_days": (last - first).total_seconds() / 86400,
        "previous_change": str(prices[-1] - prices[-2]) if len(prices) > 1 else None,
        "period_changes": changes,
        "standard_deviation": str(deviation) if deviation is not None else None,
        "volatility": str(deviation / average)
        if deviation is not None and average
        else None,
        "message": None
        if len(prices) > 1
        else "One observation. Change and dispersion are unavailable.",
        "current_price": str(prices[-1]),
        "minimum": str(min(prices)),
        "maximum": str(max(prices)),
        "average": str(sum(prices) / len(prices)),
        "median": str(median(prices)),
        "absolute_change": str(change) if change is not None else None,
        "percentage_change": str(change / prices[0] * 100)
        if change is not None and prices[0] != 0
        else None,
        "observation_count": len(rows),
        "first_observed_at": rows[0]["observed_at"],
        "last_observed_at": rows[-1]["observed_at"],
        "quantity_change": quantity_change,
        "currency": rows[-1]["currency"],
        "price_unit": rows[-1]["price_unit"],
    }


def prepare_series(history: list[dict], **filters) -> pd.Series:
    rows = comparable_history(history, **filters)
    if not rows:
        return pd.Series(dtype=float)
    frame = pd.DataFrame(
        {
            "time": pd.to_datetime(
                [row["observed_at"] for row in rows], utc=True, format="mixed"
            ),
            "price": [float(row["price"]) for row in rows],
        }
    )
    # Keep one observed price per UTC day. Missing days remain absent, never zero or backfilled.
    return frame.set_index("time")["price"].resample("D").last().dropna()


def predict(series, dates, method, window=7):
    return fit(series, dates, method, window)[0]


def forecast(
    offer_id: str, history: list[dict], horizon=7, method="auto", window=7, **filters
) -> dict:
    if horizon not in {7, 14, 30}:
        raise ValueError("Supported horizons: 7, 14, 30 days")
    if method not in {"auto", "all", *METHODS}:
        raise ValueError("Unknown forecasting method")
    if not 1 <= window <= 30:
        raise ValueError("Window must be between 1 and 30 observations")

    rows = comparable_history(history, **filters)
    series = prepare_series(rows)
    daily_prices = {
        datetime.fromisoformat(row["observed_at"]).astimezone(timezone.utc).date(): row[
            "price"
        ]
        for row in rows
    }
    methods = available_methods(series)
    span = (series.index[-1] - series.index[0]).days if len(series) else 0
    now = pd.Timestamp.now(tz="UTC")
    result = {
        "offer_id": offer_id,
        "generated_at": utcnow(),
        "observations_used": len(series),
        "history_days": span,
        "history_ended_at": rows[-1]["observed_at"] if rows else None,
        "currency": rows[-1]["currency"] if rows else None,
        "price_unit": rows[-1]["price_unit"] if rows else None,
        "algorithm_version": "2",
        "horizon": horizon,
        "history": [
            {"date": date.isoformat(), "price": str(daily_prices[date.date()])}
            for date in series.index
        ],
        "forecast": [],
        "forecasts": [],
        "metrics": None,
        "warnings": [],
    }
    reason = None
    if not methods or horizon > span / 2:
        reason = "Insufficient observations or history duration for this horizon"
    elif now - series.index[-1] >= pd.Timedelta(days=8):
        reason = "Latest observation is stale; update prices before forecasting"
    if reason:
        methods = []

    result["available_methods"] = methods
    result["unavailable_methods"] = {
        candidate: reason
        or f"Requires {count} observed days and {days} days of history"
        + (
            " with at least 75% coverage and no gap over 3 days"
            if candidate == "holt"
            else ""
        )
        for candidate, (count, days) in MINIMUM_HISTORY.items()
        if candidate not in methods
    }
    if reason or (method in METHODS and method not in methods):
        result["message"] = reason or result["unavailable_methods"][method]
        return result

    if series.index.to_series().diff().dt.days.max() > 7:
        result["warnings"].append(
            "History contains gaps over 7 days. Missing dates were skipped."
        )
    metrics = validate_forecasts(series, methods, horizon, window)
    result["metrics"] = metrics
    chosen = method
    if method in {"auto", "all"}:
        chosen = "naive"
        result["selection_reason"] = (
            "Validation unavailable. The naive method is the baseline."
        )
        if metrics and "naive" in metrics:
            best_error = min(score["mae"] for score in metrics.values())
            threshold = best_error * 1.01 + 1e-8
            chosen = next(
                candidate
                for candidate in methods
                if candidate in metrics and metrics[candidate]["mae"] <= threshold
            )
            result["selection_reason"] = (
                "Selected by walk-forward MAE with preference for simpler methods within 1%."
            )
    if metrics is None:
        result["warnings"].append(
            "Fewer than three eligible validation origins. Accuracy is unmeasured."
        )

    dates = pd.date_range(
        now.normalize() + pd.Timedelta(days=1), periods=horizon, freq="D"
    )
    for candidate in methods if method == "all" else [chosen]:
        predictions, parameters = fit(series, dates, candidate, window)
        entry = {
            "method": candidate,
            "parameters": parameters,
            "observations_used": len(series),
            "generated_at": result["generated_at"],
            "horizon": horizon,
            "metrics": (metrics or {}).get(candidate),
            "limitations": ["Negative trend extrapolations were bounded at zero."]
            if parameters.get("clamped")
            else [],
            "forecast": [
                {"date": date.isoformat(), "price": f"{value:.2f}"}
                for date, value in zip(dates, predictions, strict=True)
            ],
        }
        result["forecasts"].append(entry)
        if candidate == chosen:
            result["forecast"] = entry["forecast"]
    result["method"] = chosen
    return result


def compare_offers(offers: list[dict], stale_days=7, requested_quantity=None) -> dict:
    cutoff = datetime.now(timezone.utc) - timedelta(days=stale_days)
    groups = {}
    rows = []
    for offer in offers:
        stamp = offer.get("price_observed_at")
        stale = not stamp or datetime.fromisoformat(stamp) < cutoff
        row = dict(offer, stale=stale, quantity_unknown=offer.get("quantity") is None)
        rows.append(row)
        if (
            offer.get("price") is None
            or not offer.get("currency")
            or not offer.get("price_unit")
            or stale
        ):
            continue
        if offer.get("availability_status") != "in_stock":
            continue
        minimum = offer.get("minimum_order_quantity")
        key = (
            offer["currency"],
            offer["price_unit"],
            Decimal(minimum) if minimum is not None else None,
        )
        groups.setdefault(key, []).append(offer)
        if requested_quantity is not None:
            delivery = offer.get("delivery_cost")
            stock = offer.get("quantity")
            if minimum is not None and stock is not None and delivery is not None:
                if Decimal(minimum) <= requested_quantity <= Decimal(stock):
                    row["order_total"] = str(
                        Decimal(offer["price"]) * requested_quantity + Decimal(delivery)
                    )
    best = [
        {
            "currency": key[0],
            "price_unit": key[1],
            "minimum_order_quantity": str(key[2]) if key[2] is not None else None,
            "lowest_unit_price_offer_id": min(
                values, key=lambda row: Decimal(row["price"])
            )["id"],
        }
        for key, values in groups.items()
    ]
    order_groups = {}
    for row in rows:
        if "order_total" in row:
            key = row["currency"], row["price_unit"]
            order_groups.setdefault(key, []).append(row)
    return {
        "offers": rows,
        "comparable_groups": best,
        "requested_quantity": str(requested_quantity)
        if requested_quantity is not None
        else None,
        "order_totals": [
            {
                "currency": key[0],
                "price_unit": key[1],
                "offers": sorted(values, key=lambda row: Decimal(row["order_total"])),
            }
            for key, values in order_groups.items()
        ],
        "warning": "Unit price groups exclude stale and unavailable offers. Order totals require known stock, minimum order and delivery.",
    }


def recommendations(
    history: list[dict],
    target_price=None,
    target_currency=None,
    stale_days=7,
    **filters,
) -> list[dict]:
    stats = statistics(history, **filters)
    if not stats["observation_count"]:
        return [
            {"code": "insufficient_data", "message": "Недостаточно сопоставимых цен."}
        ]
    current = Decimal(stats["current_price"])
    result = []
    if stats["observation_count"] > 1 and current <= Decimal(
        stats["minimum"]
    ) * Decimal("1.02"):
        result.append(
            {
                "code": "near_minimum",
                "message": "Цена не более чем на 2% выше минимума периода.",
            }
        )
    if current > Decimal(stats["average"]):
        result.append(
            {"code": "above_average", "message": "Цена выше средней по наблюдениям."}
        )
    if (
        target_price is not None
        and target_currency == stats["currency"]
        and current <= Decimal(target_price)
    ):
        result.append({"code": "target_reached", "message": "Достигнута целевая цена."})
    rows = comparable_history(history, **filters)
    if len(rows) >= 2 and Decimal(rows[-1]["price"]) < Decimal(rows[-2]["price"]):
        result.append(
            {"code": "price_decreased", "message": "Цена ниже предыдущего наблюдения."}
        )
    if datetime.fromisoformat(stats["last_observed_at"]) < datetime.now(
        timezone.utc
    ) - timedelta(days=stale_days):
        result.append({"code": "stale", "message": "Данные давно не обновлялись."})
    series = prepare_series(rows)
    if len(series) >= 10 and (series.index[-1] - series.index[0]).days >= 21:
        change = float(series.iloc[-1] / series.iloc[0] - 1) if series.iloc[0] else 0
        if abs(change) >= 0.02:
            result.append(
                {
                    "code": "rising" if change > 0 else "falling",
                    "message": "Наблюдаемое изменение за период превышает 2%; продолжение не гарантировано.",
                }
            )
    else:
        result.append(
            {
                "code": "insufficient_trend",
                "message": "Недостаточно истории для определения тенденции.",
            }
        )
    if stats["observation_count"] > 1 and Decimal(
        stats["volatility"] or "1"
    ) <= Decimal("0.02"):
        result.append(
            {
                "code": "stable",
                "message": "Price dispersion is at most 2% of the average.",
                "basis": {"coefficient_of_variation": stats["volatility"]},
            }
        )
    prediction = forecast("recommendation", rows, 7, "all")
    if len(prediction["forecasts"]) > 1 and current > 0:
        endpoints = {
            entry["method"]: entry["forecast"][-1]["price"]
            for entry in prediction["forecasts"]
        }
        changes = [Decimal(value) / current - 1 for value in endpoints.values()]
        if min(changes) < Decimal("-0.02") and max(changes) > Decimal("0.02"):
            result.append(
                {
                    "code": "forecast_disagreement",
                    "message": "Methods project price changes in opposite directions exceeding 2%.",
                    "basis": {
                        "historical_price": str(current),
                        "endpoints_after_7_days": endpoints,
                    },
                }
            )
    for recommendation in result:
        recommendation.setdefault(
            "basis",
            {
                "current_price": str(current),
                "minimum": stats["minimum"],
                "average": stats["average"],
                "previous_change": stats["previous_change"],
                "target_price": target_price,
                "last_observed_at": stats["last_observed_at"],
                "observations": stats["observation_count"],
            },
        )
    return result
