from __future__ import annotations

import re
from typing import Any

from app.core.errors import CompilationFailedError
from app.rule_engine.aliases import resolve_enum_value, resolve_feature_keyword
from app.rule_engine.ast_nodes import (
    AllCondition,
    AnyCondition,
    ConditionNode,
    LeafCondition,
    NotCondition,
    validate_condition_depth,
)
from app.rule_engine.grammar import (
    ALL_COLON_RE,
    ANY_COLON_RE,
    EMPTY_ALL_RE,
    EMPTY_ANY_RE,
    NOT_PREFIX_RE,
    split_top_level_and,
    split_top_level_or,
)
from app.rule_engine.lexer import ProtectedText, extract_quoted_strings, normalize_english, protect_text

_INT_RE = re.compile(r"(?<![A-Za-z0-9_])(-?\d+)(?![A-Za-z0-9_])")


def parse_condition(condition_text: str) -> ConditionNode:
    """Recursively parse a natural-English condition into a validated ConditionNode AST."""
    normalized = normalize_english(condition_text)
    if not normalized:
        raise CompilationFailedError("Empty condition text")
    protected = protect_text(normalized)
    node = _parse_node(protected.masked.strip(), protected)
    validate_condition_depth(node)
    return node


def _strip_outer_filler(s: str) -> str:
    s = s.strip()
    s = re.sub(r"^(?:that\s+)+", "", s, flags=re.IGNORECASE).strip()
    if s.endswith("."):
        s = s[:-1].strip()
    return s


def _parse_node(masked: str, pt: ProtectedText) -> ConditionNode:
    s = _strip_outer_filler(masked)
    if not s:
        raise CompilationFailedError("Empty condition clause")

    # 1. Empty condition groups
    if EMPTY_ALL_RE.match(s):
        return AllCondition(children=())
    if EMPTY_ANY_RE.match(s):
        return AnyCondition(children=())

    # 2. Negation: "it is not the case that ..."
    not_m = NOT_PREFIX_RE.match(s)
    if not_m:
        inner = _parse_node(not_m.group(1), pt)
        return NotCondition(child=inner)

    # 3. Explicit colon groups: "all of these: ..." / "three things come together: ..."
    all_m = ALL_COLON_RE.match(s)
    if all_m:
        body = all_m.group(1).strip()
        parts = split_top_level_and(body)
        if len(parts) == 1 and ";" in body:
            parts = [p.strip() for p in body.split(";") if p.strip()]
        children = tuple(_parse_node(p, pt) for p in parts)
        return AllCondition(children=children)

    any_m = ANY_COLON_RE.match(s)
    if any_m:
        body = any_m.group(1).strip()
        parts = split_top_level_or(body)
        if len(parts) == 1 and ";" in body:
            parts = [p.strip() for p in body.split(";") if p.strip()]
        children = tuple(_parse_node(p, pt) for p in parts)
        return AnyCondition(children=children)

    # 4. "both A and B"
    if re.match(r"^both\s+", s, re.IGNORECASE):
        inner_body = re.sub(r"^both\s+", "", s, flags=re.IGNORECASE).strip()
        parts = split_top_level_and(inner_body)
        if len(parts) >= 2:
            return AllCondition(children=tuple(_parse_node(p, pt) for p in parts))

    # 5. "either A or B"
    if re.match(r"^either\s+", s, re.IGNORECASE):
        inner_body = re.sub(r"^either\s+", "", s, flags=re.IGNORECASE).strip()
        parts = split_top_level_or(inner_body)
        if len(parts) >= 2:
            return AnyCondition(children=tuple(_parse_node(p, pt) for p in parts))

    # 6. Top-level conjunction ("A, and B, and C")
    and_parts = split_top_level_and(s)
    if len(and_parts) > 1:
        return AllCondition(children=tuple(_parse_node(p, pt) for p in and_parts))

    # 7. Top-level disjunction ("A or B")
    or_parts = split_top_level_or(s)
    if len(or_parts) > 1:
        return AnyCondition(children=tuple(_parse_node(p, pt) for p in or_parts))

    # 8. Leaf condition
    restored = pt.restore(s).strip()
    return _parse_leaf(restored)


def _parse_typed_literal(text: str, fact: str) -> Any:
    """Parse an explicitly typed or bare literal value."""
    s = text.strip()
    # Explicit type annotations per Rule Language §1.7: "the number 1", 'the string "7000"'
    m_num = re.search(r"\bthe\s+number\s+(-?\d+)\b", s, re.IGNORECASE)
    if m_num:
        return int(m_num.group(1))
    m_str = re.search(r'\bthe\s+string\s+"([^"]*)"', s, re.IGNORECASE)
    if m_str:
        return m_str.group(1)

    quoted = extract_quoted_strings(s)
    if quoted:
        return quoted[-1]

    lower = s.lower()
    if re.search(r"\btrue\b", lower):
        return True
    if re.search(r"\bfalse\b", lower):
        return False
    if re.search(r"\bnull\b", lower):
        return None

    enum_val = resolve_enum_value(fact, s)
    if enum_val is not None:
        return enum_val

    nums = _INT_RE.findall(s)
    if nums:
        return int(nums[-1])

    raise CompilationFailedError(f"Could not parse literal value from: {text!r}")


def _parse_list_values(rhs: str, fact: str) -> list[Any]:
    """Parse list literals for in, not_in, and contains_any."""
    lower = rhs.lower()
    if "empty list" in lower:
        return []

    # If double-quoted strings are present, extract them in exact order
    quoted = extract_quoted_strings(rhs)
    if quoted and "the number" not in lower:
        return quoted

    # Otherwise split by comma / 'or' / 'and' and parse each item
    raw_items = re.split(r",\s*(?:or\s+|and\s+)?|\s+or\s+|\s+and\s+", rhs.strip())
    values: list[Any] = []
    for item in raw_items:
        item = item.strip().strip(".")
        if not item:
            continue
        values.append(_parse_typed_literal(item, fact))
    return values


def _extract_threshold_number(clause: str) -> int | None:
    """Extract the comparison threshold integer, skipping window sizes like 'in the 10 minutes' or 'at most 100'."""
    # Remove window phrases and filter thresholds before searching for the comparison number
    cleaned = re.sub(r"\b(?:in|over|within)\s+the\s+(?:last\s+|past\s+)?\d+\s+minutes?\b", " ", clause, flags=re.IGNORECASE)
    cleaned = re.sub(r"\b(?:last|past)\s+\d+\s+minutes?\b", " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\bwhose\s+amount\s+is\s+(?:at\s+least\s+10000|at\s+most\s+100)\b", " ", cleaned, flags=re.IGNORECASE)
    nums = _INT_RE.findall(cleaned)
    if nums:
        return int(nums[0])
    return None


def _parse_leaf(clause: str) -> LeafCondition:
    """Parse a single natural-English atomic comparison into a LeafCondition."""
    lower = clause.lower().strip()

    # Special case: explicit empty list mention for contains_any / in / not_in
    # 1. is_missing: "is missing or null"
    if re.search(r"\bis\s+missing\s+or\s+null\b", lower):
        lhs = re.split(r"\bis\s+missing\s+or\s+null\b", clause, maxsplit=1, flags=re.IGNORECASE)[0]
        fact = resolve_feature_keyword(lhs)
        assert fact is not None
        return LeafCondition(fact=fact, op="is_missing", value=True)

    # 2. contains_any: "contains any of these, ignoring case: ..."
    m_ca = re.search(r"\bcontains\s+any\s+of\s+(?:these,?\s*(?:ignoring\s+case)?\s*:?|an\s+empty\s+list[^:]*)", clause, re.IGNORECASE)
    if m_ca:
        lhs = clause[: m_ca.start()].strip()
        rhs = clause[m_ca.end() :].strip()
        fact = resolve_feature_keyword(lhs)
        assert fact is not None
        if "empty list" in m_ca.group(0).lower() or "empty list" in rhs.lower():
            return LeafCondition(fact=fact, op="contains_any", value=[])
        values = extract_quoted_strings(rhs)
        if not values:
            values = _parse_list_values(rhs, fact)
        return LeafCondition(fact=fact, op="contains_any", value=values)

    # 3. not_in: "is none of ..."
    m_notin = re.search(r"\bis\s+none\s+of\s+(?:these\s*:?|the\s+following\s*:?)?", clause, re.IGNORECASE)
    if m_notin:
        lhs = clause[: m_notin.start()].strip()
        rhs = clause[m_notin.end() :].strip()
        fact = resolve_feature_keyword(lhs)
        assert fact is not None
        values = _parse_list_values(rhs, fact)
        return LeafCondition(fact=fact, op="not_in", value=values)

    # 4. in: "is one of ..."
    m_in = re.search(r"\bis\s+one\s+of\s+(?:these\s*:?|the\s+following\s*:?)?", clause, re.IGNORECASE)
    if m_in:
        lhs = clause[: m_in.start()].strip()
        rhs = clause[m_in.end() :].strip()
        fact = resolve_feature_keyword(lhs)
        assert fact is not None
        values = _parse_list_values(rhs, fact)
        return LeafCondition(fact=fact, op="in", value=values)

    # 5. neq: "is not equal to" / "is something other than"
    m_neq = re.search(r"\b(?:is\s+not\s+equal\s+to|is\s+something\s+other\s+than)\b", clause, re.IGNORECASE)
    if m_neq:
        lhs = clause[: m_neq.start()].strip()
        rhs = clause[m_neq.end() :].strip()
        fact = resolve_feature_keyword(lhs)
        assert fact is not None
        val = _parse_typed_literal(rhs, fact)
        return LeafCondition(fact=fact, op="neq", value=val)

    # 6. Check special age band phrase "aged 60 or more" BEFORE numeric gte
    if re.search(r"\baged\s+60\s+or\s+(?:more|older)\b", lower):
        return LeafCondition(fact="event.customer.age_band", op="eq", value="60+")

    # 7. Numeric boundary operators (Rule Language §1.7)
    # gte: "X or more", "at least X"
    if re.search(r"\b(?:or\s+more|at\s+least)\b", lower):
        fact = resolve_feature_keyword(clause)
        assert fact is not None
        val = _extract_threshold_number(clause)
        if val is None:
            raise CompilationFailedError(f"Missing numeric threshold for gte in: {clause!r}")
        return LeafCondition(fact=fact, op="gte", value=val)

    # lte: "X or less", "no more than X", "at most X"
    if re.search(r"\b(?:or\s+less|no\s+more\s+than|at\s+most)\b", lower):
        fact = resolve_feature_keyword(clause)
        assert fact is not None
        val = _extract_threshold_number(clause)
        if val is None:
            raise CompilationFailedError(f"Missing numeric threshold for lte in: {clause!r}")
        return LeafCondition(fact=fact, op="lte", value=val)

    # gt: "more than X", "greater than X"
    if re.search(r"\b(?:more\s+than|greater\s+than)\b", lower):
        fact = resolve_feature_keyword(clause)
        assert fact is not None
        val = _extract_threshold_number(clause)
        if val is None:
            raise CompilationFailedError(f"Missing numeric threshold for gt in: {clause!r}")
        return LeafCondition(fact=fact, op="gt", value=val)

    # lt: "less than X", "fewer than X"
    if re.search(r"\b(?:less\s+than|fewer\s+than)\b", lower):
        fact = resolve_feature_keyword(clause)
        assert fact is not None
        val = _extract_threshold_number(clause)
        if val is None:
            raise CompilationFailedError(f"Missing numeric threshold for lt in: {clause!r}")
        return LeafCondition(fact=fact, op="lt", value=val)

    # 8. Explicit equality: "equals ...", "is equal to ..."
    m_eq = re.search(r"\b(?:is\s+equal\s+to|equals)\b", clause, re.IGNORECASE)
    if m_eq:
        lhs = clause[: m_eq.start()].strip()
        rhs = clause[m_eq.end() :].strip()
        fact = resolve_feature_keyword(lhs)
        assert fact is not None
        val = _parse_typed_literal(rhs, fact)
        return LeafCondition(fact=fact, op="eq", value=val)

    # 9. Implicit boolean & enum facts (e.g., "it's a transfer to a payee they have never paid before")
    fact = resolve_feature_keyword(clause)
    assert fact is not None

    if fact == "counterparty.is_new":
        # Check if explicitly compared to false/number
        if re.search(r"\bthe\s+number\s+(-?\d+)\b", lower):
            val = _parse_typed_literal(clause, fact)
            return LeafCondition(fact=fact, op="eq", value=val)
        if re.search(r"\bfalse\b", lower):
            return LeafCondition(fact=fact, op="eq", value=False)
        return LeafCondition(fact=fact, op="eq", value=True)

    if fact == "counterparty.confirmed_fraud":
        if re.search(r"\bfalse\b", lower):
            return LeafCondition(fact=fact, op="eq", value=False)
        return LeafCondition(fact=fact, op="eq", value=True)

    if fact == "txn.geo_is_home":
        if any(w in lower for w in ("away from", "outside", "not in", "not at", "different from", "false")):
            return LeafCondition(fact=fact, op="eq", value=False)
        return LeafCondition(fact=fact, op="eq", value=True)

    # Quoted string or enum or number or boolean after "is" / "was" / "sent by"
    m_is = re.search(r"\b(?:is|was|are)\b", clause, re.IGNORECASE)
    rhs_candidate = clause[m_is.end() :].strip() if m_is else clause

    # Check explicit typed literal
    if re.search(r"\bthe\s+(?:number|string)\b", rhs_candidate, re.IGNORECASE):
        val = _parse_typed_literal(rhs_candidate, fact)
        return LeafCondition(fact=fact, op="eq", value=val)

    quoted = extract_quoted_strings(rhs_candidate)
    if quoted:
        return LeafCondition(fact=fact, op="eq", value=quoted[-1])

    enum_val = resolve_enum_value(fact, clause)
    if enum_val is not None:
        return LeafCondition(fact=fact, op="eq", value=enum_val)

    if re.search(r"\btrue\b", rhs_candidate.lower()):
        return LeafCondition(fact=fact, op="eq", value=True)
    if re.search(r"\bfalse\b", rhs_candidate.lower()):
        return LeafCondition(fact=fact, op="eq", value=False)

    nums = _INT_RE.findall(rhs_candidate)
    if nums:
        return LeafCondition(fact=fact, op="eq", value=int(nums[-1]))

    raise CompilationFailedError(f"Could not compile leaf condition: {clause!r}")
