from __future__ import annotations

import pytest

from tests.conftest import make_customer, make_session_start


@pytest.mark.asyncio
async def test_malformed_json_and_non_object(client):
    r1 = await client.post("/decide", content=b"{bad json", headers={"Content-Type": "application/json"})
    assert r1.status_code == 400
    assert r1.json() == {"error": "MALFORMED_JSON"}

    r2 = await client.post("/decide", json=[1, 2, 3])
    assert r2.status_code == 400
    assert r2.json() == {"error": "MALFORMED_JSON"}

    r3 = await client.post("/decide", json="hello")
    assert r3.status_code == 400
    assert r3.json() == {"error": "MALFORMED_JSON"}


@pytest.mark.asyncio
async def test_missing_and_null_required_fields(client):
    # Missing session_id
    r1 = await client.post("/decide", json={"seq": 1, "type": "SESSION_END", "ts": "2026-12-10T22:00:00+06:00", "received_at": "2026-12-10T22:00:00+06:00"})
    assert r1.status_code == 400
    assert r1.json() == {"error": "MISSING_FIELD"}

    # Null required field
    r2 = await client.post("/decide", json={"session_id": None, "seq": 1, "type": "SESSION_END", "ts": "2026-12-10T22:00:00+06:00", "received_at": "2026-12-10T22:00:00+06:00"})
    assert r2.status_code == 400
    assert r2.json() == {"error": "MISSING_FIELD"}


@pytest.mark.asyncio
async def test_unknown_type_and_unknown_session(client):
    r1 = await client.post(
        "/decide",
        json={
            "session_id": "S-X",
            "seq": 2,
            "type": "CRYPTO_WIRE",
            "ts": "2026-12-10T22:01:00+06:00",
            "received_at": "2026-12-10T22:01:00+06:00",
        },
    )
    assert r1.status_code == 400
    assert r1.json() == {"error": "UNKNOWN_TYPE"}

    r2 = await client.post(
        "/decide",
        json={
            "session_id": "S-NEVER-STARTED",
            "seq": 2,
            "type": "SESSION_END",
            "ts": "2026-12-10T22:01:00+06:00",
            "received_at": "2026-12-10T22:01:00+06:00",
        },
    )
    assert r2.status_code == 400
    assert r2.json() == {"error": "UNKNOWN_SESSION"}


@pytest.mark.asyncio
async def test_strict_types_booleans_not_ints_and_unknown_account(client):
    start = make_session_start("S-VAL")
    assert (await client.post("/decide", json=start)).status_code == 200

    base_transfer = {
        "session_id": "S-VAL",
        "seq": 2,
        "type": "TRANSFER",
        "ts": "2026-12-10T22:05:00+06:00",
        "received_at": "2026-12-10T22:05:01+06:00",
        "customer": make_customer(),
        "account_id": "A-1",
        "amount": 1000,
        "rail": "NPSB",
        "device_id": "D-1",
        "geo": "Dhaka",
        "counterparty": {"account_id": "X-1", "bank": "EBL", "name": "Shop", "first_seen": None},
        "extra_unknown_field": {"should": "be ignored"},
    }

    # Boolean amount rejected as INVALID_FIELD
    bad_bool = {**base_transfer, "amount": True}
    r_bool = await client.post("/decide", json=bad_bool)
    assert r_bool.status_code == 400
    assert r_bool.json() == {"error": "INVALID_FIELD"}

    # Non-positive amount rejected
    bad_zero = {**base_transfer, "amount": 0}
    r_zero = await client.post("/decide", json=bad_zero)
    assert r_zero.status_code == 400
    assert r_zero.json() == {"error": "INVALID_FIELD"}

    # Invalid rail rejected
    bad_rail = {**base_transfer, "rail": "SWIFT"}
    r_rail = await client.post("/decide", json=bad_rail)
    assert r_rail.status_code == 400
    assert r_rail.json() == {"error": "INVALID_FIELD"}

    # Invalid timestamp timezone rejected
    bad_ts = {**base_transfer, "ts": "2026-12-10T22:05:00Z"}
    r_ts = await client.post("/decide", json=bad_ts)
    assert r_ts.status_code == 400
    assert r_ts.json() == {"error": "INVALID_FIELD"}

    # Missing counterparty.first_seen key -> MISSING_FIELD
    bad_cp = {**base_transfer, "counterparty": {"account_id": "X-1", "bank": "EBL", "name": "Shop"}}
    r_cp = await client.post("/decide", json=bad_cp)
    assert r_cp.status_code == 400
    assert r_cp.json() == {"error": "MISSING_FIELD"}

    # Unknown account_id -> UNKNOWN_ACCOUNT
    bad_acc = {**base_transfer, "account_id": "A-999"}
    r_acc = await client.post("/decide", json=bad_acc)
    assert r_acc.status_code == 400
    assert r_acc.json() == {"error": "UNKNOWN_ACCOUNT"}

    # Unknown INTERNAL receiving account -> UNKNOWN_ACCOUNT
    bad_int = {
        **base_transfer,
        "rail": "INTERNAL",
        "counterparty": {"account_id": "A-999", "bank": "Byte City", "name": "Ghost", "first_seen": None},
    }
    r_int = await client.post("/decide", json=bad_int)
    assert r_int.status_code == 400
    assert r_int.json() == {"error": "UNKNOWN_ACCOUNT"}

    # Valid event with same seq=2 succeeds because none of the 400s consumed seq=2!
    r_ok = await client.post("/decide", json=base_transfer)
    assert r_ok.status_code == 200
    assert r_ok.json()["decision"] == "APPROVE"
