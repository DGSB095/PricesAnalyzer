from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_path: Path = (
        Path(__file__).resolve().parents[2] / "db" / "analyzer.sqlite3"
    )
    ollama_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen3-vl:2b"
    model_timeout: float = Field(120, gt=0, le=600)
    model_temperature: float = Field(0, ge=0, le=1)
    model_retries: int = Field(1, ge=0, le=2)
    browser_headless: bool = True
    viewport_width: int = Field(1440, ge=640, le=2560)
    viewport_height: int = Field(900, ge=480, le=1440)
    page_timeout: float = Field(30, gt=0, le=120)
    max_pages: int = Field(3, ge=1, le=100)
    max_screenshots: int = Field(12, ge=1, le=200)
    max_products: int = Field(100, ge=1, le=2000)
    max_detail_screenshots: int = Field(3, ge=1, le=10)
    max_detail_pages: int = Field(10, ge=0, le=100)
    source_timeout: float = Field(600, gt=0, le=7200)
    monitoring_enabled: bool = False
    demo_mode: bool = False
    scheduler_interval: float = Field(30, ge=1)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    allowed_hosts: list[str] = ["books.toscrape.com"]
    allow_private_hosts: bool = False
    stale_days: int = Field(7, ge=1)

    @field_validator("ollama_url")
    @classmethod
    def validate_ollama_url(cls, value: str) -> str:
        from urllib.parse import urlsplit

        parts = urlsplit(value)
        if (
            parts.scheme not in {"http", "https"}
            or not parts.hostname
            or parts.username
        ):
            raise ValueError("OLLAMA_URL must be an HTTP(S) URL without credentials")
        return value.rstrip("/")
