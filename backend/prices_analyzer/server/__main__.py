import argparse
import asyncio
import json
import logging
from pathlib import Path

from .analytics import forecast, statistics
from .jobs import Jobs
from .migration import import_legacy
from .schemas import WatchInput
from .settings import Settings
from .storage import MIGRATIONS, Store, backup_database


def main():
    parser = argparse.ArgumentParser(description="PricesAnalyzer visual backend")
    parser.add_argument("--db", type=Path)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init-db")
    doctor = commands.add_parser("doctor")
    doctor.add_argument("--probe-model", action="store_true")
    backup = commands.add_parser("backup")
    backup.add_argument("path", type=Path)
    migration = commands.add_parser("import-legacy")
    migration.add_argument("path", type=Path)
    add = commands.add_parser("add-source")
    add.add_argument("name")
    add.add_argument("url")
    add.add_argument("--mode", choices=["basic", "extended"], default="extended")
    run = commands.add_parser("run")
    run.add_argument("source_id")
    commands.add_parser("offers")
    history = commands.add_parser("history")
    history.add_argument("offer_id")
    watch = commands.add_parser("watch")
    watch.add_argument("offer_id")
    watch.add_argument("--interval", type=int, default=86400)
    check = commands.add_parser("check")
    check.add_argument("watch_id")
    commands.add_parser("check-all")
    stats = commands.add_parser("analytics")
    stats.add_argument("offer_id")
    prediction = commands.add_parser("forecast")
    prediction.add_argument("offer_id")
    prediction.add_argument("--method", default="auto")
    prediction.add_argument("--window", type=int, default=7)
    prediction.add_argument("--horizon", type=int, choices=[7, 14, 30], default=7)
    serve = commands.add_parser("serve")
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument("--host", default="127.0.0.1")
    commands.add_parser("demo-seed")
    commands.add_parser("forecast-demo")
    demo = commands.add_parser("demo")
    demo.add_argument(
        "--fixture-model",
        action="store_true",
        help="Explicit recorded model response; real browser, not real inference",
    )
    args = parser.parse_args()
    settings = Settings()
    if args.db:
        settings.database_path = args.db
    logging.basicConfig(
        level=settings.log_level,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    if args.command == "backup":
        print(backup_database(args.path))
        return
    if args.command == "doctor":
        from .diagnostics import diagnose

        print(
            json.dumps(
                asyncio.run(diagnose(settings, args.probe_model)),
                ensure_ascii=False,
                indent=2,
            )
        )
        return
    if args.command == "forecast-demo":
        from .demo import forecast_demo

        print(json.dumps(forecast_demo(), ensure_ascii=False, indent=2))
        return
    if args.command == "serve":
        import uvicorn

        from .api import create_app

        uvicorn.run(create_app(settings), host=args.host, port=args.port)
        return
    if args.command == "demo-seed":
        from .demo import seed_demo

        if not settings.demo_mode or not args.db:
            parser.error("demo-seed requires DEMO_MODE=true and an explicit --db")
        print(json.dumps(seed_demo(Store(args.db)), ensure_ascii=False))
        return
    if args.command == "demo":
        from .demo import demo

        print(
            json.dumps(
                asyncio.run(demo(settings, args.fixture_model)),
                ensure_ascii=False,
                indent=2,
            )
        )
        return
    store = Store(settings.database_path)
    store.initialize()
    result = None
    if args.command == "init-db":
        result = {"database": str(store.path), "schema": max(MIGRATIONS)}
    elif args.command == "import-legacy":
        result = import_legacy(store, args.path)
    elif args.command == "add-source":
        from .browser import UrlPolicy

        UrlPolicy(settings).validate(args.url)
        result = store.source(args.name, args.url, mode=args.mode)
    elif args.command == "run":

        async def run_source():
            jobs = Jobs(store, settings)
            await jobs.start()
            try:
                run = jobs.submit(args.source_id)
                await jobs.queue.join()
                return store.one("parsing_runs", run["id"])
            finally:
                await jobs.stop()

        result = asyncio.run(run_source())
    elif args.command == "offers":
        result = store.rows("SELECT * FROM offers")
    elif args.command == "history":
        result = store.history(args.offer_id)
    elif args.command == "watch":
        values = WatchInput(offer_id=args.offer_id, monitoring_interval=args.interval)
        result = store.watch(values.model_dump(mode="json"))
    elif args.command in {"check", "check-all"}:

        async def check():
            jobs = Jobs(store, settings)
            await jobs.start()
            try:
                identifiers = (
                    [args.watch_id]
                    if args.command == "check"
                    else [
                        row["id"]
                        for row in store.rows(
                            "SELECT id FROM watchlist WHERE is_active=1"
                        )
                    ]
                )
                for identifier in identifiers:
                    jobs.submit_watch(identifier)
                await jobs.queue.join()
            finally:
                await jobs.stop()
            return store.rows("SELECT * FROM watchlist")

        result = asyncio.run(check())
    elif args.command == "analytics":
        result = statistics(store.history(args.offer_id))
    elif args.command == "forecast":
        result = forecast(
            args.offer_id,
            store.history(args.offer_id),
            args.horizon,
            args.method,
            args.window,
        )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
