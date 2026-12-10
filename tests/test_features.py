from __future__ import annotations

from app.core.timestamps import parse_dhaka_timestamp
from app.features.calculator import FactCalculator
from app.features.history import HistoricalEvent
from app.features.registry import FEATURE_REGISTRY


def _hist(seq: int, etype: str, ts_str: str, **fields) -> HistoricalEvent:
    payload = {
        "session_id": "S-F",
        "seq": seq,
        "type": etype,
        "ts": ts_str,
        "received_at": ts_str,
        **fields,
    }
    return HistoricalEvent(seq=seq, event_type=etype, ts=parse_dhaka_timestamp(ts_str), payload=payload)


def test_registry_has_all_49_official_features():
    assert len(FEATURE_REGISTRY) == 49
    for n in (20, 30, 45, 60):
        assert f"f.failed_logins_{n}m" in FEATURE_REGISTRY
    for n in (10, 15, 20, 25, 30):
        assert f"f.out_count_{n}m" in FEATURE_REGISTRY
    for n in (15, 30, 60, 90):
        assert f"f.out_sum_{n}m" in FEATURE_REGISTRY


def test_builtin_facts_and_historical_features():
    cust = {
        "id": "C-1",
        "segment": "SALARIED",
        "age_band": "26-35",
        "account_age_days": 500,
        "last_active_days": 3,
        "avg_monthly_out": 0,  # tests max(1, avg_monthly_out)
        "home_geo": "Dhaka",
    }
    history = [
        _hist(2, "LOGIN", "2026-12-10T22:00:00+06:00", customer=cust, device_id="D-1", geo="Dhaka", success=False),
        _hist(3, "LOGIN", "2026-12-10T22:10:00+06:00", customer=cust, device_id="D-2", geo="Dhaka", success=True),
        _hist(4, "SIM_SWAP", "2026-12-10T22:15:30+06:00", customer=cust),
        _hist(5, "DEVICE_CHANGE", "2026-12-10T22:20:00+06:00", customer=cust, old_device_id="D-1", new_device_id="D-9"),
        _hist(6, "PASSWORD_RESET", "2026-12-10T22:25:00+06:00", customer=cust, device_id="D-9", method="CALL_CENTER"),
        _hist(
            7,
            "BENEFICIARY_ADD",
            "2026-12-10T22:30:00+06:00",
            customer=cust,
            beneficiary={"account_id": "X-99", "bank": "EBL", "name": "Receiver"},
        ),
        _hist(
            8,
            "TRANSFER",
            "2026-12-10T22:35:00+06:00",
            customer=cust,
            account_id="A-1",
            amount=12000,
            rail="NPSB",
            device_id="D-9",
            geo="Chattogram",
            counterparty={"account_id": "X-99", "bank": "EBL", "name": "Receiver", "first_seen": None},
            memo="first memo",
        ),
        _hist(
            9,
            "MFS_CASHOUT",
            "2026-12-10T22:40:00+06:00",
            customer=cust,
            account_id="A-1",
            amount=3000,
            agent_id="AG-1",
            geo="Dhaka",
            memo=None,
        ),
        _hist(
            10,
            "CARD_TXN",
            "2026-12-10T22:45:00+06:00",
            customer=cust,
            account_id="A-1",
            amount=50,
            card_id="CARD-1",
            merchant={"id": "M-1", "category": "GROCERY", "country": "BD"},
            entry_mode="ONLINE",
        ),
        _hist(
            11,
            "BILL_PAY",
            "2026-12-10T22:50:00+06:00",
            customer=cust,
            account_id="A-1",
            amount=500,
            biller_category="ELECTRICITY",
        ),
    ]

    current_transfer = {
        "session_id": "S-F",
        "seq": 12,
        "type": "TRANSFER",
        "ts": "2026-12-10T23:00:00+06:00",
        "received_at": "2026-12-10T23:00:05+06:00",
        "customer": cust,
        "account_id": "A-1",
        "amount": 5000,
        "rail": "NPSB",
        "device_id": "D-9",
        "geo": "Chattogram",
        "counterparty": {"account_id": "X-99", "bank": "EBL", "name": "Receiver", "first_seen": "2026-12-01"},
        "memo": "now",
    }

    calc = FactCalculator(
        current_payload=current_transfer,
        current_ts=parse_dhaka_timestamp(current_transfer["ts"]),
        available_balance=40000,
        confirmed_fraud_payees={"X-99"},
        history=history,
    )

    # Built-ins
    assert calc.get_fact("account.balance") == 40000
    assert calc.get_fact("txn.hour") == 23
    assert calc.get_fact("txn.geo_is_home") is False
    assert calc.get_fact("txn.amount_pct_of_monthly_avg") == 500000  # 5000*100 // max(1, 0)
    assert calc.get_fact("counterparty.is_new") is False
    assert calc.get_fact("counterparty.first_seen_days") == 9
    assert calc.get_fact("counterparty.confirmed_fraud") is True
    assert calc.get_fact("counterparty.mins_since_beneficiary_add") == 30

    # Historical features
    assert calc.get_fact("f.failed_logins_60m") == 1  # exact 60m boundary included!
    assert calc.get_fact("f.failed_logins_45m") == 0
    assert calc.get_fact("f.devices_60m") == 2  # D-1 and D-2
    assert calc.get_fact("f.mins_since_sim_swap") == 44  # 44m 30s -> rounded down to 44
    assert calc.get_fact("f.mins_since_device_change") == 40
    assert calc.get_fact("f.new_device") == "D-9"
    assert calc.get_fact("f.mins_since_reset") == 35
    assert calc.get_fact("f.last_reset_method") == "CALL_CENTER"
    assert calc.get_fact("f.mins_since_login") == 50
    assert calc.get_fact("f.mins_since_fail") == 60
    assert calc.get_fact("f.mins_since_out") == 10
    assert calc.get_fact("f.last_memo") == "first memo"
    assert calc.get_fact("f.last_out_memo") is None  # latest out (MFS_CASHOUT seq 9) had memo=None!
    assert calc.get_fact("f.out_count_30m") == 4
    assert calc.get_fact("f.out_sum_30m") == 15550
    assert calc.get_fact("f.out_sum_30m_inc") == 20550  # includes current 5000!
    assert calc.get_fact("f.out_new_sum_90m") == 12000
    assert calc.get_fact("f.tr_max_60m") == 12000
    assert calc.get_fact("f.bills_20m") == 1
    assert calc.get_fact("f.cash_count_60m") == 1
    assert calc.get_fact("f.cash_max_45m") == 3000
    assert calc.get_fact("f.dev_big_60m") == 1
    assert calc.get_fact("f.payers_60m") == 1
    assert calc.get_fact("f.senders_to_cp_60m") == 1
    assert calc.get_fact("f.cp_senders_30m") == 1
    assert calc.get_fact("f.senders_15m") == 1  # current event qualifies!
    # Missing key (card_id is absent on TRANSFER) -> None (missing), NOT 0!
    assert calc.get_fact("f.card_30m") is None
    assert calc.get_fact("f.small_card_10m") is None
