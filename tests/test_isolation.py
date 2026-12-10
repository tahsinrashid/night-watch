from __future__ import annotations

import asyncio

import pytest

from tests.conftest import make_customer, make_session_start


@pytest.mark.asyncio
async def test_session_isolation_across_concurrent_nights(client):
    # Session A freezes A-1; Session B also has A-1 and must remain completely unaffected!
    start_a = make_session_start(
        "S-ISO-A",
        accounts=[{"account_id": "A-1", "customer_id": "C-1", "balance": 20000}],
        rules=[
            {
                "id": "R-FRZ",
                "priority": 10,
                "enabled": True,
                "text": "If the amount is 5000 Taka or more, then decline it as an account takeover, freeze the account, and don't check any further rules.",
            }
        ],
    )
    start_b = make_session_start(
        "S-ISO-B",
        accounts=[{"account_id": "A-1", "customer_id": "C-1", "balance": 20000}],
        rules=[],
    )

    ra, rb = await asyncio.gather(
        client.post("/decide", json=start_a),
        client.post("/decide", json=start_b),
    )
    assert ra.status_code == 200 and rb.status_code == 200

    ev_a = {
        "session_id": "S-ISO-A",
        "seq": 2,
        "type": "BILL_PAY",
        "ts": "2026-12-10T22:10:00+06:00",
        "received_at": "2026-12-10T22:10:00+06:00",
        "customer": make_customer(),
        "account_id": "A-1",
        "amount": 5000,
        "biller_category": "ELECTRICITY",
    }
    ev_b = {**ev_a, "session_id": "S-ISO-B"}

    r2a, r2b = await asyncio.gather(
        client.post("/decide", json=ev_a),
        client.post("/decide", json=ev_b),
    )
    assert r2a.json()["decision"] == "DECLINE"
    assert r2a.json()["actions"] == [{"type": "FREEZE", "account_id": "A-1"}]
    assert r2a.json()["balance_after"] == 20000

    assert r2b.json()["decision"] == "APPROVE"
    assert r2b.json()["actions"] == []
    assert r2b.json()["balance_after"] == 15000
