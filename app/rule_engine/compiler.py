from __future__ import annotations

from app.core.errors import CompilationFailedError
from app.rule_engine.ast_nodes import CompiledRule, CompiledRuleset
from app.rule_engine.outcomes import split_rule_text
from app.rule_engine.parser import parse_condition
from app.schemas.rules import RuleInputSchema, RulesetInputSchema


def compile_rule(rule_input: RuleInputSchema) -> CompiledRule:
    """Deterministically compile one English rule into a CompiledRule AST."""
    cond_text, outcome, stop = split_rule_text(rule_input.text)
    when_node = parse_condition(cond_text)
    return CompiledRule(
        id=rule_input.id,
        priority=rule_input.priority,
        enabled=rule_input.enabled,
        when=when_node,
        then=outcome,
        stop=stop,
    )


def compile_ruleset(ruleset_input: RulesetInputSchema) -> CompiledRuleset:
    """Compile an entire ruleset. Raises CompilationFailedError (422) on any failure."""
    compiled_rules: list[CompiledRule] = []
    for rule_in in ruleset_input.rules:
        try:
            compiled = compile_rule(rule_in)
        except CompilationFailedError:
            raise
        except Exception as exc:
            raise CompilationFailedError(f"Failed to compile rule {rule_in.id}: {exc}") from exc
        compiled_rules.append(compiled)

    return CompiledRuleset(
        version=ruleset_input.version,
        default_decision=ruleset_input.default.decision,
        default_reason=ruleset_input.default.reason,
        rules=tuple(compiled_rules),
    )
