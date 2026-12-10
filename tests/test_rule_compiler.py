from __future__ import annotations

import pytest

from app.core.errors import CompilationFailedError
from app.rule_engine.compiler import compile_rule, compile_ruleset
from app.schemas.rules import RuleInputSchema, RulesetInputSchema


def _rule(text: str, rule_id: str = "R-1", priority: int = 10, enabled: bool = True) -> RuleInputSchema:
    return RuleInputSchema(id=rule_id, priority=priority, enabled=enabled, text=text)


def test_compile_night0_r1_and_r2_rules():
    r1_text = (
        "If the customer's SIM was swapped 60 minutes ago or less, and it's a transfer to a payee they have "
        "never paid before, and on top of both of those either the amount is 50000 Taka or more or the account "
        "has already sent 1 or more outgoing payments (transfers, MFS cash-outs, card payments or bill payments) "
        "in the 10 minutes before this one, then decline it as an account takeover, freeze the account, and don't "
        "check any further rules."
    )
    compiled_r1 = compile_rule(_rule(r1_text, "R-ATO-02"))
    assert compiled_r1.then.decision == "DECLINE"
    assert compiled_r1.then.reason == "ACCOUNT_TAKEOVER"
    assert compiled_r1.then.freeze is True
    assert compiled_r1.stop is True
    assert compiled_r1.when.to_dict() == {
        "all": [
            {"fact": "f.mins_since_sim_swap", "op": "lte", "value": 60},
            {"fact": "counterparty.is_new", "op": "eq", "value": True},
            {
                "any": [
                    {"fact": "event.amount", "op": "gte", "value": 50000},
                    {"fact": "f.out_count_10m", "op": "gte", "value": 1},
                ]
            },
        ]
    }

    r2_text_1 = (
        "Decline it as an account takeover and freeze the account when three things come together: "
        "the customer's latest SIM swap was 60 minutes ago or less, it's a transfer to a payee this customer "
        "has never paid before, and either the amount is at least 50000 Taka or this account already made at "
        "least 1 outgoing payment (a transfer, MFS cash-out, card payment or bill payment) in the 10 minutes "
        "before this one. Once that matches, don't check any further rules."
    )
    compiled_r2_1 = compile_rule(_rule(r2_text_1, "R-ATO-02"))
    assert compiled_r2_1.when.to_dict() == compiled_r1.when.to_dict()
    assert compiled_r2_1.then.freeze is True
    assert compiled_r2_1.stop is True

    r2_text_2 = (
        "If the customer has failed to log in 2 or more times in the 45 minutes before this event, and their "
        "SIM was swapped 60 minutes ago or less, hold it for the analysts as an account takeover, and keep "
        "checking the rest."
    )
    compiled_r2_2 = compile_rule(_rule(r2_text_2, "R-ATO-03", priority=20))
    assert compiled_r2_2.then.decision == "HOLD"
    assert compiled_r2_2.then.reason == "ACCOUNT_TAKEOVER"
    assert compiled_r2_2.then.freeze is False
    assert compiled_r2_2.stop is False
    assert compiled_r2_2.when.to_dict() == {
        "all": [
            {"fact": "f.failed_logins_45m", "op": "gte", "value": 2},
            {"fact": "f.mins_since_sim_swap", "op": "lte", "value": 60},
        ]
    }


def test_compile_operators_negation_lists_and_types():
    # contains_any with Bangla & English
    r_ca = compile_rule(
        _rule(
            'If the memo contains any of these, ignoring case: "lottery", "বিকাশ", then hold it as a social engineering scam, and keep checking the rest.'
        )
    )
    assert r_ca.when.to_dict() == {"fact": "event.memo", "op": "contains_any", "value": ["lottery", "বিকাশ"]}

    # not + is_missing
    r_not = compile_rule(
        _rule(
            "If it is not the case that the memo is missing or null, then approve it with no fraud reason, and don't check any further rules."
        )
    )
    assert r_not.when.to_dict() == {"not": {"fact": "event.memo", "op": "is_missing", "value": True}}

    # not_in single element
    r_ni = compile_rule(
        _rule(
            'If the merchant country is none of these: "BD", then hold it as card testing, and keep checking the rest.'
        )
    )
    assert r_ni.when.to_dict() == {"fact": "event.merchant.country", "op": "not_in", "value": ["BD"]}

    # explicit type mismatch ("the number 1")
    r_tm = compile_rule(
        _rule(
            "If whether the payee is new equals the number 1, then decline it as mule activity, and don't check any further rules."
        )
    )
    assert r_tm.when.to_dict() == {"fact": "counterparty.is_new", "op": "eq", "value": 1}

    # empty all / empty any
    r_empty_all = compile_rule(
        _rule(
            "If all of an empty list of conditions are met, which is always true, then approve it with no fraud reason, and keep checking the rest."
        )
    )
    assert r_empty_all.when.to_dict() == {"all": []}

    # unknown fact compiles cleanly (evaluates as missing)
    r_unknown = compile_rule(
        _rule(
            "If the customer's risk score is 80 or more, then decline it as an account takeover, and don't check any further rules."
        )
    )
    assert r_unknown.when.to_dict()["fact"].startswith("unknown.")


def test_compilation_failures():
    # Forbidden outcome word ("block")
    with pytest.raises(CompilationFailedError):
        compile_rule(_rule("If the amount is 50000 or more, then block it as an account takeover, and don't check any further rules."))

    # Missing stop instruction
    with pytest.raises(CompilationFailedError):
        compile_rule(_rule("If the amount is 50000 or more, then decline it as an account takeover."))

    # Freeze on HOLD rule is invalid
    with pytest.raises(CompilationFailedError):
        compile_rule(_rule("If the amount is 50000 or more, then hold it as an account takeover and freeze the account, and keep checking the rest."))
