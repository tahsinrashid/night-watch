from __future__ import annotations

import os
from collections.abc import AsyncGenerator
from pathlib import Path

import httpx
import pytest
import pytest_asyncio

from app.config import clear_settings_cache
from app.db.database import create_all_tables, init_db_engine, reset_db_engine
from app.main import create_app
from app.services.sequencing_service import coordinator


@pytest.fixture(autouse=True)
def isolated_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Give every test an isolated database and fresh sequencing coordinator."""
    db_path = tmp_path / "test_night_watch.db"
    db_url = f"sqlite:///{db_path}"
    monkeypatch.setenv("DATABASE_URL", db_url)
    clear_settings_cache()
    reset_db_engine()
    coordinator.reset()
    engine = init_db_engine(db_url)
    create_all_tables(engine)
    yield engine
    coordinator.reset()
    reset_db_engine()
    clear_settings_cache()


@pytest_asyncio.fixture
async def client(isolated_db) -> AsyncGenerator[httpx.AsyncClient, None]:
    app = create_app()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac


def make_customer(cid: str = "C-1", home_geo: str = "Dhaka", avg_monthly_out: int = 30000) -> dict:
    return {
        "id": cid,
        "segment": "SALARIED",
        "age_band": "26-35",
        "account_age_days": 365,
        "last_active_days": 2,
        "avg_monthly_out": avg_monthly_out,
        "home_geo": home_geo,
    }


def make_session_start(
    session_id: str = "S-TEST",
    accounts: list[dict] | None = None,
    rules: list[dict] | None = None,
    default_decision: str = "APPROVE",
    default_reason: str = "NONE",
    hold_capacity_per_hour: int = 5,
    gap_timeout_ms: int = 300,
    ts: str = "2026-12-10T22:00:00+06:00",
) -> dict:
    return {
        "session_id": session_id,
        "seq": 1,
        "type": "SESSION_START",
        "ts": ts,
        "received_at": ts,
        "config": {
            "night_start": ts,
            "night_end": "2026-12-11T04:00:00+06:00",
            "hold_capacity_per_hour": hold_capacity_per_hour,
            "gap_timeout_ms": gap_timeout_ms,
            "accounts": accounts or [{"account_id": "A-1", "customer_id": "C-1", "balance": 50000}],
            "rules": {
                "version": "R-1",
                "default": {"decision": default_decision, "reason": default_reason},
                "rules": rules or [],
            },
        },
    }
