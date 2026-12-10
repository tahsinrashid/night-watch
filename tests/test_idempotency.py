from __future__ import annotations

import pytest

from tests.conftest import make_customer, make_session_start


@pytest.mark.asyncio
async def test_duplicate_returns_exact_first_response_and_detects_payload_mismatch(client):
    start = make_session_start("S-IDEM")
    assert (await client.post("/decide", json=start)).status_code == 200

    ev2 = {
        "session_id": "S-IDEM",
        "seq": 2,
        "type": "BILL_PAY",
        "ts": "2026-12-10T22:05:00+06:00",
        "received_at": "2026-12-10T22:05:00+06:00",
        "customer": make_customer(),
        "account_id": "A-1",
        "amount": 10000,
        "biller_category": "ELECTRICITY",
    }
    r_first = await client.post("/decide", json=ev2)
    assert r_first.status_code == 200
    assert r_first.json()["balance_after"] == 40000

    # Replace ruleset so future bills would be declined
    r_upd = await client.post(
        "/decide",
        json={
            "session_id": "S-IDEM",
            "seq": 3,
            "type": "RULES_UPDATE",
            "ts": "2026-12-10T22:06:00+06:00",
            "received_at": "2026-12-10T22:06:00+06:00",
            "rules": {
                "version": "R-2",
                "default": {"decision": "DECLINE", "reason": "ACCOUNT_TAKEOVER"},
                "rules": [],
            },
        },
    )
    assert r_upd.status_code == 200

    # Duplicate of seq 2 must return exact first APPROVE response with balance_after=40000 (not debited again!)
    r_dup = await client.post("/decide", json=ev2)
    assert r_dup.status_code == 200
    assert r_dup.json() == r_first.json()

    # Different payload with seq 2 -> 409 PAYLOAD_MISMATCH
    ev2_diff = {**ev2, "amount": 9999}
    r_mis = await client.post("/decide", json=ev2_diff)
    assert r_mis.status_code == 409
    assert r_mis.json() == {"error": "PAYLOAD_MISMATCH"}
