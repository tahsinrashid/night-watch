from __future__ import annotations

import pytest

from app.core.timestamps import parse_dhaka_timestamp
from app.features.calculator import FactCalculator
from app.features.history import HistoricalEvent
from app.rule_engine.compiler import compile_rule
from app.schemas.rules import RuleInputSchema
from tests.conftest import make_customer, make_session_start


@pytest.mark.asyncio
async def test_session_start_422_still_creates_session_and_uses_default(client):
    start_bad = make_session_start(
        "S-START422",
        default_decision="HOLD",
        default_reason="ACCOUNT_TAKEOVER",
        rules=[{"id": "R-BAD", "priority": 10, "enabled": True, "text": "nonsense text"}],
    )
    r1 = await client.post("/decide", json=start_bad)
    assert r1.status_code == 422
    assert r1.json() == {"error": "COMPILATION_FAILED"}

    # Duplicate of failed SESSION_START returns same 422
    r1_dup = await client.post("/decide", json=start_bad)
    assert r1_dup.status_code == 422
    assert r1_dup.json() == {"error": "COMPILATION_FAILED"}

    # Session still exists with accounts and uses default decision/reason with empty facts
    r2 = await client.post(
        "/decide",
        json={
            "session_id": "S-START422",
            "seq": 2,
            "type": "BILL_PAY",
            "ts": "2026-12-10T22:10:00+06:00",
            "received_at": "2026-12-10T22:10:00+06:00",
            "customer": make_customer(),
            "account_id": "A-1",
            "amount": 1000,
            "biller_category": "ELECTRICITY",
        },
    )
    assert r2.status_code == 200
    body = r2.json()
    assert body["decision"] == "HOLD"
    assert body["reason_codes"] == ["ACCOUNT_TAKEOVER"]
    assert body["matched_rules"] == []
    assert body["balance_after"] == 49000
    assert body["facts"] == {}


@pytest.mark.asyncio
async def test_fraud_verdict_on_approved_transfer_confirms_fraud_counterparty(client):
    start = make_session_start(
        "S-CFRAUD",
        rules=[
            {
                "id": "R-CF",
                "priority": 10,
                "enabled": True,
                "text": "If the payee is confirmed fraud, then decline it as mule activity, and don't check any further rules.",
            }
        ],
    )
    assert (await client.post("/decide", json=start)).status_code == 200

    # seq 2: Transfer to X-BAD is initially APPROVED
    t1 = {
        "session_id": "S-CFRAUD",
        "seq": 2,
        "type": "TRANSFER",
        "ts": "2026-12-10T22:10:00+06:00",
        "received_at": "2026-12-10T22:10:00+06:00",
        "customer": make_customer(),
        "account_id": "A-1",
        "amount": 5000,
        "rail": "NPSB",
        "device_id": "D-1",
        "geo": "Dhaka",
        "counterparty": {"account_id": "X-BAD", "bank": "EBL", "name": "Bad", "first_seen": None},
    }
    r2 = await client.post("/decide", json=t1)
    assert r2.json()["decision"] == "APPROVE"
    assert r2.json()["facts"] == {"counterparty.confirmed_fraud": False}
    assert r2.json()["balance_after"] == 45000

    # seq 3: Analyst marks seq 2 as FRAUD (no money refund since it was APPROVE, but confirms X-BAD!)
    r3 = await client.post(
        "/decide",
        json={
            "session_id": "S-CFRAUD",
            "seq": 3,
            "type": "ANALYST_VERDICT",
            "ts": "2026-12-10T22:15:00+06:00",
            "received_at": "2026-12-10T22:15:00+06:00",
            "ref_seq": 2,
            "verdict": "FRAUD",
        },
    )
    assert r3.status_code == 200

    # seq 4: Next transfer to X-BAD sees counterparty.confirmed_fraud == True -> DECLINE!
    t2 = {**t1, "seq": 4, "ts": "2026-12-10T22:20:00+06:00", "received_at": "2026-12-10T22:20:00+06:00"}
    r4 = await client.post("/decide", json=t2)
    assert r4.json()["decision"] == "DECLINE"
    assert r4.json()["matched_rules"] == ["R-CF"]
    assert r4.json()["facts"] == {"counterparty.confirmed_fraud": True}
    assert r4.json()["balance_after"] == 45000


def test_remaining_features_card_agent_device_and_enums():
    cust = make_customer("C-1")
    history = [
        HistoricalEvent(
            seq=2,
            event_type="CARD_TXN",
            ts=parse_dhaka_timestamp("2026-12-10T22:56:00+06:00"),
            payload={
                "type": "CARD_TXN",
                "ts": "2026-12-10T22:56:00+06:00",
                "customer": cust,
                "account_id": "A-1",
                "amount": 100,
                "card_id": "CARD-7",
                "merchant": {"id": "M-1", "category": "GROCERY", "country": "BD"},
                "entry_mode": "ONLINE",
            },
        ),
        HistoricalEvent(
            seq=3,
            event_type="MFS_CASHOUT",
            ts=parse_dhaka_timestamp("2026-12-10T22:55:00+06:00"),
            payload={
                "type": "MFS_CASHOUT",
                "ts": "2026-12-10T22:55:00+06:00",
                "customer": cust,
                "account_id": "A-1",
                "amount": 2000,
                "agent_id": "AG-1",
                "geo": "Dhaka",
            },
        ),
    ]

    curr_card = {
        "type": "CARD_TXN",
        "ts": "2026-12-10T23:00:00+06:00",
        "customer": cust,
        "account_id": "A-1",
        "amount": 5000,
        "card_id": "CARD-7",
        "merchant": {"id": "M-2", "category": "ELECTRONICS", "country": "US"},
        "entry_mode": "ONLINE",
    }
    calc_card = FactCalculator(curr_card, parse_dhaka_timestamp(curr_card["ts"]), 20000, set(), history)
    assert calc_card.get_fact("f.card_cnt_5m") == 1
    assert calc_card.get_fact("f.card_count_10m") == 1
    assert calc_card.get_fact("f.card_txn_15m") == 1
    assert calc_card.get_fact("f.card_30m") == 1
    assert calc_card.get_fact("f.small_card_10m") == 1
    assert calc_card.get_fact("f.card_max_30m") == 100
    assert calc_card.get_fact("f.card_max_120m") == 5000  # includes current!

    curr_mfs = {
        "type": "MFS_CASHOUT",
        "ts": "2026-12-10T23:00:00+06:00",
        "customer": cust,
        "account_id": "A-1",
        "amount": 1000,
        "agent_id": "AG-2",
        "geo": "Dhaka",
    }
    calc_mfs = FactCalculator(curr_mfs, parse_dhaka_timestamp(curr_mfs["ts"]), 20000, set(), history)
    assert calc_mfs.get_fact("f.agents_90m") == 2  # AG-1 + current AG-2!
    assert calc_mfs.get_fact("f.cashouts_10m") == 1

    # Enum & typed literal compilation
    r = compile_rule(
        RuleInputSchema(
            id="R-ENUM",
            priority=10,
            enabled=True,
            text='If the customer is aged 60 or more, and the transfer was sent by RTGS, and the amount is not equal to the string "7000", then hold it for the analysts as a social engineering scam, and keep checking the rest.',
        )
    )
    assert r.when.to_dict() == {
        "all": [
            {"fact": "event.customer.age_band", "op": "eq", "value": "60+"},
            {"fact": "event.rail", "op": "eq", "value": "RTGS"},
            {"fact": "event.amount", "op": "neq", "value": "7000"},
        ]
    }
