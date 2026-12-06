import sqlite3

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from prices_analyzer.server.analytics import forecast, predict, statistics
from prices_analyzer.server.api import create_app
from prices_analyzer.server.demo import synthetic_history
from prices_analyzer.server.forecasting import validate_forecasts
from prices_analyzer.server.normalization import normalize_card
from prices_analyzer.server.schemas import Card
from prices_analyzer.server.settings import Settings
from prices_analyzer.server.storage import MIGRATIONS, Store


def test_forecast_math_and_explicit_selection():
    dates = pd.to_datetime(["2026-01-01", "2026-01-03", "2026-01-04"], utc=True)
    series = pd.Series([10, 14, 16], index=dates)
    future = pd.to_datetime(["2026-01-08"], utc=True)
    assert predict(series, future, "naive")[0] == 16
    assert predict(series, future, "moving_average", window=2)[0] == 15
    assert predict(series, future, "weighted_moving_average", window=2)[
        0
    ] == pytest.approx(46 / 3)
    assert predict(series, future, "linear_regression")[0] == pytest.approx(24)
    stable = pd.Series([100] * 3, index=dates)
    assert predict(stable, future, "exponential_smoothing")[0] == 100
    assert predict(stable, future, "holt")[0] == 100

    history = synthetic_history(110)
    result = forecast("a", history, 14, "moving_average", window=3)
    assert result["method"] == "moving_average"
    assert result["forecasts"][0]["parameters"]["window"] == 3
    all_results = forecast("a", history, 14, "all")
    assert len(all_results["forecasts"]) == 6
    assert (
        len({tuple(metric["test_dates"]) for metric in all_results["metrics"].values()})
        == 1
    )
    assert all_results["method"] == "linear_regression"


def test_walk_forward_exact_horizon_with_zero_prices():
    dates = pd.date_range("2026-01-01", periods=48, tz="UTC")
    series = pd.Series(0, index=dates)
    result = validate_forecasts(series, ["naive"], 7, 7)["naive"]
    assert result["mse"] == result["smape"] == 0
    assert result["mape"] is None
    assert result["horizon"] == 7
    assert result["training_observations"] < len(series) - 7
    assert (
        pd.Timestamp(result["test_dates"][0])
        == dates[result["training_observations"] - 1 + 7]
    )


def test_analytics_periods_and_falling_series():
    history = synthetic_history(100)
    for day, row in enumerate(history):
        row.update(price=str(150 - day), quantity=str(100 - day))
    result = statistics(history)
    assert result["period_changes"] == {"7": "-7", "30": "-30", "90": "-90"}
    assert result["previous_change"] == "-1"
    assert result["quantity"]["change"] == "-99"
    assert result["history_days"] == 99
    assert (
        forecast("falling", history, 30, "linear_regression")["forecast"][-1]["price"]
        == "21.00"
    )


def test_schema_upgrade_preserves_observations_and_backup(tmp_path):
    database = tmp_path / "old.sqlite3"
    with sqlite3.connect(database) as conn:
        conn.executescript(MIGRATIONS[1] + MIGRATIONS[2])
        conn.execute(
            """INSERT INTO sources(id,name,url,domain,created_at,updated_at)
               VALUES('s','Store','https://example.com/','example.com','old','old')"""
        )
        conn.execute(
            """INSERT INTO offers(id,source_id,price,created_at,updated_at,last_seen_at)
               VALUES('o','s','123.45','old','old','old')"""
        )
        conn.execute(
            """INSERT INTO offer_history(id,offer_id,price,price_kind,observed_at,provenance)
               VALUES('h','o','123.45','exact','2026-01-01T00:00:00+00:00','{}')"""
        )
    store = Store(database)
    store.initialize()
    store.initialize()
    assert store.history("o")[0]["price"] == "123.45"
    assert store.one("offers", "o")["manufacturer"] is None
    backups = list(tmp_path.glob("old.sqlite3.backup-*"))
    assert len(backups) == 1
    with sqlite3.connect(backups[0]) as conn:
        assert (
            conn.execute("SELECT max(version) FROM schema_migrations").fetchone()[0]
            == 2
        )
        assert conn.execute("SELECT price FROM offer_history").fetchone()[0] == "123.45"


def test_search_rejects_conflicting_article_and_returns_watch_target(tmp_path):
    app = create_app(
        Settings(
            database_path=tmp_path / "database.sqlite3", allowed_hosts=["example.com"]
        )
    )
    with TestClient(app) as client:
        source_id = client.post(
            "/api/sources", json={"name": "Shop", "url": "https://example.com/"}
        ).json()["id"]
        store = app.state.store
        for article, name in (
            ("T1", "Office paper A4"),
            ("T2", "Office paper A4 bulk"),
        ):
            offer = store.save_observation(
                source_id,
                None,
                normalize_card(Card(name=name, article=article, manufacturer="Maker")),
            )
            if article == "T1":
                expected = offer["id"]
        result = client.post(
            "/api/searches",
            json={
                "name": "Paper",
                "article": "t1",
                "manufacturer": "maker",
                "source_ids": [source_id],
            },
        )
        assert result.status_code == 202
        data = result.json()
        assert data["status"] == "completed"
        assert [match["offer_id"] for match in data["results"]] == [expected]
        assert (
            client.get(f"/api/searches/{data['id']}").json()["results"]
            == data["results"]
        )
        watch = client.post("/api/watchlist", json={"offer_id": expected})
        assert watch.status_code == 201
        assert client.get(f"/api/watchlist/{watch.json()['id']}/history").json() == []


def test_scheduled_watch_is_claimed_automatically(tmp_path):
    import asyncio

    from prices_analyzer.server.jobs import Jobs
    from prices_analyzer.server.schemas import WatchInput
    from prices_analyzer.server.storage import utcnow

    async def verify():
        event = asyncio.Event()
        settings = Settings(
            database_path=tmp_path / "scheduler.sqlite3", monitoring_enabled=True
        )
        store = Store(settings.database_path)
        store.initialize()
        source = store.source("Shop", "https://example.com/")
        offer = store.save_observation(
            source["id"], None, normalize_card(Card(name="Paper"))
        )
        watch = store.watch(
            WatchInput(offer_id=offer["id"], monitoring_interval=60).model_dump(
                mode="json"
            )
        )

        class FixtureCollector:
            async def run(self, run_id, offer_ids):
                assert offer_ids == [offer["id"]]
                with store.connection() as conn:
                    conn.execute(
                        "UPDATE parsing_runs SET status='completed',finished_at=? WHERE id=?",
                        (utcnow(), run_id),
                    )
                event.set()

        jobs = Jobs(store, settings, FixtureCollector())
        await jobs.start()
        try:
            await asyncio.wait_for(event.wait(), timeout=5)
            await jobs.queue.join()
            check = store.rows(
                "SELECT * FROM watch_checks WHERE watch_id=?", (watch["id"],)
            )
            assert len(check) == 1 and check[0]["error"] is None
            assert (
                store.one("watchlist", watch["id"])["next_check_at"]
                > check[0]["finished_at"]
            )
        finally:
            await jobs.stop()

    asyncio.run(verify())
