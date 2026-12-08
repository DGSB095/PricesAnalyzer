import asyncio
import ipaddress
import logging
import re
import socket
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import cv2
import httpx
import numpy as np
from playwright.async_api import Error as PlaywrightError
from playwright.async_api import Page, async_playwright

from .normalization import normalize_url
from .settings import Settings

logger = logging.getLogger(__name__)
USER_AGENT = "PricesAnalyzer/0.2 (product monitoring)"
NEXT_LABEL = re.compile(r"^(next(?: page)?|следующая(?: страница)?|далее|[›»→])$", re.I)
MORE_LABEL = re.compile(
    r"^(load more|show more|show more products|показать ещё|показать еще|загрузить ещё)$",
    re.I,
)


class AccessRestricted(RuntimeError):
    pass


class UrlPolicy:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.robots: dict[str, RobotFileParser] = {}
        self.clients: dict[str, httpx.AsyncClient] = {}

    async def close(self):
        await asyncio.gather(*(client.aclose() for client in self.clients.values()))

    def validate(self, url: str, origin: str | None = None) -> str:
        url = normalize_url(url)
        parts = urlsplit(url)
        if parts.hostname not in self.settings.allowed_hosts:
            raise AccessRestricted(f"Host is not in ALLOWED_HOSTS: {parts.hostname}")
        if origin and (parts.scheme, parts.netloc) != (
            urlsplit(origin).scheme,
            urlsplit(origin).netloc,
        ):
            raise AccessRestricted(
                "Navigation outside the source origin is not allowed"
            )
        if re.search(
            r"/(?:checkout|cart|basket|login|signin|auth|payment|account)(?:/|$)",
            parts.path,
            re.I,
        ):
            raise AccessRestricted("This URL is not a product page")
        return url

    async def validate_network(self, url: str):
        parts = urlsplit(self.validate(url))
        addresses = await asyncio.to_thread(
            socket.getaddrinfo,
            parts.hostname,
            parts.port or (443 if parts.scheme == "https" else 80),
            type=socket.SOCK_STREAM,
        )
        if not self.settings.allow_private_hosts and any(
            not address.is_global or address.is_multicast
            for address in (ipaddress.ip_address(record[4][0]) for record in addresses)
        ):
            raise AccessRestricted("Private or non-public network address is blocked")
        if not addresses:
            raise AccessRestricted("Source DNS did not return an address")
        return addresses[0][4][0]

    async def fetch(self, url, method="GET", headers=None, limit=16 * 1024 * 1024):
        ip = await self.validate_network(url)
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        client = self.clients.get(origin)
        if client is None:
            client = httpx.AsyncClient(
                timeout=self.settings.page_timeout,
                trust_env=False,
                follow_redirects=False,
            )
            self.clients[origin] = client
        # Connect to the checked address, while retaining the original virtual host and TLS identity.
        request = httpx.Request(
            method,
            httpx.URL(url).copy_with(host=ip),
            headers={**(headers or {}), "Host": parts.netloc, "User-Agent": USER_AGENT},
            extensions={"sni_hostname": parts.hostname},
        )
        response = await client.send(request, stream=True)
        try:
            if response.is_redirect:
                location = response.headers.get("location")
                if location:
                    self.validate(urljoin(url, location), origin)
                raise AccessRestricted("HTTP redirect blocked; use the canonical URL")
            body = bytearray()
            async for chunk in response.aiter_bytes(chunk_size=65536):
                body.extend(chunk)
                if len(body) > limit:
                    raise AccessRestricted("Page resource exceeds the size limit")
            headers = {
                key: value
                for key, value in response.headers.items()
                if key
                not in {
                    "content-encoding",
                    "content-length",
                    "transfer-encoding",
                    "connection",
                }
            }
            return httpx.Response(
                response.status_code, headers=headers, content=bytes(body)
            )
        finally:
            await response.aclose()

    async def check_robots(self, url: str):
        self.validate(url)
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self.robots:
            response = await self.fetch(origin + "/robots.txt", limit=512 * 1024)
            parser = RobotFileParser()
            parser.set_url(origin + "/robots.txt")
            if response.status_code == 404:
                parser.parse([])
            elif response.status_code == 200:
                parser.parse(response.text.splitlines())
            else:
                raise AccessRestricted(
                    f"Cannot establish robots permission: HTTP {response.status_code}"
                )
            self.robots[origin] = parser
        parser = self.robots[origin]
        if not parser.can_fetch(USER_AGENT, url):
            raise AccessRestricted("robots.txt disallows this page")
        await asyncio.sleep(max(0.5, parser.crawl_delay(USER_AGENT) or 0))


class Browser:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.policy = UrlPolicy(settings)
        self.origins = {}
        self.navigation_errors = {}

    async def __aenter__(self):
        self.playwright = await async_playwright().start()
        try:
            self.browser = await self.playwright.chromium.launch(
                headless=self.settings.browser_headless,
                args=["--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND"],
            )
            self.context = await self.browser.new_context(
                viewport={
                    "width": self.settings.viewport_width,
                    "height": self.settings.viewport_height,
                },
                device_scale_factor=1,
                user_agent=USER_AGENT,
                service_workers="block",
                accept_downloads=False,
            )
            self.context.set_default_timeout(self.settings.page_timeout * 1000)
            await self.context.route("**/*", self.route)
            await self.context.route_web_socket("**/*", self.block_web_socket)
            return self
        except BaseException:
            await self.playwright.stop()
            raise

    async def __aexit__(self, *args):
        try:
            await self.browser.close()
        finally:
            await self.playwright.stop()
            await self.policy.close()

    @staticmethod
    async def block_web_socket(socket):
        await socket.close()

    async def route(self, route):
        navigation_page = None
        try:
            if route.request.method not in {"GET", "HEAD"}:
                await route.abort()
                return
            if route.request.is_navigation_request():
                navigation_page = route.request.frame.page
                origin = self.origins.get(navigation_page)
                if origin is None:
                    raise AccessRestricted("Unrequested navigation")
                self.policy.validate(route.request.url, origin)
                await self.policy.check_robots(route.request.url)
            headers = {
                key: value
                for key, value in route.request.headers.items()
                if key in {"accept", "accept-language", "range", "cookie"}
            }
            response = await self.policy.fetch(
                route.request.url, route.request.method, headers
            )
            await route.fulfill(
                status=response.status_code,
                headers=dict(response.headers),
                body=response.content,
            )
        except (ValueError, AccessRestricted, OSError, httpx.HTTPError) as error:
            if navigation_page is not None:
                self.navigation_errors[navigation_page] = error
            await route.abort()

    async def open(self, url: str) -> Page:
        await self.policy.check_robots(url)
        logger.info("Opening page %s", url)
        page = await self.context.new_page()
        self.origins[page] = url
        page.on("close", lambda: self.origins.pop(page, None))
        try:
            try:
                response = await page.goto(
                    url,
                    wait_until="domcontentloaded",
                    timeout=self.settings.page_timeout * 1000,
                )
            except PlaywrightError as error:
                reason = self.navigation_errors.pop(page, None)
                if reason is not None:
                    raise reason from error
                raise
            if response is None or response.status >= 400:
                raise AccessRestricted(
                    f"Page unavailable: HTTP {response.status if response else 'unknown'}"
                )
            self.policy.validate(page.url, url)
            await page.wait_for_timeout(500)
            title = (await page.title()).lower()
            if any(
                term in title
                for term in (
                    "captcha",
                    "access denied",
                    "just a moment",
                    "sign in",
                    "вход в",
                )
            ):
                raise AccessRestricted(
                    "Access restriction detected; no bypass attempted"
                )
            return page
        except BaseException:
            await page.close()
            raise
        finally:
            self.navigation_errors.pop(page, None)

    async def screenshot(self, page: Page) -> bytes:
        raw = await page.screenshot(full_page=False, type="png")
        image = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            raise ValueError("Invalid screenshot")
        # Preserve text size and geometry; no arbitrary crop or upscaling.
        success, encoded = cv2.imencode(".png", image)
        if not success:
            raise ValueError("Cannot encode screenshot")
        logger.info("Screenshot captured %sx%s", image.shape[1], image.shape[0])
        return encoded.tobytes()

    async def scroll(self, page: Page) -> bool:
        before = await page.evaluate("window.scrollY")
        await page.evaluate(
            "distance => window.scrollBy(0, distance)",
            int(self.settings.viewport_height * 0.75),
        )
        await page.wait_for_timeout(500)
        return await page.evaluate("window.scrollY") > before

    async def links(self, page: Page) -> list[dict]:
        return await page.locator(
            "a[href]"
        ).evaluate_all("""anchors => anchors.map(a => {
            const r = a.getBoundingClientRect();
            return {url: a.href, text: (a.getAttribute('title') || a.innerText || a.getAttribute('aria-label') || '').trim(),
                    visible_text: a.innerText.trim(),
                    rel: a.rel, image: a.querySelector('img')?.currentSrc, x: r.x, y: r.y, width: r.width, height: r.height};
        }).filter(a => a.width > 0 && a.height > 0 && a.x >= 0 && a.y >= 0 && a.y < innerHeight)""")

    def product_image(self, links, product_url, origin):
        candidates = set()
        for link in links:
            if not link.get("image"):
                continue
            try:
                if self.policy.validate(link["url"], origin) == product_url:
                    candidates.add(self.policy.validate(link["image"]))
            except (ValueError, AccessRestricted):
                continue
        return next(iter(candidates)) if len(candidates) == 1 else None

    async def expand_description(self, page: Page) -> bool:
        summaries = page.locator("details:not([open]) > summary").filter(
            has_text=re.compile(
                r"^(description|specifications|product details|описание|характеристики)$",
                re.I,
            ),
        )
        if await summaries.count() != 1 or not await summaries.is_visible():
            return False
        await summaries.evaluate(
            "summary => { summary.parentElement.open = true; summary.scrollIntoView(); }"
        )
        return True

    async def next_url(self, page: Page, origin: str) -> str | None:
        candidates = await page.locator("a[href], link[rel~=next]").evaluate_all("""elements => {
            const current = document.querySelector('[aria-current=page]');
            const number = Number(current?.textContent.trim());
            const navigation = current?.closest('nav, [role=navigation]');
            return elements.map(element => ({
                url: element.href, rel: element.rel,
                label: (element.getAttribute('aria-label') || element.textContent).trim(),
                numbered: number > 0 && navigation?.contains(element) &&
                          element.textContent.trim() === String(number + 1)
            }));
        }""")
        for candidate in sorted(
            candidates, key=lambda row: "next" not in row["rel"].lower().split()
        ):
            if not (
                "next" in candidate["rel"].lower().split()
                or candidate["numbered"]
                or NEXT_LABEL.fullmatch(candidate["label"])
            ):
                continue
            try:
                url = self.policy.validate(candidate["url"], origin)
            except (ValueError, AccessRestricted):
                continue
            if url != normalize_url(page.url):
                return url
        return None

    async def catalog_button(self, page: Page, load_more: bool) -> bool:
        controls = page.get_by_role(
            "button", name=MORE_LABEL if load_more else NEXT_LABEL
        )
        if (
            await controls.count() != 1
            or not await controls.is_visible()
            or not await controls.is_enabled()
        ):
            return False
        safe = await controls.evaluate("""element => !element.closest(
            'form, [contenteditable=true]'
        ) && !element.hasAttribute('form')""")
        if not safe:
            return False
        await self.policy.check_robots(page.url)
        await controls.click()
        await page.wait_for_timeout(500)
        return True


def match_link(
    card, links: list[dict], settings: Settings, policy: UrlPolicy, origin: str
) -> str | None:
    candidates = set()
    positioned = set()
    name = " ".join((card.name or "").casefold().split())
    if not name:
        return None
    for link in links:
        labels = (link["text"], link.get("visible_text", ""))
        if all(" ".join(label.casefold().split()) != name for label in labels):
            continue
        try:
            url = policy.validate(link["url"], origin)
        except (ValueError, AccessRestricted):
            continue
        candidates.add(url)
        if card.card_bbox:
            left, top, right, bottom = card.card_bbox
            x = (link["x"] + link["width"] / 2) / settings.viewport_width
            y = (link["y"] + link["height"] / 2) / settings.viewport_height
            if left <= x <= right and top <= y <= bottom:
                positioned.add(url)
    if len(candidates) == 1:
        return next(iter(candidates))
    return next(iter(positioned)) if len(positioned) == 1 else None
