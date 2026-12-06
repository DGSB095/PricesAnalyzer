import asyncio
import json
import os
from pathlib import Path

import pytest
from prices_analyzer.server.browser import Browser
from prices_analyzer.server.collector import Collector
from prices_analyzer.server.demo import local_catalog
from prices_analyzer.server.jobs import Jobs
from prices_analyzer.server.schemas import Card, Recognition, WatchInput
from prices_analyzer.server.settings import Settings
from prices_analyzer.server.storage import Store

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_BROWSER_TESTS") != "1",
    reason="Opt-in real Chromium/local HTTP integration",
)


def test_browser_semantic_navigation_and_detail_scroll(tmp_path):
    async def verify(url):
        settings = Settings(allowed_hosts=["127.0.0.1"], allow_private_hosts=True)
        async with Browser(settings) as browser:
            page = await browser.open(url)
            await page.set_content("""<nav><a aria-current="page">1</a><a href="/page2">2</a></nav>
                <button onclick="this.insertAdjacentHTML('afterend','<p>New product</p>')">Show more</button>
                <button onclick="this.insertAdjacentHTML('afterend','<p>Next view</p>')">Next page</button>
                <div style="height:1300px"></div>
                <details><summary>Description</summary><p>SKU-21</p></details>""")
            assert (await browser.next_url(page, url)).endswith("/page2")
            assert await browser.catalog_button(page, load_more=True)
            assert await page.get_by_text("New product").is_visible()
            assert await browser.catalog_button(page, load_more=False)
            assert await page.get_by_text("Next view").is_visible()
            assert await browser.scroll(page)
            assert await browser.expand_description(page)
            assert await page.get_by_text("SKU-21").is_visible()
            await page.set_content("<form><button>Next page</button></form>")
            assert not await browser.catalog_button(page, load_more=False)

    with local_catalog(tmp_path) as url:
        asyncio.run(verify(url))


def test_training_generator_groups_families_and_visible_annotations(
    tmp_path, monkeypatch
):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from training.generate import generate
    from training.train_lora import export_annotations

    asyncio.run(generate(tmp_path, per_design=3, seed=40))
    families = set()
    for split in ("train", "validation", "test"):
        directory = tmp_path / split
        rows = [
            json.loads(line)
            for line in (directory / "manifest.jsonl").read_text().splitlines()
        ]
        group = {row["family"] for row in rows}
        assert not families.intersection(group)
        families.update(group)
        assert {row["detail"] for row in rows} == {True, False}
        for row in rows:
            image = directory / row["image"]
            html = image.with_suffix(".html").read_text(encoding="utf-8")
            assert image.read_bytes().startswith(b"\x89PNG")
            for label in row["expected"]["products"]:
                assert label["name"] in html
                assert all(0 <= coordinate <= 1 for coordinate in label["card_bbox"])
    destination = tmp_path / "train.json"
    export_annotations(tmp_path / "train" / "manifest.jsonl", destination)
    annotations = json.loads(destination.read_text())
    assert len(annotations) == 6
    assert all(Path(example["image"]).is_file() for example in annotations)


def test_collector_merges_detail_from_second_viewport_and_records_check(tmp_path):
    class ViewportFixture:
        detail_calls = 0

        async def recognize(self, image, detail=False):
            assert image.startswith(b"\x89PNG")
            fields = {}
            if detail:
                self.detail_calls += 1
                if self.detail_calls % 2:
                    fields = {"price": "199 RUB", "availability_status": "in_stock"}
                else:
                    fields = {
                        "article": "A4-21",
                        "description": "Recycled paper",
                        "quantity": "9",
                    }
            return Recognition(
                products=[Card(name="Paper", price_unit="pcs", **fields)]
            )

    async def verify(url):
        config = Settings(
            database_path=tmp_path / "collect.sqlite3",
            allowed_hosts=["127.0.0.1"],
            allow_private_hosts=True,
        )
        store = Store(config.database_path)
        store.initialize()
        source = store.source("Browser test", url)
        model = ViewportFixture()
        collector = Collector(store, config, model)
        run = store.create_run(source["id"])
        await collector.run(run["id"])
        assert store.one("parsing_runs", run["id"])["status"] == "completed"
        offer = store.rows("SELECT * FROM offers")[0]
        assert (offer["price"], offer["article"], offer["quantity"]) == (
            "199",
            "A4-21",
            "9",
        )
        watch = store.watch(WatchInput(offer_id=offer["id"]).model_dump(mode="json"))
        await Jobs(store, config, collector).check_watch(watch["id"])
        assert model.detail_calls == 4
        assert len(store.history(offer["id"])) == 2
        assert store.rows(
            "SELECT error FROM watch_checks WHERE watch_id=?", (watch["id"],)
        ) == [{"error": None}]
        assert len(store.rows("SELECT run_id FROM watch_check_runs")) == 1

    with local_catalog(tmp_path) as url:
        (tmp_path / "index.html").write_text(
            '<a href="/detail.html">Paper</a>', encoding="utf-8"
        )
        (tmp_path / "detail.html").write_text(
            """<h1>Paper</h1><p>199 RUB, in stock</p><div style="height:760px"></div>
            <h2>Paper</h2><p>A4-21, Recycled paper, Stock quantity: 9</p><div style="height:600px"></div>""",
            encoding="utf-8",
        )
        asyncio.run(verify(url))
