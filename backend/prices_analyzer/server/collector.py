import asyncio
import logging
from hashlib import sha256

import cv2
import numpy as np

from .ai import ModelError, VisionClient
from .browser import AccessRestricted, Browser, match_link
from .normalization import identity_keys, normalize_card
from .search import identifier, normalized
from .settings import Settings
from .storage import Store, utcnow

logger = logging.getLogger(__name__)


def merge_detail(catalog: dict, detail: dict) -> tuple[dict, list[str]]:
    same_article = catalog.get("article") and identifier(
        catalog["article"]
    ) == identifier(detail.get("article"))
    same_name = (
        catalog.get("name")
        and detail.get("name")
        and normalized(catalog["name"]) == normalized(detail["name"])
    )
    if not (same_article or same_name):
        raise ValueError("Detail page does not match the catalog product")
    if catalog.get("article") and detail.get("article") and not same_article:
        raise ValueError("Detail article conflicts with the catalog")
    if catalog.get("manufacturer") and detail.get("manufacturer"):
        if normalized(catalog["manufacturer"]) != normalized(detail["manufacturer"]):
            raise ValueError("Detail manufacturer conflicts with the catalog")
    result = dict(catalog)
    conflicts = []
    for key, value in detail.items():
        if value is None or key in {
            "product_url",
            "price_kind",
            "raw_price",
            "price",
            "currency",
        }:
            continue
        if result.get(key) is None:
            result[key] = value
        elif result[key] != value:
            conflicts.append(key)
    if catalog.get("price") is None and detail.get("price") is not None:
        for key in ("price", "currency", "price_kind", "raw_price"):
            result[key] = detail.get(key)
    elif (
        detail.get("price") == catalog.get("price") and catalog.get("currency") is None
    ):
        result["currency"] = detail.get("currency")
    elif detail.get("price") is not None and (
        detail["price"],
        detail.get("currency"),
    ) != (
        catalog.get("price"),
        catalog.get("currency"),
    ):
        conflicts.append("price")
    return result, conflicts


class Collector:
    def __init__(self, store: Store, settings: Settings, model=None):
        self.store = store
        self.settings = settings
        self.model = model or VisionClient(settings)
        self.screenshots = 0
        self.stage = "open"
        self.active_run_id = None
        self.catalog_frames = set()

    async def run(self, run_id: str, offer_ids: list[str] | None = None):
        self.active_run_id = run_id
        run = self.store.one("parsing_runs", run_id)
        source = self.store.one("sources", run["source_id"])
        self.screenshots = 0
        self.catalog_frames.clear()
        self.stage = "open"
        with self.store.connection() as conn:
            conn.execute(
                "UPDATE parsing_runs SET status='running' WHERE id=?", (run_id,)
            )
        logger.info("Starting run=%s source=%s", run_id, source["id"])
        try:
            async with asyncio.timeout(self.settings.source_timeout):
                async with Browser(self.settings) as browser:
                    if offer_ids is not None:
                        await self.monitor(browser, run_id, source, offer_ids)
                    else:
                        await self.catalog(browser, run_id, source)
        except asyncio.CancelledError:
            with self.store.connection() as conn:
                conn.execute(
                    "UPDATE parsing_runs SET status='cancelled',finished_at=? WHERE id=?",
                    (utcnow(), run_id),
                )
            raise
        except Exception as error:
            self.store.error(run_id, source["url"], self.stage, error)
        current = self.store.one("parsing_runs", run_id)
        status = "completed"
        if current["errors_count"]:
            status = "partial" if current["products_found"] else "failed"
        with self.store.connection() as conn:
            conn.execute(
                "UPDATE parsing_runs SET status=?,finished_at=? WHERE id=?",
                (status, utcnow(), run_id),
            )
            if status in {"completed", "partial"}:
                conn.execute(
                    "UPDATE sources SET last_parsed_at=? WHERE id=?",
                    (utcnow(), source["id"]),
                )
        logger.info("Finished run=%s status=%s", run_id, status)

    def save(
        self, run_id: str, source_id: str, item: dict, provenance: dict, offer_id=None
    ):
        self.stage = "save"
        self.store.save_observation(
            source_id,
            run_id,
            item,
            provenance=provenance,
            offer_id=offer_id,
            count_for_run=True,
        )

    async def extract(self, browser, page, detail=False, deduplicate=False):
        if self.screenshots >= self.settings.max_screenshots:
            raise ValueError("MAX_SCREENSHOTS limit reached")
        self.screenshots += 1
        self.stage = "screenshot"
        screenshot = await browser.screenshot(page)
        if deduplicate:
            fingerprint = sha256(screenshot).digest()
            if fingerprint in self.catalog_frames:
                return None
            self.catalog_frames.add(fingerprint)
        self.stage = "recognition"
        result = await self.model.recognize(screenshot, detail=detail)
        if result.blocked:
            raise AccessRestricted(
                "Model detected access restriction; collection stopped"
            )
        products = result.products
        if not detail and self.screenshots < self.settings.max_screenshots:
            for index, card in enumerate(products):
                if not card.card_bbox or (
                    card.confidence is None or card.confidence >= 0.6
                ):
                    continue
                image = cv2.imdecode(
                    np.frombuffer(screenshot, np.uint8), cv2.IMREAD_COLOR
                )
                height, width = image.shape[:2]
                left, top, right, bottom = card.card_bbox
                crop = image[
                    int(top * height) : int(bottom * height),
                    int(left * width) : int(right * width),
                ]
                if min(crop.shape[:2]) < 40:
                    continue
                encoded, png = cv2.imencode(".png", crop)
                if not encoded:
                    break
                self.screenshots += 1
                try:
                    retry = await self.model.recognize(png.tobytes())
                except ModelError as error:
                    logger.warning("Card verification failed: %s", error)
                    break
                if retry.blocked:
                    raise AccessRestricted(
                        "Model detected access restriction in card image"
                    )
                if len(retry.products) == 1:
                    candidate = retry.products[0]
                    if normalized(candidate.name) and normalized(
                        candidate.name
                    ) == normalized(card.name):
                        try:
                            merge_detail(
                                normalize_card(card), normalize_card(candidate)
                            )
                        except ValueError:
                            break
                        updates = {
                            field: getattr(candidate, field)
                            for field in type(card).model_fields
                            if getattr(card, field) is None
                            and getattr(candidate, field) is not None
                        }
                        # Price and currency are a pair. Keep the original box in viewport coordinates.
                        if card.price is not None:
                            updates.pop("currency", None)
                        if (
                            candidate.price is not None
                            and card.currency
                            and candidate.currency != card.currency
                        ):
                            updates.pop("price", None)
                        products[index] = card.model_copy(update=updates)
                break
        return products

    async def detail(self, browser, page, expected, fields):
        combined = None
        conflicts = set()
        for index in range(self.settings.max_detail_screenshots):
            if self.screenshots >= self.settings.max_screenshots:
                break
            if index and not await browser.scroll(page):
                if not await browser.expand_description(page):
                    break
            cards = await self.extract(browser, page, detail=True)
            if len(cards) != 1:
                continue
            candidate = normalize_card(cards[0], expected["product_url"])
            if index and not candidate.get("name") and not candidate.get("article"):
                # An anonymous fragment cannot establish that it belongs to the main product.
                continue
            try:
                merge_detail(expected, candidate)
            except ValueError:
                continue
            if combined is None:
                combined = candidate
            else:
                identity = {
                    field: combined.get(field) or expected.get(field)
                    for field in ("name", "article")
                }
                combined, disagreements = merge_detail(
                    dict(combined, **identity), candidate
                )
                conflicts.update(disagreements)
            if all(
                combined.get(field) is not None or expected.get(field) is not None
                for field in fields
            ):
                break
        if combined is None:
            raise ValueError(
                "Main product identity could not be verified on the detail page"
            )
        return combined, sorted(conflicts)

    async def catalog(self, browser: Browser, run_id: str, source: dict):
        next_url = source["url"]
        visited, seen = set(), set()
        details = 0
        catalog_pages = 0
        while catalog_pages < self.settings.max_pages:
            if (
                not next_url
                or next_url in visited
                or self.screenshots >= self.settings.max_screenshots
            ):
                break
            visited.add(next_url)
            catalog_pages += 1
            self.stage = "open"
            page = await browser.open(next_url)
            with self.store.connection() as conn:
                conn.execute(
                    "UPDATE parsing_runs SET pages_processed=pages_processed+1 WHERE id=?",
                    (run_id,),
                )
            next_url = None
            try:
                while self.screenshots < self.settings.max_screenshots:
                    cards = await self.extract(browser, page, deduplicate=True)
                    if cards is None:
                        break
                    links = await browser.links(page)
                    next_url = await browser.next_url(page, source["url"]) or next_url
                    for card in cards:
                        if (
                            self.store.one("parsing_runs", run_id)["products_found"]
                            >= self.settings.max_products
                        ):
                            return
                        try:
                            url = match_link(
                                card,
                                links,
                                self.settings,
                                browser.policy,
                                source["url"],
                            )
                            self.stage = "normalization"
                            item = normalize_card(card, url)
                            if url:
                                item["image_url"] = browser.product_image(
                                    links, url, source["url"]
                                )
                            key = identity_keys(item)[0]
                            if key in seen:
                                continue
                            provenance = {
                                "catalog_url": page.url,
                                "catalog": item.copy(),
                                "conflicts": [],
                            }
                            cached = (
                                self.store.rows(
                                    "SELECT article,description FROM offers WHERE source_id=? AND product_url=?",
                                    (source["id"], url),
                                )
                                if url
                                else []
                            )
                            if len(cached) == 1:
                                for field in ("article", "description"):
                                    if item.get(field) is None:
                                        item[field] = cached[0][field]
                                provenance["cached_static_fields"] = cached[0]
                            missing = any(
                                item.get(field) is None
                                for field in (
                                    "article",
                                    "description",
                                    "price",
                                    "quantity",
                                    "currency",
                                )
                            )
                            if (
                                source["mode"] == "extended"
                                and url
                                and missing
                                and details < self.settings.max_detail_pages
                                and self.screenshots < self.settings.max_screenshots
                            ):
                                details += 1
                                try:
                                    self.stage = "detail_open"
                                    detail_page = await browser.open(url)
                                    with self.store.connection() as conn:
                                        conn.execute(
                                            "UPDATE parsing_runs SET pages_processed=pages_processed+1 WHERE id=?",
                                            (run_id,),
                                        )
                                    try:
                                        detail, detail_conflicts = await self.detail(
                                            browser,
                                            detail_page,
                                            item,
                                            (
                                                "article",
                                                "description",
                                                "price",
                                                "quantity",
                                                "currency",
                                            ),
                                        )
                                        item, conflicts = merge_detail(item, detail)
                                        provenance.update(
                                            detail=detail,
                                            conflicts=sorted(
                                                set(conflicts + detail_conflicts)
                                            ),
                                            detail_url=url,
                                        )
                                    finally:
                                        await detail_page.close()
                                except AccessRestricted:
                                    raise
                                except Exception as error:
                                    self.store.error(run_id, url, self.stage, error)
                            self.save(run_id, source["id"], item, provenance)
                            seen.add(key)
                        except AccessRestricted:
                            raise
                        except Exception as error:
                            self.store.error(run_id, page.url, self.stage, error)
                    if await browser.scroll(page) or await browser.catalog_button(
                        page, load_more=True
                    ):
                        continue
                    if not next_url and catalog_pages < self.settings.max_pages:
                        if await browser.catalog_button(page, load_more=False):
                            catalog_pages += 1
                            visited.add(page.url)
                            with self.store.connection() as conn:
                                conn.execute(
                                    "UPDATE parsing_runs SET pages_processed=pages_processed+1 WHERE id=?",
                                    (run_id,),
                                )
                            continue
                    break
            finally:
                await page.close()
        if not self.store.one("parsing_runs", run_id)["products_found"]:
            raise ValueError("No identifiable products were found")

    async def find_monitored(self, browser, source, old):
        if not old.get("article"):
            raise ValueError(
                "No direct URL or article available for bounded catalog lookup"
            )
        page = await browser.open(source["url"])
        matches = {}
        try:
            for index in range(
                min(
                    3,
                    self.settings.max_pages,
                    self.settings.max_screenshots - self.screenshots,
                )
            ):
                if index and not await browser.scroll(page):
                    break
                cards = await self.extract(browser, page)
                links = await browser.links(page)
                for card in cards:
                    url = match_link(
                        card, links, self.settings, browser.policy, source["url"]
                    )
                    item = normalize_card(card, url)
                    if identifier(item.get("article")) != identifier(old["article"]):
                        continue
                    try:
                        merge_detail(old, item)
                    except ValueError:
                        continue
                    key = (
                        normalized(item.get("name")),
                        url,
                        item.get("price"),
                        item.get("quantity"),
                    )
                    matches[key] = item
        finally:
            await page.close()
        if len(matches) != 1:
            raise ValueError("Catalog lookup found no unambiguous exact article match")
        return next(iter(matches.values()))

    async def monitor(
        self, browser: Browser, run_id: str, source: dict, offer_ids: list[str]
    ):
        if len(offer_ids) > self.settings.max_detail_pages:
            raise ValueError(
                "Monitoring set exceeds MAX_DETAIL_PAGES; split the watchlist"
            )
        for offer_id in offer_ids:
            old = self.store.one("offers", offer_id)
            try:
                if not old["product_url"]:
                    item = await self.find_monitored(browser, source, old)
                    self.save(
                        run_id,
                        source["id"],
                        item,
                        {"mode": "monitoring_catalog"},
                        offer_id,
                    )
                    with self.store.connection() as conn:
                        conn.execute(
                            "UPDATE parsing_runs SET pages_processed=pages_processed+1 WHERE id=?",
                            (run_id,),
                        )
                    continue
                self.stage = "detail_open"
                browser.policy.validate(old["product_url"], source["url"])
                page = await browser.open(old["product_url"])
                try:
                    expected = dict(
                        old, price=None, quantity=None, availability_status=None
                    )
                    item, conflicts = await self.detail(
                        browser,
                        page,
                        expected,
                        ("price", "quantity", "availability_status"),
                    )
                    for field in (
                        "name",
                        "article",
                        "description",
                        "price_unit",
                        "external_id",
                    ):
                        item[field] = item.get(field) or old.get(field)
                    self.save(
                        run_id,
                        source["id"],
                        item,
                        {
                            "detail_url": page.url,
                            "mode": "monitoring",
                            "conflicts": conflicts,
                        },
                        offer_id,
                    )
                    with self.store.connection() as conn:
                        conn.execute(
                            "UPDATE parsing_runs SET pages_processed=pages_processed+1 WHERE id=?",
                            (run_id,),
                        )
                finally:
                    await page.close()
            except AccessRestricted:
                raise
            except Exception as error:
                self.store.error(run_id, old["product_url"], self.stage, error)
