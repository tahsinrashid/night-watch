from __future__ import annotations

import pytest

from tests.conftest import make_customer, make_session_start


@pytest.mark.asyncio
async def test_banking_money_in_holds_internal_freeze_and_capacity(client):
    start = make_session_start(
        session_id="S-BANK",
        accounts=[
            {"account_id": "A-1", "customer_id": "C-1", "balance": 10000},
            {"account_id": "A-2", "customer_id": "C-2", "balance": 5000},
        ],
        hold_capacity_per_hour=1,
        rules=[
            {
                "id": "R-FREEZE",
                "priority": 10,
                "enabled": True,
                "text": "If the amount is 9000 Taka or more, then decline it as an account takeover, freeze the account, and don't check any further rules.",
            },
            {
                "id": "R-HOLD",
                "priority": 20,
                "enabled": True,
                "text": "If the amount is 3000 Taka or more, then hold it for the analysts as mule activity, and keep checking the rest.",
            },
        ],
    )
    assert (await client.post("/decide", json=start)).status_code == 200

    # seq 2: INTERNAL transfer of 4000 -> HOLD (uses 1/1 capacity for hour 22)
    r2 = await client.post(
        "/decide",
        json={
            "session_id": "S-BANK",
            "seq": 2,
            "type": "TRANSFER",
            "ts": "2026-12-10T22:10:00+06:00",
            "received_at": "2026-12-10T22:10:00+06:00",
            "customer": make_customer("C-1"),
            "account_id": "A-1",
            "amount": 4000,
            "rail": "INTERNAL",
            "device_id": "D-1",
            "geo": "Dhaka",
            "counterparty": {"account_id": "A-2", "bank": "Byte City", "name": "C2", "first_seen": None},
        },
    )
    assert r2.status_code == 200
    b2 = r2.json()
    assert b2["decision"] == "HOLD"
    assert b2["reason_codes"] == ["MULE_ACTIVITY"]
    assert b2["matched_rules"] == ["R-HOLD"]
    assert b2["balance_after"] == 6000

    # seq 3: Second HOLD in same hour 22 -> HOLD_CAPACITY_EXCEEDED -> becomes APPROVE!
    r3 = await client.post(
        "/decide",
        json={
            "session_id": "S-BANK",
            "seq": 3,
            "type": "TRANSFER",
            "ts": "2026-12-10T22:20:00+06:00",
            "received_at": "2026-12-10T22:20:00+06:00",
            "customer": make_customer("C-1"),
            "account_id": "A-1",
            "amount": 3000,
            "rail": "NPSB",
            "device_id": "D-1",
            "geo": "Dhaka",
            "counterparty": {"account_id": "X-1", "bank": "EBL", "name": "Ext", "first_seen": None},
        },
    )
    assert r3.status_code == 200
    b3 = r3.json()
    assert b3["decision"] == "APPROVE"
    assert b3["reason_codes"] == ["HOLD_CAPACITY_EXCEEDED"]
    assert b3["matched_rules"] == ["R-HOLD"]
    assert b3["balance_after"] == 3000

    # seq 4: ANALYST_VERDICT LEGIT on seq 2 -> captures hold & credits A-2 (5000 + 4000 = 9000)
    r4 = await client.post(
        "/decide",
        json={
            "session_id": "S-BANK",
            "seq": 4,
            "type": "ANALYST_VERDICT",
            "ts": "2026-12-10T22:25:00+06:00",
            "received_at": "2026-12-10T22:25:00+06:00",
            "ref_seq": 2,
            "verdict": "LEGIT",
        },
    )
    assert r4.status_code == 200
    assert r4.json() == {"decision": "ACK", "reason_codes": ["NONE"], "matched_rules": [], "actions": []}

    # seq 5: Repeated ANALYST_VERDICT on seq 2 -> no double credit!
    r5 = await client.post(
        "/decide",
        json={
            "session_id": "S-BANK",
            "seq": 5,
            "type": "ANALYST_VERDICT",
            "ts": "2026-12-10T22:26:00+06:00",
            "received_at": "2026-12-10T22:26:00+06:00",
            "ref_seq": 2,
            "verdict": "LEGIT",
        },
    )
    assert r5.status_code == 200

    # seq 6: Check A-2 balance via small BILL_PAY of 1000 (9000 - 1000 = 8000)
    r6 = await client.post(
        "/decide",
        json={
            "session_id": "S-BANK",
            "seq": 6,
            "type": "BILL_PAY",
            "ts": "2026-12-10T22:30:00+06:00",
            "received_at": "2026-12-10T22:30:00+06:00",
            "customer": make_customer("C-2"),
            "account_id": "A-2",
            "amount": 1000,
            "biller_category": "ELECTRICITY",
        },
    )
    assert r6.json()["decision"] == "APPROVE"
    assert r6.json()["balance_after"] == 8000

    # seq 7: Insufficient funds on A-1 (has 3000, tries 5000) -> DECLINE INSUFFICIENT_FUNDS
    r7 = await client.post(
        "/decide",
        json={
            "session_id": "S-BANK",
            "seq": 7,
            "type": "BILL_PAY",
            "ts": "2026-12-10T22:35:00+06:00",
            "received_at": "2026-12-10T22:35:00+06:00",
            "customer": make_customer("C-1"),
            "account_id": "A-1",
            "amount": 5000,
            "biller_category": "GAS",
        },
    )
    assert r7.json()["decision"] == "DECLINE"
    assert r7.json()["reason_codes"] == ["INSUFFICIENT_FUNDS"]
    assert r7.json()["balance_after"] == 3000

    # seq 8: SALARY_CREDIT of 10000 to A-1 -> balance becomes 13000
    r8 = await client.post(
        "/decide",
        json={
            "session_id": "S-BANK",
            "seq": 8,
            "type": "SALARY_CREDIT",
            "ts": "2026-12-10T22:40:00+06:00",
            "received_at": "2026-12-10T22:40:00+06:00",
            "customer": make_customer("C-1"),
            "account_id": "A-1",
            "amount": 10000,
            "source": "ACME Corp",
        },
    )
    assert r8.json()["decision"] == "APPROVE"
    assert r8.json()["balance_after"] == 13000

    # seq 9: Trigger R-FREEZE (amount 9000) -> DECLINE + FREEZE action, balance stays 13000
    r9 = await client.post(
        "/decide",
        json={
            "session_id": "S-BANK",
            "seq": 9,
            "type": "BILL_PAY",
            "ts": "2026-12-10T22:45:00+06:00",
            "received_at": "2026-12-10T22:45:00+06:00",
            "customer": make_customer("C-1"),
            "account_id": "A-1",
            "amount": 9000,
            "biller_category": "INTERNET",
        },
    )
    assert r9.json()["decision"] == "DECLINE"
    assert r9.json()["actions"] == [{"type": "FREEZE", "account_id": "A-1"}]
    assert r9.json()["balance_after"] == 13000

    # seq 10: Subsequent money-out on frozen A-1 -> DECLINE ACCOUNT_FROZEN
    r10 = await client.post(
        "/decide",
        json={
            "session_id": "S-BANK",
            "seq": 10,
            "type": "BILL_PAY",
            "ts": "2026-12-10T22:50:00+06:00",
            "received_at": "2026-12-10T22:50:00+06:00",
            "customer": make_customer("C-1"),
            "account_id": "A-1",
            "amount": 100,
            "biller_category": "WATER",
        },
    )
    assert r10.json()["decision"] == "DECLINE"
    assert r10.json()["reason_codes"] == ["ACCOUNT_FROZEN"]

    # seq 11: Money-in REMITTANCE_IN to frozen A-1 STILL CREDITS!
    r11 = await client.post(
        "/decide",
        json={
            "session_id": "S-BANK",
            "seq": 11,
            "type": "REMITTANCE_IN",
            "ts": "2026-12-10T23:05:00+06:00",
            "received_at": "2026-12-10T23:05:00+06:00",
            "customer": make_customer("C-1"),
            "account_id": "A-1",
            "amount": 2000,
            "source_country": "AE",
        },
    )
    assert r11.json()["decision"] == "APPROVE"
    assert r11.json()["balance_after"] == 15000

    # seq 12: Next Dhaka hour (23:00) resets hold capacity -> A-2 gets HOLD!
    r12 = await client.post(
        "/decide",
        json={
            "session_id": "S-BANK",
            "seq": 12,
            "type": "BILL_PAY",
            "ts": "2026-12-10T23:10:00+06:00",
            "received_at": "2026-12-10T23:10:00+06:00",
            "customer": make_customer("C-2"),
            "account_id": "A-2",
            "amount": 3500,
            "biller_category": "ELECTRICITY",
        },
    )
    assert r12.json()["decision"] == "HOLD"
    assert r12.json()["balance_after"] == 4500

    # seq 13: ANALYST_VERDICT FRAUD on seq 12 -> releases 3500 back to A-2 (4500 + 3500 = 8000)
    r13 = await client.post(
        "/decide",
        json={
            "session_id": "S-BANK",
            "seq": 13,
            "type": "ANALYST_VERDICT",
            "ts": "2026-12-10T23:15:00+06:00",
            "received_at": "2026-12-10T23:15:00+06:00",
            "ref_seq": 12,
            "verdict": "FRAUD",
        },
    )
    assert r13.status_code == 200

    # Verify A-2 has 8000 again
    r14 = await client.post(
        "/decide",
        json={
            "session_id": "S-BANK",
            "seq": 14,
            "type": "BILL_PAY",
            "ts": "2026-12-10T23:20:00+06:00",
            "received_at": "2026-12-10T23:20:00+06:00",
            "customer": make_customer("C-2"),
            "account_id": "A-2",
            "amount": 1000,
            "biller_category": "GAS",
        },
    )
    assert r14.json()["balance_after"] == 7000
