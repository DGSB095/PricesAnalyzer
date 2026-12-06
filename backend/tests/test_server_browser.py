import asyncio
import os

import pytest

from prices_analyzer.server.demo import demo
from prices_analyzer.server.settings import Settings


@pytest.mark.skipif(
    os.environ.get("RUN_BROWSER_TESTS") != "1", reason="Opt-in real Chromium/local HTTP integration"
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
