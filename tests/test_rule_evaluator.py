from __future__ import annotations

import unicodedata

from app.core.timestamps import parse_dhaka_timestamp
from app.features.calculator import FactCalculator
from app.rule_engine.ast_nodes import (
    AllCondition,
    AnyCondition,
    CompiledRule,
    CompiledRuleset,
    LeafCondition,
    NotCondition,
    RuleOutcome,
)
from app.rule_engine.evaluator import evaluate_ruleset
from app.rule_engine.operators import evaluate_operator


def test_strict_operator_semantics():
    # Booleans are not numbers
    assert evaluate_operator(True, "eq", 1) is False
    assert evaluate_operator(True, "neq", 1) is False
    assert evaluate_operator(True, "gte", 1) is False
    assert evaluate_operator(False, "eq", 0) is False
    assert evaluate_operator(True, "eq", True) is True

    # Strings exact case-sensitive, no trimming
    assert evaluate_operator("Dhaka", "eq", "Dhaka") is True
    assert evaluate_operator("Dhaka", "eq", "dhaka") is False
    assert evaluate_operator("Dhaka ", "eq", "Dhaka") is False

    # Missing / null returns False for EVERYTHING except is_missing (including neq and not_in!)
    assert evaluate_operator(None, "is_missing", True) is True
    assert evaluate_operator("", "is_missing", True) is False
    assert evaluate_operator(None, "neq", "BD") is False
    assert evaluate_operator(None, "not_in", ["BD"]) is False
    assert evaluate_operator(None, "not_in", []) is False

    # Empty lists
    assert evaluate_operator("BD", "in", []) is False
    assert evaluate_operator("BD", "not_in", []) is True
    assert evaluate_operator("hello", "contains_any", []) is False

    # in / not_in strict type
    assert evaluate_operator(1, "in", [True, "1"]) is False
    assert evaluate_operator(1, "not_in", [True, "1"]) is True

    # contains_any Unicode NFC normalization + lower-casing + empty string element
    nfd = unicodedata.normalize("NFD", "Café")
    nfc = unicodedata.normalize("NFC", "café")
    assert evaluate_operator(nfd, "contains_any", [nfc]) is True
    assert evaluate_operator("anything", "contains_any", [""]) is True
    assert evaluate_operator(12345, "contains_any", ["123"]) is False


def test_priority_tie_breaking_stop_and_disabled():
    payload = {
        "session_id": "S-1",
        "seq": 2,
        "type": "TRANSFER",
        "ts": "2026-12-10T23:00:00+06:00",
        "received_at": "2026-12-10T23:00:00+06:00",
        "customer": {
            "id": "C-1",
            "segment": "SALARIED",
            "age_band": "26-35",
            "account_age_days": 100,
            "last_active_days": 1,
            "avg_monthly_out": 10000,
            "home_geo": "Dhaka",
        },
        "account_id": "A-1",
        "amount": 5000,
        "rail": "NPSB",
        "device_id": "D-1",
        "geo": "Dhaka",
        "counterparty": {"account_id": "X-1", "bank": "EBL", "name": "Test", "first_seen": None},
    }
    calc = FactCalculator(
        current_payload=payload,
        current_ts=parse_dhaka_timestamp(payload["ts"]),
        available_balance=20000,
        confirmed_fraud_payees=set(),
        history=[],
    )

    ruleset = CompiledRuleset(
        version="V1",
        default_decision="APPROVE",
        default_reason="NONE",
        rules=(
            CompiledRule(
                id="R-B",
                priority=10,
                enabled=True,
                when=LeafCondition("counterparty.is_new", "eq", True),
                then=RuleOutcome("DECLINE", "MULE_ACTIVITY", freeze=True),
                stop=True,
            ),
            CompiledRule(
                id="R-A",
                priority=10,
                enabled=True,
                when=AllCondition(()),  # empty all -> True
                then=RuleOutcome("HOLD", "ACCOUNT_TAKEOVER", freeze=False),
                stop=False,
            ),
            CompiledRule(
                id="R-C",
                priority=20,
                enabled=True,
                when=NotCondition(AnyCondition(())),  # not(empty any) -> True
                then=RuleOutcome("HOLD", "CARD_TESTING", freeze=False),
                stop=False,
            ),
            CompiledRule(
                id="R-DISABLED",
                priority=1,
                enabled=False,
                when=LeafCondition("account.balance", "gte", 0),
                then=RuleOutcome("DECLINE", "DORMANT_REACTIVATION", freeze=True),
                stop=True,
            ),
        ),
    )

    res = evaluate_ruleset(ruleset, calc)
    # R-A runs before R-B (same priority 10, "R-A" < "R-B"), R-B stops before R-C
    assert res.matched_rules == ["R-A", "R-B"]
    assert res.decision == "DECLINE"
    assert res.reason_codes == ["ACCOUNT_TAKEOVER", "MULE_ACTIVITY"]
    assert res.should_freeze is True
    # Disabled rule's account.balance must NOT be in facts!
    assert "account.balance" not in res.facts
    assert res.facts == {"counterparty.is_new": True}
