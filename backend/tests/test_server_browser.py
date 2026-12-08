import asyncio
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

import pytest

from prices_analyzer.server.browser import AccessRestricted, Browser
from prices_analyzer.server.demo import demo
from prices_analyzer.server.settings import Settings


@pytest.mark.skipif(
    os.environ.get("RUN_BROWSER_TESTS") != "1",
    reason="Opt-in real Chromium/local HTTP integration",
)
def test_real_screenshots_details_storage_and_monitoring():
    result = asyncio.run(demo(Settings(), fixture_model=True))
    assert result["mode"] == "recorded-model"
    assert result["run"]["status"] == "completed"
    assert len(result["offers"]) == 2
    assert result["screenshots_received"] >= 4
    assert result["offers"][0]["article"] == "PAPER-A4"
    assert result["observations"] == 2
    assert result["monitoring"]["last_error"] is None


@pytest.mark.skipif(
    os.environ.get("RUN_BROWSER_TESTS") != "1",
    reason="Opt-in real Chromium/local HTTP integration",
)
def test_browser_stops_at_redirects_robots_denials_and_missing_pages():
    paths = []

    class Catalog(BaseHTTPRequestHandler):
        def do_GET(self):
            paths.append(self.path)
            if self.path == "/":
                self.send_response(302)
                self.send_header("Location", "/canonical")
            elif self.path == "/robots.txt":
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"User-agent: *\nDisallow: /blocked\n")
                return
            elif self.path == "/missing":
                self.send_response(404)
            else:
                self.send_response(200)
            self.end_headers()

    with ThreadingHTTPServer(("127.0.0.1", 0), Catalog) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:

            async def visit():
                settings = Settings(
                    allowed_hosts=["127.0.0.1"], allow_private_hosts=True
                )
                async with Browser(settings) as browser:
                    with pytest.raises(AccessRestricted, match="canonical URL"):
                        await browser.open(f"http://127.0.0.1:{server.server_port}/")
                    with pytest.raises(AccessRestricted, match="robots.txt disallows"):
                        await browser.open(
                            f"http://127.0.0.1:{server.server_port}/blocked"
                        )
                    with pytest.raises(AccessRestricted, match="HTTP 404"):
                        await browser.open(
                            f"http://127.0.0.1:{server.server_port}/missing"
                        )

            asyncio.run(visit())
        finally:
            server.shutdown()
            thread.join(timeout=3)
    assert "/" in paths
    assert "/canonical" not in paths
    assert "/blocked" not in paths
    assert "/missing" in paths
