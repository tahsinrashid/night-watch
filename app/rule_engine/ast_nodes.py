from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Union

from app.core.constants import MAX_RULE_NESTING_DEPTH
from app.core.errors import CompilationFailedError


@dataclass(frozen=True)
class LeafCondition:
    fact: str
    op: str
    value: Any = None

    def to_dict(self) -> dict[str, Any]:
        return {"fact": self.fact, "op": self.op, "value": self.value}


@dataclass(frozen=True)
class AllCondition:
    children: tuple[ConditionNode, ...]

    def to_dict(self) -> dict[str, Any]:
        return {"all": [c.to_dict() for c in self.children]}


@dataclass(frozen=True)
class AnyCondition:
    children: tuple[ConditionNode, ...]

    def to_dict(self) -> dict[str, Any]:
        return {"any": [c.to_dict() for c in self.children]}


@dataclass(frozen=True)
class NotCondition:
    child: ConditionNode

    def to_dict(self) -> dict[str, Any]:
        return {"not": self.child.to_dict()}


ConditionNode = Union[LeafCondition, AllCondition, AnyCondition, NotCondition]


def condition_from_dict(data: dict[str, Any]) -> ConditionNode:
    if "fact" in data:
        return LeafCondition(fact=data["fact"], op=data["op"], value=data.get("value"))
    if "all" in data:
        return AllCondition(children=tuple(condition_from_dict(c) for c in data["all"]))
    if "any" in data:
        return AnyCondition(children=tuple(condition_from_dict(c) for c in data["any"]))
    if "not" in data:
        return NotCondition(child=condition_from_dict(data["not"]))
    raise CompilationFailedError(f"Invalid condition dict: {data}")


def collect_facts(node: ConditionNode, out: list[str] | None = None) -> list[str]:
    """Collect all referenced fact keywords in deterministic traversal order."""
    if out is None:
        out = []
    if isinstance(node, LeafCondition):
        if node.fact not in out:
            out.append(node.fact)
    elif isinstance(node, (AllCondition, AnyCondition)):
        for child in node.children:
            collect_facts(child, out)
    elif isinstance(node, NotCondition):
        collect_facts(node.child, out)
    return out


def compute_nesting_depth(node: ConditionNode) -> int:
    if isinstance(node, LeafCondition):
        return 1
    if isinstance(node, NotCondition):
        return 1 + compute_nesting_depth(node.child)
    if isinstance(node, (AllCondition, AnyCondition)):
        if not node.children:
            return 1
        return 1 + max(compute_nesting_depth(c) for c in node.children)
    return 1


@dataclass(frozen=True)
class RuleOutcome:
    decision: str  # APPROVE | HOLD | DECLINE
    reason: str
    freeze: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "decision": self.decision,
            "reason": self.reason,
            "freeze": self.freeze,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RuleOutcome:
        return cls(
            decision=data["decision"],
            reason=data["reason"],
            freeze=bool(data.get("freeze", False)),
        )


@dataclass(frozen=True)
class CompiledRule:
    id: str
    priority: int
    enabled: bool
    when: ConditionNode
    then: RuleOutcome
    stop: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "priority": self.priority,
            "enabled": self.enabled,
            "when": self.when.to_dict(),
            "then": self.then.to_dict(),
            "stop": self.stop,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CompiledRule:
        return cls(
            id=data["id"],
            priority=int(data["priority"]),
            enabled=bool(data["enabled"]),
            when=condition_from_dict(data["when"]),
            then=RuleOutcome.from_dict(data["then"]),
            stop=bool(data["stop"]),
        )


@dataclass(frozen=True)
class CompiledRuleset:
    version: str
    default_decision: str
    default_reason: str
    rules: tuple[CompiledRule, ...] = field(default_factory=tuple)

    def sorted_enabled_rules(self) -> list[CompiledRule]:
        return sorted(
            (r for r in self.rules if r.enabled),
            key=lambda r: (r.priority, r.id),
        )

    def all_enabled_facts(self) -> list[str]:
        facts: list[str] = []
        for rule in self.sorted_enabled_rules():
            collect_facts(rule.when, facts)
        return facts

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "default": {
                "decision": self.default_decision,
                "reason": self.default_reason,
            },
            "rules": [r.to_dict() for r in self.rules],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CompiledRuleset:
        default = data["default"]
        return cls(
            version=data["version"],
            default_decision=default["decision"],
            default_reason=default["reason"],
            rules=tuple(CompiledRule.from_dict(r) for r in data.get("rules", [])),
        )


def validate_condition_depth(node: ConditionNode) -> None:
    depth = compute_nesting_depth(node)
    if depth > MAX_RULE_NESTING_DEPTH + 1:
        raise CompilationFailedError(f"Condition nesting depth {depth} exceeds limit")
