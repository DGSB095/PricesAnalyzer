import functools
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory

import cv2
import numpy as np

from .analytics import forecast, statistics
from .collector import Collector
from .jobs import Jobs
from .schemas import Card, Recognition, WatchInput
from .storage import Store


def create_demo_pages(directory: Path):
    style = """<style>
        body { font: 20px Arial; padding: 32px; color: #18181b; background: white; }
        article { display: inline-block; vertical-align: top; width: 400px; padding: 24px;
                  border: 1px solid #bbb; margin-right: 20px; }
        h1 { font-size: 30px; } a { color: #5325b0; } p { margin: 20px 0; }
    </style>"""
    catalog = """<h1>Local test catalog — synthetic products</h1>
        <article><h2><a href="paper.html">Office paper A4</a></h2><p>Price: 349 RUB / pcs</p><p>In stock</p></article>
        <article><h2><a href="folder.html">Archive folder</a></h2><p>Price: 189 RUB / pcs</p><p>In stock</p></article>"""
    products = [
        (
            "paper.html",
            "Office paper A4",
            "349",
            "PAPER-A4",
            "White office paper, 500 sheets",
            "24",
        ),
        (
            "folder.html",
            "Archive folder",
            "189",
            "FOLDER-75",
            "Archive folder, 75 mm spine",
            "12",
        ),
    ]
    directory.joinpath("index.html").write_text(
        f"<!doctype html><meta charset='utf-8'>{style}{catalog}", encoding="utf-8"
    )
    for filename, name, price, article, description, quantity in products:
        content = f"""<!doctype html><meta charset="utf-8">{style}<h1>{name}</h1>
            <p>Current price: {price} RUB / pcs</p><p>Article: {article}</p>
            <p>Description: {description}</p><p>Stock quantity: {quantity}</p><p>In stock</p>"""
        directory.joinpath(filename).write_text(content, encoding="utf-8")
    directory.joinpath("robots.txt").write_text(
        "User-agent: *\nAllow: /\n", encoding="utf-8"
    )


@contextmanager
def local_catalog(directory: Path):
    create_demo_pages(directory)
    handler = functools.partial(SimpleHTTPRequestHandler, directory=str(directory))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/index.html"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)


class RecordedModel:
    """Explicit test double. It validates image delivery but does not recognize pixels."""

    def __init__(self):
        self.details = 0
        self.images_received = 0

    async def recognize(self, image: bytes, detail=False):
        decoded = cv2.imdecode(np.frombuffer(image, np.uint8), cv2.IMREAD_COLOR)
        if decoded is None or decoded.shape[0] < 480:
            raise ValueError("Expected a real viewport screenshot")
        self.images_received += 1
        cards = [
            Card(
                name="Office paper A4",
                price="349 RUB",
                currency="RUB",
                price_unit="pcs",
                availability_status="in_stock",
            ),
            Card(
                name="Archive folder",
                price="189 RUB",
                currency="RUB",
                price_unit="pcs",
                availability_status="in_stock",
            ),
        ]
        if detail:
            index = self.details % 2
            self.details += 1
            cards[index].article = ["PAPER-A4", "FOLDER-75"][index]
            cards[index].description = [
                "White office paper, 500 sheets",
                "Archive folder, 75 mm spine",
            ][index]
            cards[index].quantity = ["24", "12"][index]
            return Recognition(products=[cards[index]])
        return Recognition(products=cards)


def synthetic_history(days=60):
    now = datetime.now(timezone.utc)
    return [
        {
            "observed_at": (now - timedelta(days=days - index - 1)).isoformat(),
            "price": str(100 + index * 2),
            "currency": "RUB",
            "price_unit": "pcs",
            "price_kind": "exact",
            "quantity": None,
        }
        for index in range(days)
    ]


async def demo(settings, fixture_model=False):
    with TemporaryDirectory(prefix="prices-demo-") as temporary:
        directory = Path(temporary)
        config = settings.model_copy(
            update={
                "database_path": directory / "demo.sqlite3",
                "allowed_hosts": ["127.0.0.1"],
                "allow_private_hosts": True,
                "max_pages": 1,
                "max_screenshots": 5,
                "max_detail_pages": 2,
            }
        )
        store = Store(config.database_path)
        store.initialize()
        model = RecordedModel() if fixture_model else None
        collector = Collector(store, config, model)
        with local_catalog(directory) as url:
            source = store.source("Local synthetic catalog", url)
            run = store.create_run(source["id"])
            await collector.run(run["id"])
            offers = store.rows("SELECT * FROM offers ORDER BY created_at")
            if not offers:
                return {
                    "mode": "recorded-model" if fixture_model else "live-ollama",
                    "run": store.one("parsing_runs", run["id"]),
                    "message": "No products collected; see run error",
                }
            watch = store.watch(
                WatchInput(offer_id=offers[0]["id"]).model_dump(mode="json")
            )
            jobs = Jobs(store, config, collector)
            await jobs.check_watch(watch["id"])
            history = store.history(offers[0]["id"])
            return {
                "mode": "recorded-model" if fixture_model else "live-ollama",
                "database": "temporary, discarded after demo",
                "run": store.one("parsing_runs", run["id"]),
                "offers": offers,
                "monitoring": store.one("watchlist", watch["id"]),
                "observations": len(history),
                "statistics": statistics(history),
                "synthetic_forecast_separate_from_database": forecast(
                    "SYNTHETIC-DEMO", synthetic_history()
                ),
                "screenshots_received": model.images_received if model else None,
            }


def forecast_demo():
    from math import pi, sin
    from random import Random

    random = Random(9343)
    scenarios = {
        "stable": lambda day: 160,
        "rising": lambda day: 100 + day,
        "falling": lambda day: 260 - day,
        "noisy": lambda day: 160 + random.randint(-15, 15),
        "step": lambda day: 150 if day < 100 else 195,
        "seasonal": lambda day: 160 + 15 * sin(day * 2 * pi / 30),
    }
    result = {}
    for name, price in scenarios.items():
        history = synthetic_history(150)
        for day, observation in enumerate(history):
            observation["price"] = f"{price(day):.2f}"
        result[name] = {
            "statistics": statistics(history),
            "forecast": forecast(name, history, 14, "all"),
        }
    return {"mode": "synthetic", "scenarios": result}


def seed_demo(store: Store):
    """Create a clearly labelled price series in a separate, initially empty database."""
    from .normalization import normalize_card

    store.initialize()
    existing = store.rows("SELECT id, url FROM sources")
    demo_url = "https://demo.invalid/synthetic-price-series"
    source = next((row for row in existing if row["url"] == demo_url), None)
    if existing and source is None:
        raise ValueError("Initialize demo data in a separate, empty database")
    if source is None:
        source = store.source("Синтетика · учебный ряд", demo_url, is_active=False)
    today = datetime.now(timezone.utc).date()
    with store.connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        first, last = conn.execute(
            """SELECT min(h.observed_at), max(h.observed_at)
               FROM offer_history h JOIN offers o ON o.id=h.offer_id
               WHERE o.source_id=?""",
            (source["id"],),
        ).fetchone()
        origin = (
            datetime.fromisoformat(first).date()
            if first
            else today - timedelta(days=149)
        )
        next_day = (
            datetime.fromisoformat(last).date() + timedelta(days=1) if last else origin
        )
        observations = max(0, (today - next_day).days + 1)
        for offset in range(observations):
            date = next_day + timedelta(days=offset)
            day = (date - origin).days
            item = normalize_card(
                Card(
                    name="Учебный товар · синтетические данные",
                    article="SYNTH-150",
                    price=f"{100 + day * 2} RUB / pcs",
                    quantity=str(10 + day % 8),
                    availability_status="in_stock",
                    description="150 учебных наблюдений для демонстрации прогнозов.",
                )
            )
            store.save_observation(
                source["id"],
                None,
                item,
                f"{date.isoformat()}T00:00:00+00:00",
                {"mode": "synthetic"},
                connection=conn,
            )
    return {"mode": "synthetic", "observations_added": observations}
