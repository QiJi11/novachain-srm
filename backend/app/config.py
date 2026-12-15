"""Application configuration loaded from environment variables."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "quoteflow.db"


class Settings(BaseSettings):
    """Runtime settings for QuoteFlow AI."""

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "QuoteFlow AI"
    app_version: str = "1.0.0"
    api_prefix: str = "/api/v1"

    storage_backend: Literal["sqlite", "postgres"] = "sqlite"
    sqlite_path: str = str(DEFAULT_DB_PATH)
    postgres_dsn: str = "postgresql://quoteflow:quoteflow@localhost:5432/quoteflow"
    redis_url: str = ""

    llm_mode: Literal["sandbox", "openai"] = "sandbox"
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-4o-mini"
    openai_fallback_endpoints: str = ""

    rate_limit_per_min: int = Field(default=60, ge=5, le=1000)
    cache_ttl_sec: int = Field(default=300, ge=10, le=86400)
    max_agent_steps: int = Field(default=6, ge=2, le=12)
    step_timeout_sec: int = Field(default=25, ge=5, le=120)
    context_compress_max_chars: int = Field(default=2400, ge=500, le=20000)
    empty_recall_threshold: float = Field(default=0.36, ge=0.0, le=1.0)
    seed_demo_records: bool = True


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached runtime settings instance."""
    return Settings()
