from __future__ import annotations

import asyncio

import pytest

from tests.conftest import make_customer, make_session_start


@pytest.mark.asyncio
async def test_concurrent_burst_never_overspends_account(client):
    # Account has 10,000 Taka; 10 concurrent 3,000 Taka withdrawals arrive at once.
    # Exactly 3 must be APPROVED (total 9,000), and 7 must be DECLINED (INSUFFICIENT_FUNDS)!
    start = make_session_start(
        "S-BURST",
        accounts=[{"account_id": "A-1", "customer_id": "C-1", "balance": 10000}],
        gap_timeout_ms=500,
    )
    assert (await client.post("/decide", json=start)).status_code == 200

    events = [
        {
            "session_id": "S-BURST",
            "seq": seq,
            "type": "BILL_PAY",
            "ts": f"2026-12-10T22:0{seq - 2}:00+06:00",
            "received_at": f"2026-12-10T22:0{seq - 2}:01+06:00",
            "customer": make_customer(),
            "account_id": "A-1",
            "amount": 3000,
            "biller_category": "ELECTRICITY",
        }
        for seq in range(2, 12)
    ]

    # Fire all 10 concurrently in reverse order to stress both concurrency & out-of-order draining
    responses = await asyncio.gather(*(client.post("/decide", json=ev) for ev in reversed(events)))
    assert all(r.status_code == 200 for r in responses)

    bodies = [r.json() for r in responses]
    approved = [b for b in bodies if b["decision"] == "APPROVE"]
    declined = [b for b in bodies if b["decision"] == "DECLINE"]
    assert len(approved) == 3
    assert len(declined) == 7
    assert all(b["reason_codes"] == ["INSUFFICIENT_FUNDS"] for b in declined)
    assert min(b["balance_after"] for b in bodies) == 1000
