import json
import logging
import sqlite3
from contextlib import asynccontextmanager
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Annotated
from uuid import uuid4

import httpx
from fastapi import FastAPI, Query, Request
from fastapi.responses import JSONResponse
from playwright.async_api import async_playwright
from pydantic import BaseModel

from . import analytics
from .browser import AccessRestricted, UrlPolicy
from .jobs import Jobs
from .schemas import (
    ForecastResult,
    ObservationResponse,
    RunResponse,
    SearchInput,
    SearchResult,
    SourceInput,
    SourceResponse,
    WatchInput,
)
from .search import rank_offers
from .settings import Settings
from .storage import Store, utcnow


class ProductLink(BaseModel):
    product_id: str


RUN_QUERY = """
    SELECT r.*, s.name AS source_name,
           CASE WHEN EXISTS (SELECT 1 FROM watch_check_runs w WHERE w.run_id=r.id)
                THEN 'monitoring' ELSE 'parsing' END AS task_type
    FROM parsing_runs r JOIN sources s ON s.id=r.source_id
"""

SOURCE_QUERY = """
    SELECT s.*, (SELECT count(*) FROM offers o WHERE o.source_id=s.id) product_count,
           (SELECT status FROM parsing_runs r WHERE r.source_id=s.id
            ORDER BY started_at DESC LIMIT 1) last_status
    FROM sources s
"""


def create_app(settings: Settings | None = None, jobs_factory=Jobs) -> FastAPI:
    settings = settings or Settings()
    logging.basicConfig(
        level=settings.log_level,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    store = Store(settings.database_path)
    policy = UrlPolicy(settings)
    jobs = jobs_factory(store, settings)

    @asynccontextmanager
    async def lifespan(app):
        store.initialize()
        await jobs.start()
        try:
            yield
        finally:
            await jobs.stop()

    app = FastAPI(title="PricesAnalyzer", version="0.2.0", lifespan=lifespan)
    app.state.store = store
    app.state.jobs = jobs

    @app.exception_handler(KeyError)
    async def missing(request: Request, error: KeyError):
        return JSONResponse(status_code=404, content={"detail": str(error)})

    @app.exception_handler(ValueError)
    async def invalid(request: Request, error: ValueError):
        return JSONResponse(status_code=422, content={"detail": str(error)})

    @app.exception_handler(AccessRestricted)
    async def restricted(request: Request, error: AccessRestricted):
        return JSONResponse(status_code=422, content={"detail": str(error)})

    @app.exception_handler(sqlite3.IntegrityError)
    async def conflict(request: Request, error: sqlite3.IntegrityError):
        return JSONResponse(
            status_code=409, content={"detail": "Conflicting or duplicate record"}
        )

    @app.get("/api/health")
    def health():
        store.rows("SELECT 1")
        return {
            "status": "ok",
            "model": settings.ollama_model,
            "model_verified": False,
            "schema_version": store.rows(
                "SELECT max(version) AS version FROM schema_migrations"
            )[0]["version"],
            "worker_running": bool(
                getattr(jobs, "tasks", []) and not jobs.tasks[0].done()
            ),
            "scheduler_enabled": settings.monitoring_enabled,
            "scheduler_running": len(getattr(jobs, "tasks", [])) > 1
            and not jobs.tasks[1].done(),
        }

    @app.get("/api/components")
    async def components():
        state = health()
        chromium = False
        ollama = qwen = False
        try:
            async with async_playwright() as playwright:
                chromium = Path(playwright.chromium.executable_path).is_file()
        except (OSError, RuntimeError):
            logging.getLogger(__name__).debug("Chromium probe failed", exc_info=True)
        try:
            async with httpx.AsyncClient(timeout=2, trust_env=False) as client:
                reply = await client.get(settings.ollama_url + "/api/tags")
                reply.raise_for_status()
                ollama = True
                qwen = any(
                    isinstance(row, dict) and row.get("name") == settings.ollama_model
                    for row in reply.json()["models"]
                )
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            logging.getLogger(__name__).debug("Ollama probe failed", exc_info=True)
        return {
            "sqlite": True,
            "model": settings.ollama_model,
            "ollama": ollama,
            "qwen": qwen,
            "chromium": chromium,
            "worker": state["worker_running"],
            "scheduler": state["scheduler_running"],
            "schedulerEnabled": state["scheduler_enabled"],
            "demo": settings.demo_mode,
            "allowedHosts": settings.allowed_hosts,
            "maxPages": settings.max_pages,
            "maxProducts": settings.max_products,
        }

    @app.get(
        "/api/sources",
        response_model=list[SourceResponse],
        response_model_exclude_unset=True,
    )
    def sources():
        return store.rows(SOURCE_QUERY + " ORDER BY s.created_at DESC")

    @app.post(
        "/api/sources",
        status_code=201,
        response_model=SourceResponse,
        response_model_exclude_unset=True,
    )
    def add_source(body: SourceInput):
        policy.validate(body.url)
        return store.source(**body.model_dump())

    @app.get(
        "/api/sources/{source_id}",
        response_model=SourceResponse,
        response_model_exclude_unset=True,
    )
    def get_source(source_id: str):
        rows = store.rows(SOURCE_QUERY + " WHERE s.id=?", (source_id,))
        if not rows:
            raise KeyError("Source not found")
        return rows[0]

    @app.patch(
        "/api/sources/{source_id}",
        response_model=SourceResponse,
        response_model_exclude_unset=True,
    )
    def edit_source(source_id: str, body: SourceInput):
        policy.validate(body.url)
        return store.source(**body.model_dump(), identifier=source_id)

    @app.delete("/api/sources/{source_id}", status_code=204)
    def disable_source(source_id: str):
        source = store.one("sources", source_id)
        store.source(source["name"], source["url"], False, source["mode"], source_id)

    @app.post(
        "/api/sources/{source_id}/runs",
        status_code=202,
        response_model=RunResponse,
        response_model_exclude_unset=True,
    )
    async def run_source(source_id: str):
        run = jobs.submit(source_id)
        return {
            **run,
            "source_name": store.one("sources", source_id)["name"],
            "task_type": "parsing",
        }

    @app.get(
        "/api/runs", response_model=list[RunResponse], response_model_exclude_unset=True
    )
    def runs(
        limit: int = Query(100, ge=1, le=1000),
        offset: int = Query(0, ge=0),
        source_id: str | None = None,
    ):
        return store.rows(
            RUN_QUERY
            + " WHERE (? IS NULL OR r.source_id=?) ORDER BY r.started_at DESC LIMIT ? OFFSET ?",
            (source_id, source_id, limit, offset),
        )

    @app.get(
        "/api/runs/{run_id}",
        response_model=RunResponse,
        response_model_exclude_unset=True,
    )
    def run_details(run_id: str):
        rows = store.rows(RUN_QUERY + " WHERE r.id=?", (run_id,))
        if not rows:
            raise KeyError("Run not found")
        result = rows[0]
        collector = getattr(jobs, "collector", None)
        if (
            result["status"] == "running"
            and getattr(collector, "active_run_id", None) == run_id
        ):
            result["stage"] = collector.stage
        result["errors"] = store.rows(
            "SELECT * FROM parsing_errors WHERE parsing_run_id=?", (run_id,)
        )
        return result

    @app.get("/api/products")
    def products(limit: int = Query(100, ge=1, le=1000), offset: int = Query(0, ge=0)):
        return store.rows(
            "SELECT * FROM products ORDER BY created_at DESC LIMIT ? OFFSET ?",
            (limit, offset),
        )

    @app.get("/api/products/{product_id}")
    def product(product_id: str):
        result = store.one("products", product_id)
        result["offers"] = store.rows(
            "SELECT * FROM offers WHERE product_id=?", (product_id,)
        )
        return result

    @app.get("/api/products/{product_id}/comparison")
    def comparison(
        product_id: str,
        quantity: Annotated[Decimal | None, Query(gt=0, max_digits=28)] = None,
    ):
        store.one("products", product_id)
        rows = store.rows(
            "SELECT o.*,s.name source_name FROM offers o JOIN sources s ON s.id=o.source_id WHERE product_id=?",
            (product_id,),
        )
        return analytics.compare_offers(rows, settings.stale_days, quantity)

    @app.get("/api/offers")
    def offers(
        source_id: str | None = None,
        query: str = "",
        availability: str | None = None,
        currency: str | None = None,
        limit: int = Query(100, ge=1, le=1000),
        offset: int = Query(0, ge=0),
    ):
        return store.rows(
            """SELECT o.*,s.name source_name FROM offers o JOIN sources s ON s.id=o.source_id
                         WHERE (? IS NULL OR source_id=?) AND COALESCE(o.name,'') LIKE ?
                         AND (? IS NULL OR availability_status=?) AND (? IS NULL OR currency=?)
                         ORDER BY last_seen_at DESC LIMIT ? OFFSET ?""",
            (
                source_id,
                source_id,
                f"%{query}%",
                availability,
                availability,
                currency,
                currency,
                limit,
                offset,
            ),
        )

    @app.get("/api/offers/{offer_id}")
    def offer(offer_id: str):
        rows = store.rows(
            "SELECT o.*,s.name source_name FROM offers o JOIN sources s ON s.id=o.source_id WHERE o.id=?",
            (offer_id,),
        )
        if not rows:
            raise KeyError("Offer not found")
        return rows[0]

    @app.patch("/api/offers/{offer_id}/product")
    def link_product(offer_id: str, body: ProductLink):
        store.one("offers", offer_id)
        store.one("products", body.product_id)
        with store.connection() as conn:
            conn.execute(
                "UPDATE offers SET product_id=? WHERE id=?", (body.product_id, offer_id)
            )
        return store.one("offers", offer_id)

    @app.get("/api/offers/{offer_id}/history", response_model=list[ObservationResponse])
    def history(
        offer_id: str,
        limit: Annotated[int | None, Query(ge=1, le=1000)] = None,
        offset: Annotated[int, Query(ge=0)] = 0,
    ):
        if limit is None and not offset:
            return store.history(offer_id)
        store.one("offers", offer_id)
        return store.rows(
            "SELECT * FROM offer_history WHERE offer_id=? ORDER BY observed_at LIMIT ? OFFSET ?",
            (offer_id, -1 if limit is None else limit, offset),
        )

    @app.get("/api/offers/{offer_id}/analytics")
    def statistics(
        offer_id: str,
        start: datetime | None = None,
        end: datetime | None = None,
        currency: str | None = None,
        unit: str | None = None,
    ):
        for value in (start, end):
            if value and value.tzinfo is None:
                raise ValueError("Period bounds require a timezone")
        if start and end and start > end:
            raise ValueError("start must not exceed end")
        return analytics.statistics(
            store.history(offer_id), start=start, end=end, currency=currency, unit=unit
        )

    @app.get(
        "/api/offers/{offer_id}/forecast",
        response_model=ForecastResult,
        response_model_exclude_unset=True,
    )
    def forecast(
        offer_id: str,
        horizon: int = 7,
        method: str = "auto",
        window: int = Query(7, ge=1, le=30),
        currency: str | None = None,
        unit: str | None = None,
    ):
        return analytics.forecast(
            offer_id,
            store.history(offer_id),
            horizon,
            method,
            window,
            currency=currency,
            unit=unit,
        )

    @app.get("/api/offers/{offer_id}/recommendations")
    def recommendations(
        offer_id: str, currency: str | None = None, unit: str | None = None
    ):
        offer_row = store.one("offers", offer_id)
        watches = store.rows(
            """SELECT target_price,target_currency FROM watchlist
               WHERE is_active=1 AND (offer_id=? OR product_id=?)
               ORDER BY offer_id IS NULL""",
            (offer_id, offer_row["product_id"]),
        )
        target = watches[0] if watches else {}
        output = analytics.recommendations(
            store.history(offer_id),
            **target,
            stale_days=settings.stale_days,
            currency=currency,
            unit=unit,
        )
        if offer_row["product_id"]:
            peers = store.rows(
                "SELECT * FROM offers WHERE product_id=?", (offer_row["product_id"],)
            )
            comparison = analytics.compare_offers(peers, settings.stale_days)
            for group in comparison["comparable_groups"]:
                candidate = next(
                    row
                    for row in peers
                    if row["id"] == group["lowest_unit_price_offer_id"]
                )
                if (
                    candidate["id"] != offer_id
                    and offer_row["price"] is not None
                    and candidate["currency"] == offer_row["currency"]
                    and candidate["price_unit"] == offer_row["price_unit"]
                    and candidate["minimum_order_quantity"] is not None
                    and offer_row["minimum_order_quantity"] is not None
                    and Decimal(candidate["minimum_order_quantity"])
                    == Decimal(offer_row["minimum_order_quantity"])
                    and Decimal(candidate["price"]) < Decimal(offer_row["price"])
                ):
                    output.append(
                        {
                            "code": "lower_supplier_unit_price",
                            "message": "A supplier has a lower comparable unit price.",
                            "basis": {
                                "offer_id": candidate["id"],
                                "price": candidate["price"],
                                "currency": candidate["currency"],
                            },
                        }
                    )
        return output

    @app.get("/api/watchlist")
    def watches():
        return store.rows("""
            SELECT w.*, COALESCE(o.name,p.name) AS name, o.price, o.currency,
                   o.availability_status, s.name AS source_name
            FROM watchlist w LEFT JOIN offers o ON o.id=w.offer_id
            LEFT JOIN products p ON p.id=w.product_id
            LEFT JOIN sources s ON s.id=o.source_id ORDER BY w.created_at DESC
        """)

    @app.post("/api/watchlist", status_code=201)
    def add_watch(body: WatchInput):
        return store.watch(body.model_dump(mode="json"))

    @app.put("/api/watchlist/{watch_id}")
    def edit_watch(watch_id: str, body: WatchInput):
        return store.watch(body.model_dump(mode="json"), watch_id)

    @app.delete("/api/watchlist/{watch_id}", status_code=204)
    def remove_watch(watch_id: str):
        watch = store.one("watchlist", watch_id)
        if watch["is_running"]:
            raise ValueError("Wait for the monitoring task to finish")
        with store.connection() as conn:
            deleted = conn.execute(
                "DELETE FROM watchlist WHERE id=? AND is_running=0", (watch_id,)
            ).rowcount
            if not deleted:
                raise ValueError("Monitoring task was started concurrently")

    @app.post("/api/watchlist/{watch_id}/check", status_code=202)
    async def check_watch(watch_id: str):
        return jobs.submit_watch(watch_id)

    @app.post("/api/monitoring/check", status_code=202)
    async def check_all():
        submitted, skipped = [], []
        for watch in store.rows("SELECT id FROM watchlist WHERE is_active=1"):
            try:
                submitted.append(jobs.submit_watch(watch["id"])["id"])
            except ValueError:
                skipped.append(watch["id"])
        return {"submitted": submitted, "skipped": skipped}

    @app.get("/api/watchlist/{watch_id}/history")
    def watch_history(
        watch_id: str,
        limit: int = Query(100, ge=1, le=1000),
        offset: int = Query(0, ge=0),
    ):
        store.one("watchlist", watch_id)
        checks = store.rows(
            "SELECT * FROM watch_checks WHERE watch_id=? ORDER BY started_at DESC LIMIT ? OFFSET ?",
            (watch_id, limit, offset),
        )
        for check in checks:
            check["runs"] = store.rows(
                """SELECT r.* FROM watch_check_runs l JOIN parsing_runs r ON r.id=l.run_id
                   WHERE l.check_id=? ORDER BY r.started_at""",
                (check["id"],),
            )
        return checks

    def search_matches(body):
        placeholders = ",".join("?" for _ in body.source_ids)
        offers = store.rows(
            f"""SELECT o.*, s.name source_name FROM offers o JOIN sources s ON s.id=o.source_id
                WHERE o.source_id IN ({placeholders})""",
            body.source_ids,
        )
        return rank_offers(offers, body)

    @app.get("/api/searches/{search_id}", response_model=SearchResult)
    def get_search(search_id: str):
        entries = store.rows("SELECT * FROM product_searches WHERE id=?", (search_id,))
        if not entries:
            raise KeyError("Search not found")
        entry = entries[0]
        body = SearchInput.model_validate_json(entry["query"])
        runs = [
            store.one("parsing_runs", run_id) for run_id in json.loads(entry["run_ids"])
        ]
        errors = json.loads(entry["submission_errors"])
        matches = search_matches(body)
        status = "completed"
        if any(run["status"] in {"pending", "running"} for run in runs):
            status = "pending"
        elif errors or any(run["status"] != "completed" for run in runs):
            status = (
                "partial"
                if matches
                or any(run["status"] in {"completed", "partial"} for run in runs)
                else "failed"
            )
        return {
            "id": search_id,
            "created_at": entry["created_at"],
            "status": status,
            "query": body,
            "results": matches[:100],
            "runs": runs,
            "submission_errors": errors,
        }

    @app.post("/api/searches", status_code=202, response_model=SearchResult)
    async def create_search(body: SearchInput):
        from starlette.concurrency import run_in_threadpool

        sources = [
            store.one("sources", source_id)
            for source_id in dict.fromkeys(body.source_ids)
        ]
        matches = await run_in_threadpool(search_matches, body)
        runs, errors = [], {}
        if body.scan_if_empty and not matches:
            for source in sources:
                try:
                    policy.validate(source["url"])
                    runs.append(jobs.submit(source["id"])["id"])
                except (ValueError, AccessRestricted, sqlite3.IntegrityError) as error:
                    errors[source["id"]] = str(error)
        identifier = str(uuid4())
        with store.connection() as conn:
            conn.execute(
                "INSERT INTO product_searches VALUES(?,?,?,?,?)",
                (
                    identifier,
                    body.model_dump_json(),
                    json.dumps(runs),
                    json.dumps(errors),
                    utcnow(),
                ),
            )
        return await run_in_threadpool(get_search, identifier)

    @app.get("/api/products/{product_id}/candidates")
    def product_candidates(product_id: str):
        product = store.one("products", product_id)
        if not product["name"]:
            return []
        rows = store.rows(
            "SELECT * FROM offers WHERE product_id IS NULL OR product_id != ?",
            (product_id,),
        )
        query = SearchInput(
            name=product["name"],
            article=product["article"],
            manufacturer=product["manufacturer"],
            source_ids=["candidate-search"],
        )
        return rank_offers(rows, query)[:100]

    @app.get("/api/overview")
    def overview():
        return {
            "sources": store.rows(
                "SELECT count(*) count FROM sources WHERE is_active=1"
            )[0]["count"],
            "sources_total": store.rows("SELECT count(*) count FROM sources")[0][
                "count"
            ],
            "products": store.rows("SELECT count(*) count FROM products")[0]["count"],
            "watches": store.rows(
                "SELECT count(*) count FROM watchlist WHERE is_active=1"
            )[0]["count"],
            "offers": store.rows("SELECT count(*) count FROM offers")[0]["count"],
            "successful_runs": store.rows(
                "SELECT count(*) count FROM parsing_runs WHERE status='completed'"
            )[0]["count"],
            "last_updated_at": store.rows(
                "SELECT max(finished_at) stamp FROM parsing_runs WHERE status='completed'"
            )[0]["stamp"],
            "recent_offers": store.rows(
                "SELECT o.*,s.name source_name FROM offers o JOIN sources s ON s.id=o.source_id ORDER BY o.last_seen_at DESC LIMIT 5"
            ),
            "price_changes": store.rows("""
                WITH changes AS (
                    SELECT offer_id, observed_at, price, currency,
                           lag(price) OVER (
                               PARTITION BY offer_id, currency, price_unit ORDER BY observed_at
                           ) AS previous_price
                    FROM offer_history WHERE price_kind='exact' AND price IS NOT NULL
                )
                SELECT c.*, o.name FROM changes c JOIN offers o ON o.id=c.offer_id
                WHERE c.previous_price IS NOT NULL AND
                      CASE WHEN instr(c.previous_price,'.') THEN rtrim(rtrim(c.previous_price,'0'),'.')
                           ELSE c.previous_price END !=
                      CASE WHEN instr(c.price,'.') THEN rtrim(rtrim(c.price,'0'),'.')
                           ELSE c.price END
                ORDER BY c.observed_at DESC LIMIT 5
            """),
            "demo": settings.demo_mode,
        }

    return app
