from __future__ import annotations

from typing import Any


def build_ack_response() -> dict[str, Any]:
    return {
        "decision": "ACK",
        "reason_codes": ["NONE"],
        "matched_rules": [],
        "actions": [],
    }


def build_money_in_response(
    event_type: str, amount: int, account_id: str, balance_after: int
) -> dict[str, Any]:
    return {
        "decision": "APPROVE",
        "reason_codes": ["NONE"],
        "matched_rules": [],
        "actions": [],
        "balance_after": balance_after,
        "explanation": (
            f"APPROVE incoming {event_type} of {amount} Taka credited to {account_id}; "
            f"new available balance is {balance_after} Taka."
        ),
    }


def build_pre_rule_decline_response(
    reason_code: str,
    account_id: str,
    amount: int,
    balance_after: int,
) -> dict[str, Any]:
    if reason_code == "ACCOUNT_FROZEN":
        expl = f"DECLINE (ACCOUNT_FROZEN): account {account_id} is frozen; available balance remains {balance_after} Taka."
    else:
        expl = (
            f"DECLINE (INSUFFICIENT_FUNDS): available balance {balance_after} Taka "
            f"is lower than requested amount {amount} Taka on {account_id}."
        )
    return {
        "decision": "DECLINE",
        "reason_codes": [reason_code],
        "matched_rules": [],
        "actions": [],
        "balance_after": balance_after,
        "explanation": expl,
    }


def _format_fact_val(val: Any) -> str:
    if val is None:
        return "null"
    if isinstance(val, bool):
        return "true" if val else "false"
    return str(val)


def build_rule_money_response(
    decision: str,
    reason_codes: list[str],
    matched_rules: list[str],
    actions: list[dict[str, str]],
    balance_after: int,
    facts: dict[str, Any],
) -> dict[str, Any]:
    rules_part = ", ".join(matched_rules) if matched_rules else "default ruleset"
    reasons_part = ", ".join(reason_codes)
    facts_part = ", ".join(f"{k}={_format_fact_val(v)}" for k, v in facts.items())
    if facts_part:
        explanation = f"{decision} by {rules_part} ({reasons_part}); facts: {facts_part}."
    else:
        explanation = f"{decision} by {rules_part} ({reasons_part})."

    return {
        "decision": decision,
        "reason_codes": reason_codes,
        "matched_rules": matched_rules,
        "actions": actions,
        "balance_after": balance_after,
        "facts": facts,
        "explanation": explanation,
    }
