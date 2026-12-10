from __future__ import annotations

import re
from typing import Any

# Published enum phrase mappings (Rule Language Section 1.7)
RAIL_ALIASES: dict[str, str] = {
    "npsb": "NPSB",
    "beftn": "BEFTN",
    "rtgs": "RTGS",
    "internal": "INTERNAL",
    "internal transfer": "INTERNAL",
}

SEGMENT_ALIASES: dict[str, str] = {
    "student": "STUDENT",
    "students": "STUDENT",
    "salaried": "SALARIED",
    "business": "BUSINESS",
    "elderly": "ELDERLY",
    "expat family": "EXPAT_FAMILY",
    "expat_family": "EXPAT_FAMILY",
    "general": "GENERAL",
}

AGE_BAND_ALIASES: dict[str, str] = {
    "18-25": "18-25",
    "18 to 25": "18-25",
    "26-35": "26-35",
    "26 to 35": "26-35",
    "36-45": "36-45",
    "36 to 45": "36-45",
    "46-59": "46-59",
    "46 to 59": "46-59",
    "60+": "60+",
    "60 or more": "60+",
    "60 or older": "60+",
    "aged 60 or more": "60+",
    "aged 60 or older": "60+",
}

ENTRY_MODE_ALIASES: dict[str, str] = {
    "online": "ONLINE",
    "pos": "POS",
    "point of sale": "POS",
    "point-of-sale": "POS",
}

VERDICT_ALIASES: dict[str, str] = {
    "fraud": "FRAUD",
    "legit": "LEGIT",
    "legitimate": "LEGIT",
}

EVENT_TYPE_ALIASES: dict[str, str] = {
    "login": "LOGIN",
    "device change": "DEVICE_CHANGE",
    "sim swap": "SIM_SWAP",
    "password reset": "PASSWORD_RESET",
    "beneficiary add": "BENEFICIARY_ADD",
    "transfer": "TRANSFER",
    "mfs cash-out": "MFS_CASHOUT",
    "mfs cashout": "MFS_CASHOUT",
    "card payment": "CARD_TXN",
    "card transaction": "CARD_TXN",
    "bill payment": "BILL_PAY",
    "salary credit": "SALARY_CREDIT",
    "incoming remittance": "REMITTANCE_IN",
    "remittance": "REMITTANCE_IN",
    "analyst verdict": "ANALYST_VERDICT",
}

_WINDOW_RE = re.compile(r"\b(?:in|over|within)\s+the\s+(?:last\s+|past\s+)?(\d+)\s+minutes?\b", re.IGNORECASE)
_WINDOW_ALT_RE = re.compile(r"\b(?:last|past)\s+(\d+)\s+minutes?\b", re.IGNORECASE)


def extract_window_minutes(text: str) -> int | None:
    m = _WINDOW_RE.search(text)
    if m:
        return int(m.group(1))
    m = _WINDOW_ALT_RE.search(text)
    if m:
        return int(m.group(1))
    return None


def _includes_current(lower: str) -> bool:
    if any(
        p in lower
        for p in (
            "current event does not count",
            "not counting this",
            "excluding this",
            "before this one",
            "before this event",
        )
    ):
        # Check if explicitly also says "including this"
        if "including this" in lower or "current event also counts" in lower or "with this one included" in lower:
            return True
        return False
    return any(
        p in lower
        for p in (
            "including this",
            "current event also counts",
            "counting this",
            "with this one",
            "this one included",
            "including the current",
        )
    )


def resolve_feature_keyword(clause_text: str) -> str | None:
    """Resolve a natural-English clause or subject phrase to an exact official keyword.

    Covers all 49 f.* features, all 8 built-in facts, and all 35 event.* fields.
    Returns an `unknown.<slug>` string when the clause describes a valid window/metric
    that is intentionally NOT in the official keyword table (Rule Language §1.6 item 5).
    """
    lower = clause_text.lower()
    win = extract_window_minutes(lower)
    inc = _includes_current(lower)

    # ------------------------------------------------------------------
    # 1. MINS-SINCE FEATURES & BUILT-IN BENEFICIARY TIMING
    # ------------------------------------------------------------------
    if "beneficiary" in lower and ("minute" in lower or "since" in lower or "added" in lower):
        if "bank" not in lower and "name" not in lower and "account_id" not in lower:
            return "counterparty.mins_since_beneficiary_add"

    if "sim swap" in lower or ("sim" in lower and "swapped" in lower):
        if "minute" in lower or "ago" in lower or "since" in lower:
            return "f.mins_since_sim_swap"

    if "device change" in lower or ("device" in lower and "changed" in lower):
        if "new device" in lower or "device after" in lower:
            return "f.new_device"
        if "minute" in lower or "ago" in lower or "since" in lower:
            return "f.mins_since_device_change"

    if "password reset" in lower or ("password" in lower and "reset" in lower):
        if "method" in lower or "how the password" in lower:
            if "latest" in lower or "last" in lower or "earlier" in lower or "previous" in lower:
                return "f.last_reset_method"
            return "event.method"
        if "minute" in lower or "ago" in lower or "since" in lower:
            return "f.mins_since_reset"

    if ("since" in lower or "ago" in lower) and "minute" in lower:
        if "failed" in lower and ("login" in lower or "log in" in lower):
            return "f.mins_since_fail"
        if ("successful" in lower or "worked" in lower or "logged in" in lower or "login" in lower or "log in" in lower) and "failed" not in lower:
            return "f.mins_since_login"
        if "outgoing" in lower or ("transfer" in lower and "cash-out" in lower):
            return "f.mins_since_out"

    # ------------------------------------------------------------------
    # 2. LAST-VALUE HISTORICAL FEATURES
    # ------------------------------------------------------------------
    if ("latest" in lower or "last" in lower or "previous" in lower) and "memo" in lower:
        if "cash-out" in lower or "cashout" in lower or "outgoing" in lower:
            return "f.last_out_memo"
        return "f.last_memo"

    if ("latest" in lower or "last" in lower or "earlier" in lower) and "new device" in lower:
        return "f.new_device"

    # ------------------------------------------------------------------
    # 3. WINDOWED HISTORICAL FEATURES (f.*)
    # ------------------------------------------------------------------
    # Distinct agents among MFS cash-outs
    if ("agent" in lower and ("different" in lower or "distinct" in lower or "unique" in lower)) and (
        "cash-out" in lower or "cashout" in lower or "mfs" in lower
    ):
        return "f.agents_90m" if win in (None, 90) else f"unknown.agents_{win}m"

    # Bill payments count
    if "bill payment" in lower and win is not None and "outgoing" not in lower and "transfer" not in lower:
        return "f.bills_20m" if win == 20 else f"unknown.bills_{win}m"

    # Small card transactions (<= 100)
    if "card" in lower and ("100" in lower or "small" in lower) and ("at most 100" in lower or "100 or less" in lower or "small" in lower):
        return "f.small_card_10m" if win in (None, 10) else f"unknown.small_card_{win}m"

    # Card max amount
    if "card" in lower and any(w in lower for w in ("largest", "maximum", "max", "highest", "biggest")):
        if win == 120:
            return "f.card_max_120m"
        if win == 30:
            return "f.card_max_30m"
        return f"unknown.card_max_{win}m"

    # Card payment counts
    if ("card payment" in lower or "card transaction" in lower or "same card" in lower) and win is not None and "outgoing" not in lower:
        card_map = {5: "f.card_cnt_5m", 10: "f.card_count_10m", 15: "f.card_txn_15m", 30: "f.card_30m"}
        return card_map.get(win, f"unknown.card_count_{win}m")

    # MFS cash-out max
    if ("cash-out" in lower or "cashout" in lower or "mfs" in lower) and any(
        w in lower for w in ("largest", "maximum", "max", "highest", "biggest")
    ):
        return "f.cash_max_45m" if win in (None, 45) else f"unknown.cash_max_{win}m"

    # MFS cash-out counts (customer vs account)
    if ("cash-out" in lower or "cashout" in lower) and win is not None and "outgoing" not in lower and "transfer" not in lower:
        if "customer" in lower and win == 60:
            return "f.cash_count_60m"
        if "account" in lower and win == 10:
            return "f.cashouts_10m"
        if win == 60:
            return "f.cash_count_60m"
        if win == 10:
            return "f.cashouts_10m"
        return f"unknown.cashouts_{win}m"

    # Distinct senders / payers to same payee account (counterparty.account_id)
    if (
        ("payee" in lower or "counterparty" in lower)
        and any(w in lower for w in ("different", "distinct", "unique", "sender", "payer", "accounts"))
        and win is not None
    ):
        if win == 15:
            return "f.senders_15m"
        if win == 30:
            return "f.cp_senders_30m"
        if win == 60:
            return "f.senders_to_cp_60m" if inc else "f.payers_60m"
        return f"unknown.cp_senders_{win}m"

    # Device-keyed features
    if "same device" in lower or "from this device" in lower or "on this device" in lower or "by this device" in lower:
        if any(w in lower for w in ("different", "distinct", "unique")) and ("customer" in lower or "people" in lower or "person" in lower):
            return "f.dev_people_60m" if win in (None, 60) else f"unknown.dev_people_{win}m"
        if "10000" in lower and ("transfer" in lower or "cash-out" in lower or "cashout" in lower):
            return "f.dev_big_60m" if win in (None, 60) else f"unknown.dev_big_{win}m"
        if ("fail" in lower) and ("login" in lower or "log in" in lower):
            return "f.dev_fail_30m" if win in (None, 30) else f"unknown.dev_fail_{win}m"

    # Customer distinct devices in logins
    if (
        any(w in lower for w in ("different", "distinct", "unique"))
        and "device" in lower
        and ("login" in lower or "log in" in lower)
    ):
        return "f.devices_60m" if win in (None, 60) else f"unknown.devices_{win}m"

    # Customer amount sum over transfers or logins
    if ("sum" in lower or "total" in lower) and "transfer" in lower and "login" in lower:
        return "f.cust_amt_60m" if win in (None, 60) else f"unknown.cust_amt_{win}m"

    # Failed logins of same customer
    if ("fail" in lower) and ("login" in lower or "log in" in lower) and win is not None:
        if win == 25:
            return "f.failed_25m"
        if win in (20, 30, 45, 60):
            return f"f.failed_logins_{win}m"
        return f"unknown.failed_logins_{win}m"

    # Sum of transfers to new payees (first_seen missing/null)
    if (
        ("sum" in lower or "total" in lower)
        and "transfer" in lower
        and ("never paid" in lower or "new payee" in lower or "first_seen" in lower or "first seen" in lower)
    ):
        return "f.out_new_sum_90m" if win in (None, 90) else f"unknown.out_new_sum_{win}m"

    # Largest transfer amount of same account
    if "transfer" in lower and any(w in lower for w in ("largest", "maximum", "max", "highest", "biggest")) and "outgoing" not in lower:
        return "f.tr_max_60m" if win in (None, 60) else f"unknown.tr_max_{win}m"

    # Outgoing payment sums (all 4 kinds)
    if ("outgoing" in lower or ("transfer" in lower and "cash-out" in lower and "bill" in lower)) and any(
        w in lower for w in ("sum", "total", "amount", "spent", "sent in total")
    ) and not any(w in lower for w in ("number of", "count", "how many", "times", "1 or more outgoing", "at least 1 outgoing")):
        if win == 30 and inc:
            return "f.out_sum_30m_inc"
        if win in (15, 30, 60, 90):
            return f"f.out_sum_{win}m"
        if win is not None:
            return f"unknown.out_sum_{win}m"

    # Outgoing payment counts (all 4 kinds)
    if ("outgoing" in lower or ("transfer" in lower and "cash-out" in lower and "bill" in lower)) and win is not None:
        if win == 60:
            return "f.out_cnt_60m"
        if win in (10, 15, 20, 25, 30):
            return f"f.out_count_{win}m"
        return f"unknown.out_count_{win}m"

    # ------------------------------------------------------------------
    # 4. BUILT-IN FACTS
    # ------------------------------------------------------------------
    if "available balance" in lower or "account balance" in lower or "could still spend" in lower or "balance before" in lower:
        return "account.balance"

    if "hour" in lower and ("dhaka" in lower or "clock" in lower or "time of day" in lower or "local hour" in lower or "transaction hour" in lower or "event hour" in lower):
        return "txn.hour"

    if (
        "home city" in lower
        or "home district" in lower
        or "home geo" in lower
        or "usual city" in lower
        or "usual district" in lower
    ):
        if any(w in lower for w in ("same as", "matches", "in the customer's home", "at the customer's home", "from the customer's home", "is in", "away from", "outside", "whether")):
            return "txn.geo_is_home"
        return "event.customer.home_geo"

    if "percent" in lower or "%" in lower or "monthly average" in lower or "average monthly" in lower:
        if "percent" in lower or "%" in lower or "ratio" in lower or "share" in lower or "of the customer's average" in lower or "of their average" in lower:
            return "txn.amount_pct_of_monthly_avg"
        return "event.customer.avg_monthly_out"

    if "confirmed" in lower and "fraud" in lower and ("payee" in lower or "counterparty" in lower):
        return "counterparty.confirmed_fraud"

    if ("payee" in lower or "counterparty" in lower) and (
        "first paid" in lower or "days ago" in lower or "days since" in lower or "first seen" in lower
    ):
        if "date" in lower and "days" not in lower:
            return "event.counterparty.first_seen"
        return "counterparty.first_seen_days"

    if ("payee" in lower or "counterparty" in lower) and (
        "never paid before" in lower
        or "new payee" in lower
        or "payee is new" in lower
        or "is a new payee" in lower
        or "first time" in lower
    ):
        return "counterparty.is_new"

    # ------------------------------------------------------------------
    # 5. CURRENT EVENT FIELDS (event.*)
    # ------------------------------------------------------------------
    if "memo" in lower:
        return "event.memo"
    if "merchant" in lower:
        if "country" in lower:
            return "event.merchant.country"
        if "category" in lower or "sells" in lower:
            return "event.merchant.category"
        return "event.merchant.id"
    if "biller" in lower or "kind of bill" in lower or "bill category" in lower:
        return "event.biller_category"
    if "entry mode" in lower or "point of sale" in lower or "card was used" in lower or "online" in lower and "card" in lower:
        return "event.entry_mode"
    if "rail" in lower or "sent by" in lower or "over npsb" in lower or "over rtgs" in lower or "over beftn" in lower or "internal transfer" in lower:
        return "event.rail"
    if "segment" in lower or any(
        w in lower for w in ("elderly customer", "student customer", "salaried customer", "business customer", "expat family")
    ):
        return "event.customer.segment"
    if "age band" in lower or "age group" in lower or "aged " in lower or "customer's age" in lower:
        return "event.customer.age_band"
    if "account age" in lower or "days since the account was opened" in lower or "account was opened" in lower:
        return "event.customer.account_age_days"
    if "last active" in lower or "inactive" in lower or "days since the customer was last active" in lower or "dormant" in lower and "days" in lower:
        return "event.customer.last_active_days"
    if "payee" in lower or "counterparty" in lower:
        if "bank" in lower:
            return "event.counterparty.bank"
        if "name" in lower:
            return "event.counterparty.name"
        if "account" in lower:
            return "event.counterparty.account_id"
    if "beneficiary" in lower:
        if "bank" in lower:
            return "event.beneficiary.bank"
        if "name" in lower:
            return "event.beneficiary.name"
        return "event.beneficiary.account_id"
    if "agent" in lower:
        return "event.agent_id"
    if "card" in lower and ("id" in lower or "card used" in lower):
        return "event.card_id"
    if "old device" in lower or "device before" in lower:
        return "event.old_device_id"
    if "new device" in lower or "device after" in lower:
        return "event.new_device_id"
    if "device" in lower:
        return "event.device_id"
    if "source country" in lower or "remittance came from" in lower:
        return "event.source_country"
    if "salary" in lower and "source" in lower:
        return "event.source"
    if "city" in lower or "district" in lower or "location" in lower or "where this event was made" in lower:
        return "event.geo"
    if "amount" in lower or "taka" in lower:
        return "event.amount"
    if "event type" in lower or "type of event" in lower or "event is a " in lower or "it is a " in lower or "it's a " in lower:
        return "event.type"
    if "account" in lower and ("id" in lower or "customer's account" in lower):
        return "event.account_id"
    if "customer" in lower and "id" in lower:
        return "event.customer.id"
    if "verdict" in lower:
        return "event.verdict"
    if "ref_seq" in lower or "referenced event" in lower:
        return "event.ref_seq"
    if "login" in lower and ("worked" in lower or "succeeded" in lower or "success" in lower):
        return "event.success"

    # Unknown fact not in the keyword table (e.g. "risk score", "credit score")
    slug = re.sub(r"[^a-z0-9]+", "_", lower).strip("_")[:48] or "fact"
    return f"unknown.{slug}"


def resolve_enum_value(fact: str, text: str) -> Any | None:
    """Resolve published enum phrases to exact uppercase/canonical enum strings."""
    lower = text.strip().lower()
    if fact == "event.rail":
        for k, v in RAIL_ALIASES.items():
            if re.search(rf"\b{re.escape(k)}\b", lower):
                return v
    if fact == "event.customer.segment":
        for k, v in SEGMENT_ALIASES.items():
            if re.search(rf"\b{re.escape(k)}\b", lower):
                return v
    if fact == "event.customer.age_band":
        for k, v in sorted(AGE_BAND_ALIASES.items(), key=lambda x: -len(x[0])):
            if k in lower:
                return v
    if fact == "event.entry_mode":
        for k, v in ENTRY_MODE_ALIASES.items():
            if re.search(rf"\b{re.escape(k)}\b", lower):
                return v
    if fact == "event.verdict":
        for k, v in VERDICT_ALIASES.items():
            if re.search(rf"\b{re.escape(k)}\b", lower):
                return v
    if fact == "event.type":
        for k, v in sorted(EVENT_TYPE_ALIASES.items(), key=lambda x: -len(x[0])):
            if re.search(rf"\b{re.escape(k)}\b", lower):
                return v
    return None
