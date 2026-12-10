from __future__ import annotations

import asyncio

import pytest

from tests.conftest import make_customer, make_session_start


@pytest.mark.asyncio
async def test_out_of_order_resolution_within_gap_timeout(client):
    start = make_session_start("S-OOO", gap_timeout_ms=500)
    assert (await client.post("/decide", json=start)).status_code == 200

    ev2 = {
        "session_id": "S-OOO",
        "seq": 2,
        "type": "BILL_PAY",
        "ts": "2026-12-10T22:05:00+06:00",
        "received_at": "2026-12-10T22:05:05+06:00",
        "customer": make_customer(),
        "account_id": "A-1",
        "amount": 10000,
        "biller_category": "ELECTRICITY",
    }
    ev3 = {
        "session_id": "S-OOO",
        "seq": 3,
        "type": "BILL_PAY",
        "ts": "2026-12-10T22:06:00+06:00",
        "received_at": "2026-12-10T22:06:01+06:00",
        "customer": make_customer(),
        "account_id": "A-1",
        "amount": 5000,
        "biller_category": "GAS",
    }

    # Send seq 3 first, then seq 2 after 50ms
    task3 = asyncio.create_task(client.post("/decide", json=ev3))
    await asyncio.sleep(0.05)
    r2 = await client.post("/decide", json=ev2)
    r3 = await task3

    assert r2.status_code == 200
    assert r2.json()["balance_after"] == 40000
    assert r3.status_code == 200
    assert r3.json()["balance_after"] == 35000


@pytest.mark.asyncio
async def test_gap_timeout_skips_dropped_event_and_rejects_late_stale_seq(client):
    start = make_session_start("S-GAP", gap_timeout_ms=150)
    assert (await client.post("/decide", json=start)).status_code == 200

    # seq 2 is dropped; send seq 3
    ev3 = {
        "session_id": "S-GAP",
        "seq": 3,
        "type": "BILL_PAY",
        "ts": "2026-12-10T22:06:00+06:00",
        "received_at": "2026-12-10T22:06:01+06:00",
        "customer": make_customer(),
        "account_id": "A-1",
        "amount": 5000,
        "biller_category": "GAS",
    }
    r3 = await client.post("/decide", json=ev3)
    assert r3.status_code == 200
    assert r3.json()["balance_after"] == 45000

    # Late copy of seq 2 arrives -> 409 STALE_SEQ
    ev2_late = {
        "session_id": "S-GAP",
        "seq": 2,
        "type": "BILL_PAY",
        "ts": "2026-12-10T22:05:00+06:00",
        "received_at": "2026-12-10T22:10:00+06:00",
        "customer": make_customer(),
        "account_id": "A-1",
        "amount": 1000,
        "biller_category": "WATER",
    }
    r2 = await client.post("/decide", json=ev2_late)
    assert r2.status_code == 409
    assert r2.json() == {"error": "STALE_SEQ"}


@pytest.mark.asyncio
async def test_422_compilation_failure_consumes_seq_and_keeps_previous_ruleset(client):
    start = make_session_start(
        "S-422",
        rules=[
            {
                "id": "R-ORIG",
                "priority": 10,
                "enabled": True,
                "text": "If the amount is 1000 Taka or more, then hold it for the analysts as mule activity, and don't check any further rules.",
            }
        ],
    )
    assert (await client.post("/decide", json=start)).status_code == 200

    # seq 2: RULES_UPDATE with bad English -> 422 COMPILATION_FAILED
    bad_update = {
        "session_id": "S-422",
        "seq": 2,
        "type": "RULES_UPDATE",
        "ts": "2026-12-10T22:05:00+06:00",
        "received_at": "2026-12-10T22:05:00+06:00",
        "rules": {
            "version": "R-BAD",
            "default": {"decision": "APPROVE", "reason": "NONE"},
            "rules": [{"id": "R-X", "priority": 10, "enabled": True, "text": "Unparseable gibberish"}],
        },
    }
    r2 = await client.post("/decide", json=bad_update)
    assert r2.status_code == 422
    assert r2.json() == {"error": "COMPILATION_FAILED"}

    # Duplicate of 422 returns same 422!
    r2_dup = await client.post("/decide", json=bad_update)
    assert r2_dup.status_code == 422
    assert r2_dup.json() == {"error": "COMPILATION_FAILED"}

    # seq 3 uses the previous ruleset (R-ORIG -> HOLD) because seq 2 was consumed and R-ORIG stayed active!
    r3 = await client.post(
        "/decide",
        json={
            "session_id": "S-422",
            "seq": 3,
            "type": "BILL_PAY",
            "ts": "2026-12-10T22:06:00+06:00",
            "received_at": "2026-12-10T22:06:00+06:00",
            "customer": make_customer(),
            "account_id": "A-1",
            "amount": 2000,
            "biller_category": "ELECTRICITY",
        },
    )
    assert r3.status_code == 200
    assert r3.json()["decision"] == "HOLD"
    assert r3.json()["matched_rules"] == ["R-ORIG"]
