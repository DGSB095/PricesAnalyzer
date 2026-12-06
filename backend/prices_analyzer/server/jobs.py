import asyncio
import logging
import sqlite3
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from .collector import Collector
from .locking import WorkerLock
from .settings import Settings
from .storage import Store, utcnow

logger = logging.getLogger(__name__)


class Jobs:
    """One in-process sequential worker. Run exactly one application worker."""

    def __init__(self, store: Store, settings: Settings, collector=None):
        self.store = store
        self.settings = settings
        self.collector = collector or Collector(store, settings)
        self.queue = asyncio.Queue(maxsize=100)
        self.tasks: list[asyncio.Task] = []
        self.lock = WorkerLock(store.path)

    async def start(self):
        self.lock.acquire()
        with self.store.connection() as conn:
            conn.execute(
                """UPDATE parsing_runs SET status='failed',finished_at=?,
                         error_message='Application stopped before completion',errors_count=errors_count+1
                         WHERE status IN ('pending','running')""",
                (utcnow(),),
            )
            conn.execute("UPDATE watchlist SET is_running=0 WHERE is_running=1")
            conn.execute(
                "UPDATE watch_checks SET finished_at=?,error=? WHERE finished_at IS NULL",
                (utcnow(), "Application stopped before completion"),
            )
        self.tasks = [asyncio.create_task(self.worker())]
        if self.settings.monitoring_enabled:
            self.tasks.append(asyncio.create_task(self.scheduler()))

    async def stop(self):
        for task in self.tasks:
            task.cancel()
        await asyncio.gather(*self.tasks, return_exceptions=True)
        with self.store.connection() as conn:
            conn.execute(
                "UPDATE parsing_runs SET status='cancelled',finished_at=? WHERE status IN ('pending','running')",
                (utcnow(),),
            )
            conn.execute("UPDATE watchlist SET is_running=0 WHERE is_running=1")
            conn.execute(
                "UPDATE watch_checks SET finished_at=?,error=? WHERE finished_at IS NULL",
                (utcnow(), "Application stopped before completion"),
            )
        self.lock.release()

    def submit(self, source_id: str) -> dict:
        if self.queue.full():
            raise ValueError("Task queue is full")
        run = self.store.create_run(source_id)
        self.queue.put_nowait(("source", run["id"]))
        return run

    def submit_watch(self, watch_id: str) -> dict:
        if self.queue.full():
            raise ValueError("Task queue is full")
        self.store.one("watchlist", watch_id)
        with self.store.connection() as conn:
            updated = conn.execute(
                "UPDATE watchlist SET is_running=1 WHERE id=? AND is_running=0",
                (watch_id,),
            ).rowcount
            if not updated:
                raise ValueError("Monitoring task is already running")
        self.queue.put_nowait(("watch", watch_id))
        return self.store.one("watchlist", watch_id)

    async def worker(self):
        while True:
            kind, identifier = await self.queue.get()
            try:
                if kind == "source":
                    await self.collector.run(identifier)
                else:
                    await self.check_watch(identifier)
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception(
                    "Background task failed kind=%s id=%s", kind, identifier
                )
            finally:
                self.queue.task_done()

    async def check_watch(self, watch_id: str):
        watch = self.store.one("watchlist", watch_id)
        check_id = str(uuid4())
        error_messages = []
        try:
            with self.store.connection() as conn:
                conn.execute(
                    "INSERT INTO watch_checks(id,watch_id,started_at) VALUES(?,?,?)",
                    (check_id, watch_id, utcnow()),
                )
            if watch["offer_id"]:
                offers = [self.store.one("offers", watch["offer_id"])]
            else:
                offers = self.store.rows(
                    "SELECT * FROM offers WHERE product_id=?", (watch["product_id"],)
                )
            if not offers:
                raise ValueError("No offers linked to the watched product")
            sources = {}
            for offer in offers:
                sources.setdefault(offer["source_id"], []).append(offer["id"])
            for source_id, offer_ids in sources.items():
                try:
                    run = self.store.create_run(source_id, watch_check_id=check_id)
                    await self.collector.run(run["id"], offer_ids)
                    result = self.store.one("parsing_runs", run["id"])
                    if result["status"] != "completed":
                        error_messages.append(
                            result["error_message"] or result["status"]
                        )
                except (ValueError, sqlite3.IntegrityError) as error:
                    error_messages.append(str(error))
        except asyncio.CancelledError:
            error_messages.append("Monitoring interrupted by shutdown")
            raise
        except Exception as error:
            error_messages.append(str(error))
            logger.warning("Watch check failed id=%s: %s", watch_id, error)
        finally:
            error_message = "; ".join(error_messages) or None
            next_check = datetime.now(timezone.utc) + timedelta(
                seconds=watch["monitoring_interval"]
            )
            with self.store.connection() as conn:
                conn.execute(
                    "UPDATE watch_checks SET finished_at=?,error=? WHERE id=?",
                    (utcnow(), error_message, check_id),
                )
                conn.execute(
                    "UPDATE watchlist SET is_running=0,last_checked_at=?,next_check_at=?,last_error=? WHERE id=?",
                    (
                        utcnow(),
                        next_check.isoformat(timespec="microseconds"),
                        error_message,
                        watch_id,
                    ),
                )

    async def scheduler(self):
        while True:
            try:
                due = self.store.rows(
                    "SELECT id FROM watchlist WHERE is_active=1 AND is_running=0 AND next_check_at<=?",
                    (utcnow(),),
                )
            except sqlite3.Error:
                logger.exception("Could not read the monitoring schedule")
                due = []
            for watch in due:
                try:
                    self.submit_watch(watch["id"])
                except ValueError as error:
                    logger.warning("Cannot schedule watch=%s: %s", watch["id"], error)
            await asyncio.sleep(self.settings.scheduler_interval)
