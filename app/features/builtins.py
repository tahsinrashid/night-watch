from __future__ import annotations

from datetime import datetime
from typing import Any

from app.core.constants import MONEY_OUT_TYPES
from app.core.timestamps import dhaka_date, dhaka_hour, parse_iso_date, whole_minutes_between
from app.features.event_fields import extract_path
from app.features.history import HistoricalEvent


def compute_builtin_fact(
    keyword: str,
    current_payload: dict[str, Any],
    current_ts: datetime,
    available_balance: int | None,
    confirmed_fraud_payees: set[str],
    history: list[HistoricalEvent],
) -> Any:
    """Compute one official built-in fact from Rule Language Section 1.5 & Section 2."""
    event_type = current_payload.get("type")
    is_money_out = event_type in MONEY_OUT_TYPES
    is_transfer = event_type == "TRANSFER"

    if keyword == "account.balance":
        if not is_money_out:
            return None
        return available_balance

    if keyword == "txn.hour":
        if not is_money_out:
            return None
        return dhaka_hour(current_ts)

    if keyword == "txn.geo_is_home":
        if not is_money_out:
            return None
        geo = extract_path(current_payload, "geo")
        home_geo = extract_path(current_payload, "customer.home_geo")
        if not isinstance(geo, str) or not isinstance(home_geo, str):
            return None
        return geo == home_geo

    if keyword == "txn.amount_pct_of_monthly_avg":
        if not is_money_out:
            return None
        amount = extract_path(current_payload, "amount")
        avg_monthly_out = extract_path(current_payload, "customer.avg_monthly_out")
        if (
            not isinstance(amount, int)
            or isinstance(amount, bool)
            or not isinstance(avg_monthly_out, int)
            or isinstance(avg_monthly_out, bool)
        ):
            return None
        return (amount * 100) // max(1, avg_monthly_out)

    if keyword == "counterparty.is_new":
        if not is_transfer:
            return None
        cp = current_payload.get("counterparty")
        if not isinstance(cp, dict) or "first_seen" not in cp:
            return None
        return cp["first_seen"] is None

    if keyword == "counterparty.first_seen_days":
        if not is_transfer:
            return None
        first_seen_raw = extract_path(current_payload, "counterparty.first_seen")
        if not isinstance(first_seen_raw, str):
            return None
        first_seen_date = parse_iso_date(first_seen_raw)
        return (dhaka_date(current_ts) - first_seen_date).days

    if keyword == "counterparty.confirmed_fraud":
        if not is_transfer:
            return None
        payee_id = extract_path(current_payload, "counterparty.account_id")
        if not isinstance(payee_id, str):
            return None
        return payee_id in confirmed_fraud_payees

    if keyword == "counterparty.mins_since_beneficiary_add":
        if not is_transfer:
            return None
        cust_id = extract_path(current_payload, "customer.id")
        payee_id = extract_path(current_payload, "counterparty.account_id")
        if cust_id is None or payee_id is None:
            return None
        latest_ts: datetime | None = None
        for past in history:
            if past.event_type != "BENEFICIARY_ADD":
                continue
            if extract_path(past.payload, "customer.id") != cust_id:
                continue
            if extract_path(past.payload, "beneficiary.account_id") != payee_id:
                continue
            latest_ts = past.ts
        if latest_ts is None:
            return None
        return whole_minutes_between(latest_ts, current_ts)

    return None
