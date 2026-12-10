from __future__ import annotations

EVENT_TYPES: frozenset[str] = frozenset(
    {
        "SESSION_START",
        "SESSION_END",
        "LOGIN",
        "SIM_SWAP",
        "DEVICE_CHANGE",
        "PASSWORD_RESET",
        "BENEFICIARY_ADD",
        "RULES_UPDATE",
        "TRANSFER",
        "MFS_CASHOUT",
        "CARD_TXN",
        "BILL_PAY",
        "SALARY_CREDIT",
        "REMITTANCE_IN",
        "ANALYST_VERDICT",
    }
)

MONEY_IN_TYPES: frozenset[str] = frozenset({"SALARY_CREDIT", "REMITTANCE_IN"})
MONEY_OUT_TYPES: frozenset[str] = frozenset({"TRANSFER", "MFS_CASHOUT", "CARD_TXN", "BILL_PAY"})
MONEY_EVENT_TYPES: frozenset[str] = MONEY_IN_TYPES | MONEY_OUT_TYPES

DECISIONS: frozenset[str] = frozenset({"APPROVE", "HOLD", "DECLINE"})
ALL_DECISIONS: frozenset[str] = DECISIONS | {"ACK"}

DECISION_SEVERITY: dict[str, int] = {
    "APPROVE": 1,
    "HOLD": 2,
    "DECLINE": 3,
}

FRAUD_REASONS: frozenset[str] = frozenset(
    {
        "ACCOUNT_TAKEOVER",
        "MULE_ACTIVITY",
        "SOCIAL_ENGINEERING_SCAM",
        "CARD_TESTING",
        "DORMANT_REACTIVATION",
        "NONE",
    }
)

SYSTEM_REASONS: frozenset[str] = frozenset(
    {
        "ACCOUNT_FROZEN",
        "INSUFFICIENT_FUNDS",
        "HOLD_CAPACITY_EXCEEDED",
    }
)

VALID_RAILS: frozenset[str] = frozenset({"NPSB", "BEFTN", "RTGS", "INTERNAL"})
VALID_ENTRY_MODES: frozenset[str] = frozenset({"ONLINE", "POS"})
VALID_VERDICTS: frozenset[str] = frozenset({"FRAUD", "LEGIT"})
VALID_SEGMENTS: frozenset[str] = frozenset(
    {"STUDENT", "SALARIED", "BUSINESS", "ELDERLY", "EXPAT_FAMILY", "GENERAL"}
)
VALID_AGE_BANDS: frozenset[str] = frozenset({"18-25", "26-35", "36-45", "46-59", "60+"})

VALID_OPERATORS: frozenset[str] = frozenset(
    {"eq", "neq", "gt", "gte", "lt", "lte", "in", "not_in", "contains_any", "is_missing"}
)

MAX_RULE_NESTING_DEPTH: int = 5

# Built-in fact keywords from Rule Language Section 2
BUILTIN_FACT_KEYWORDS: frozenset[str] = frozenset(
    {
        "account.balance",
        "txn.hour",
        "txn.geo_is_home",
        "txn.amount_pct_of_monthly_avg",
        "counterparty.is_new",
        "counterparty.first_seen_days",
        "counterparty.confirmed_fraud",
        "counterparty.mins_since_beneficiary_add",
    }
)

# Official event.* keywords from Rule Language Section 2
EVENT_FIELD_KEYWORDS: frozenset[str] = frozenset(
    {
        "event.type",
        "event.amount",
        "event.account_id",
        "event.customer.id",
        "event.customer.segment",
        "event.customer.age_band",
        "event.customer.account_age_days",
        "event.customer.last_active_days",
        "event.customer.avg_monthly_out",
        "event.customer.home_geo",
        "event.geo",
        "event.device_id",
        "event.rail",
        "event.memo",
        "event.counterparty.account_id",
        "event.counterparty.bank",
        "event.counterparty.name",
        "event.counterparty.first_seen",
        "event.agent_id",
        "event.card_id",
        "event.merchant.id",
        "event.merchant.category",
        "event.merchant.country",
        "event.entry_mode",
        "event.biller_category",
        "event.source",
        "event.source_country",
        "event.success",
        "event.old_device_id",
        "event.new_device_id",
        "event.method",
        "event.beneficiary.account_id",
        "event.beneficiary.bank",
        "event.beneficiary.name",
        "event.ref_seq",
        "event.verdict",
    }
)
