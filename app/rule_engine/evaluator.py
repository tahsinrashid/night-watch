from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.core.constants import DECISION_SEVERITY
from app.features.calculator import FactCalculator
from app.rule_engine.ast_nodes import (
    AllCondition,
    AnyCondition,
    CompiledRuleset,
    ConditionNode,
    LeafCondition,
    NotCondition,
)
from app.rule_engine.operators import evaluate_operator


@dataclass(frozen=True)
class EvaluationResult:
    decision: str
    reason_codes: list[str]
    matched_rules: list[str]
    should_freeze: bool
    facts: dict[str, Any]


def evaluate_condition(node: ConditionNode, calculator: FactCalculator) -> bool:
    if isinstance(node, LeafCondition):
        fact_val = calculator.get_fact(node.fact)
        return evaluate_operator(fact_val, node.op, node.value)
    if isinstance(node, AllCondition):
        return all(evaluate_condition(child, calculator) for child in node.children)
    if isinstance(node, AnyCondition):
        return any(evaluate_condition(child, calculator) for child in node.children)
    if isinstance(node, NotCondition):
        return not evaluate_condition(node.child, calculator)
    return False


def evaluate_ruleset(ruleset: CompiledRuleset, calculator: FactCalculator) -> EvaluationResult:
    """Evaluate compiled ruleset against a FactCalculator in strict priority/id order."""
    enabled_rules = ruleset.sorted_enabled_rules()
    referenced_facts = ruleset.all_enabled_facts()
    response_facts = calculator.compute_response_facts(referenced_facts)

    matched_rules: list[str] = []
    raw_reasons: list[str] = []
    current_decision: str | None = None
    matched_decline_freeze = False

    for rule in enabled_rules:
        if evaluate_condition(rule.when, calculator):
            matched_rules.append(rule.id)
            raw_reasons.append(rule.then.reason)

            if current_decision is None:
                current_decision = rule.then.decision
            else:
                if DECISION_SEVERITY[rule.then.decision] >= DECISION_SEVERITY[current_decision]:
                    current_decision = rule.then.decision

            if rule.then.decision == "DECLINE" and rule.then.freeze:
                matched_decline_freeze = True

            if rule.stop:
                break

    if not matched_rules:
        return EvaluationResult(
            decision=ruleset.default_decision,
            reason_codes=[ruleset.default_reason],
            matched_rules=[],
            should_freeze=False,
            facts=response_facts,
        )

    # Deduplicate reasons preserving evaluation order; omit NONE if a fraud reason exists
    deduped: list[str] = []
    for code in raw_reasons:
        if code not in deduped:
            deduped.append(code)
    non_none = [c for c in deduped if c != "NONE"]
    final_reasons = non_none if non_none else ["NONE"]

    assert current_decision is not None
    should_freeze = current_decision == "DECLINE" and matched_decline_freeze

    return EvaluationResult(
        decision=current_decision,
        reason_codes=final_reasons,
        matched_rules=matched_rules,
        should_freeze=should_freeze,
        facts=response_facts,
    )
