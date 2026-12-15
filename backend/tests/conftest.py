"""Shared Pytest fixtures using isolated temporary SQLite databases."""

from __future__ import annotations

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


@pytest.fixture()
def temp_settings(tmp_path: Path) -> Settings:
    db_file = tmp_path / "test_quoteflow.db"
    return Settings(
        storage_backend="sqlite",
        sqlite_path=str(db_file),
        redis_url="",
        llm_mode="sandbox",
        rate_limit_per_min=100,
        seed_demo_records=False,
    )


@pytest.fixture()
def client(temp_settings: Settings) -> TestClient:
    app = create_app(temp_settings)
    with TestClient(app) as tc:
        yield tc
