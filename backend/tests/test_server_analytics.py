from datetime import datetime, timezone

import pytest

from prices_analyzer.server.analytics import compare_offers, forecast, prepare_series, statistics
from prices_analyzer.server.demo import synthetic_history


def test_statistics_missing_and_mixed_currencies():
    history = synthetic_history(20)
    history[0]["price"] = None
    history[1]["quantity"] = "10"
    history[-1]["quantity"] = "5"
    stats = statistics(history)
    assert stats["observation_count"] == 19
    assert stats["quantity_change"] == "-5"
    history[-1]["currency"] = "GBP"
    with pytest.raises(ValueError, match="different currencies"):
        statistics(history)
    assert statistics(history, currency="GBP")["observation_count"] == 1


def test_quantity_statistics_do_not_require_a_price():
    history = synthetic_history(3)
    history[0].update(price=None, quantity="10")
    history[-1].update(price=None, quantity="4")
    assert statistics(history)["quantity_change"] == "-6"


def test_forecast_synthetic_trend_and_holdout():
    result = forecast("test", synthetic_history(60), 14)
    assert result["method"] == "linear_regression"
    assert len(result["forecast"]) == 14
    assert result["metrics"]["linear_regression"]["mae"] < result["metrics"]["naive"]["mae"]
    assert all(
        datetime.fromisoformat(point["date"]) > datetime.now(timezone.utc) for point in result["forecast"]
    )


def test_insufficient_history_and_no_fake_gaps():
    assert forecast("test", synthetic_history(2))["forecast"] == []
    assert forecast("test", synthetic_history(10), 30)["forecast"] == []
    rows = synthetic_history(30)
    rows = rows[:3] + rows[-3:]
    assert len(prepare_series(rows)) == 6
    result = forecast("test", rows)
    assert result["method"] == "naive" and result["metrics"] is None


def test_comparison_unknown_quantity_and_currency():
    now = datetime.now(timezone.utc).isoformat()
    rows = [
        {
            "id": "1",
            "price": "100",
            "currency": "RUB",
            "price_unit": "pcs",
            "quantity": None,
            "availability_status": "in_stock",
            "price_observed_at": now,
        },
        {
            "id": "2",
            "price": "1",
            "currency": "GBP",
            "price_unit": "pcs",
            "quantity": "0",
            "availability_status": "out_of_stock",
            "price_observed_at": now,
        },
    ]
    result = compare_offers(rows)
    assert result["offers"][0]["quantity_unknown"]
    assert len(result["comparable_groups"]) == 1
