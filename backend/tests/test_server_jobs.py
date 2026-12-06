import asyncio
from datetime import datetime

import pytest

from prices_analyzer.server.jobs import Jobs
from prices_analyzer.server.locking import WorkerLock
from prices_analyzer.server.normalization import normalize_card
from prices_analyzer.server.schemas import Card, WatchInput
from prices_analyzer.server.settings import Settings
from prices_analyzer.server.storage import Store, utcnow


def test_worker_lock_is_exclusive_and_released(tmp_path):
    first = WorkerLock(tmp_path / "test.sqlite3")
    second = WorkerLock(tmp_path / "test.sqlite3")
    first.acquire()
    try:
        with pytest.raises(RuntimeError, match="Another PricesAnalyzer worker"):
            second.acquire()
    finally:
        first.release()
    second.acquire()
    second.release()


def test_monitoring_queue_and_due_scheduler(tmp_path):
    store = Store(tmp_path / "jobs.sqlite3")
    store.initialize()
    source = store.source("Test", "https://example.com/")
    item = normalize_card(Card(name="Paper", price="100 RUB", price_unit="pcs"), "https://example.com/paper")
    offer = store.save_observation(source["id"], None, item)
    watch = store.watch(WatchInput(offer_id=offer["id"]).model_dump(mode="json"))
    calls = []

    class TestCollector:
        async def run(self, run_id, offer_ids=None):
            calls.append(offer_ids)
            with store.connection() as conn:
                conn.execute(
                    "UPDATE parsing_runs SET status='completed',finished_at=? WHERE id=?", (utcnow(), run_id)
                )

    async def scenario():
        jobs = Jobs(store, Settings(monitoring_enabled=True, scheduler_interval=1), TestCollector())
        await jobs.start()
        try:
            jobs.submit_watch(watch["id"])
            with pytest.raises(ValueError, match="already running"):
                jobs.submit_watch(watch["id"])
            await jobs.queue.join()
            result = store.one("watchlist", watch["id"])
            assert result["is_running"] == 0
            assert datetime.fromisoformat(result["next_check_at"]) > datetime.fromisoformat(
                result["last_checked_at"]
            )
            assert len(calls) == 1
        finally:
            await jobs.stop()

    asyncio.run(scenario())


def test_interrupted_tasks_are_marked_failed_on_restart(tmp_path):
    store = Store(tmp_path / "restart.sqlite3")
    store.initialize()
    source = store.source("Test", "https://example.com/")
    run = store.create_run(source["id"])

    async def scenario():
        jobs = Jobs(store, Settings())
        await jobs.start()
        try:
            assert store.one("parsing_runs", run["id"])["status"] == "failed"
        finally:
            await jobs.stop()

    asyncio.run(scenario())
