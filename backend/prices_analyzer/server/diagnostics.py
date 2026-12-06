import sqlite3
from pathlib import Path
from shutil import which

import cv2
import httpx
import numpy as np
from playwright.async_api import async_playwright

from .ai import ModelError, VisionClient
from .analytics import statistics
from .settings import Settings


async def diagnose(settings: Settings, probe_model=False):
    result = {
        "database": {"path": str(settings.database_path), "available": False},
        "playwright": False,
        "chromium_installed": False,
        "chromium_launchable": False,
        "model": settings.ollama_model,
        "ollama_cli": which("ollama"),
        "ollama_available": False,
        "model_installed": False,
        "model_verified": False,
        "analytics": statistics([])["observation_count"] == 0,
    }
    database = result["database"]
    try:
        connection = sqlite3.connect(
            settings.database_path.resolve().as_uri() + "?mode=ro", uri=True
        )
        try:
            database.update(
                available=True,
                schema_version=connection.execute(
                    "SELECT max(version) FROM schema_migrations"
                ).fetchone()[0],
                integrity=[
                    row[0] for row in connection.execute("PRAGMA integrity_check")
                ],
                foreign_key_violations=len(
                    connection.execute("PRAGMA foreign_key_check").fetchall()
                ),
            )
        finally:
            connection.close()
    except sqlite3.Error as error:
        database["error"] = f"{error}. Check DATABASE_PATH or run init-db."
    try:
        async with async_playwright() as playwright:
            result["playwright"] = True
            executable = Path(playwright.chromium.executable_path)
            result["chromium_path"] = str(executable)
            result["chromium_installed"] = executable.is_file()
            browser = await playwright.chromium.launch(timeout=10000)
            await browser.close()
            result["chromium_launchable"] = True
    except Exception as error:
        result["browser_error"] = f"{error}. Run python -m playwright install chromium."

    try:
        async with httpx.AsyncClient(timeout=5, trust_env=False) as client:
            tags = await client.get(settings.ollama_url + "/api/tags")
            tags.raise_for_status()
            result["ollama_available"] = True
            result["ollama_models"] = [model["name"] for model in tags.json()["models"]]
            result["model_installed"] = settings.ollama_model in result["ollama_models"]
            if result["model_installed"]:
                info = await client.post(
                    settings.ollama_url + "/api/show",
                    json={"model": settings.ollama_model},
                )
                info.raise_for_status()
                result["model_capabilities"] = info.json().get("capabilities")
            else:
                result["ollama_error"] = (
                    f"Model missing. Run ollama pull {settings.ollama_model}."
                )
        if probe_model and result["model_installed"]:
            screenshot = np.full((480, 640, 3), 255, dtype=np.uint8)
            cv2.putText(
                screenshot,
                "Probe paper A4",
                (24, 80),
                cv2.FONT_HERSHEY_SIMPLEX,
                1,
                (0, 0, 0),
                2,
            )
            cv2.putText(
                screenshot,
                "120 RUB",
                (24, 145),
                cv2.FONT_HERSHEY_SIMPLEX,
                1,
                (0, 0, 0),
                2,
            )
            _, png = cv2.imencode(".png", screenshot)
            response = await VisionClient(settings).recognize(
                png.tobytes(), detail=True
            )
            result["model_verified"] = not response.blocked and any(
                "120" in (product.price or "")
                and "a4" in (product.name or "").casefold()
                for product in response.products
            )
            if not result["model_verified"]:
                result["ollama_error"] = (
                    "Valid JSON received, but the test product and visible price were not found."
                )
    except (httpx.HTTPError, ModelError, ValueError, KeyError) as error:
        result["ollama_error"] = str(error)
    result["scheduler_enabled"] = settings.monitoring_enabled
    result["runtime_status_endpoint"] = "/api/health"
    return result
