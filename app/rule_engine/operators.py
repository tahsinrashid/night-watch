from __future__ import annotations

import unicodedata
from typing import Any


def _is_strict_int(val: Any) -> bool:
    return isinstance(val, int) and not isinstance(val, bool)


def _strict_json_equal(a: Any, b: Any) -> bool:
    """Strict JSON type equality: booleans are not numbers; strings are exact."""
    if a is None or b is None:
        return False
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and (a is b)
    if isinstance(a, int) and isinstance(b, int):
        return a == b
    if isinstance(a, str) and isinstance(b, str):
        return a == b
    return False


def _same_json_type(a: Any, b: Any) -> bool:
    if a is None or b is None:
        return False
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool)
    if isinstance(a, int) and isinstance(b, int):
        return True
    if isinstance(a, str) and isinstance(b, str):
        return True
    return False


def evaluate_operator(fact_value: Any, op: str, target_value: Any) -> bool:
    """Evaluate a single leaf operator according to Rule Language Section 1.4.

    CRITICAL RULES:
    - Every operator except `is_missing` returns False when fact_value is None (missing/null)
      or has a type mismatch. This INCLUDES `neq` and `not_in`!
    - Booleans are NOT numbers.
    - Strings in `eq`/`neq` are case-sensitive with no trimming.
    - `contains_any` uses Unicode NFC normalization + lower-casing on both sides.
    """
    if op == "is_missing":
        return fact_value is None

    if fact_value is None:
        return False

    if op == "eq":
        if not _same_json_type(fact_value, target_value):
            return False
        return _strict_json_equal(fact_value, target_value)

    if op == "neq":
        if not _same_json_type(fact_value, target_value):
            return False
        return not _strict_json_equal(fact_value, target_value)

    if op in ("gt", "gte", "lt", "lte"):
        if not (_is_strict_int(fact_value) and _is_strict_int(target_value)):
            return False
        if op == "gt":
            return fact_value > target_value
        if op == "gte":
            return fact_value >= target_value
        if op == "lt":
            return fact_value < target_value
        return fact_value <= target_value

    if op == "in":
        if not isinstance(target_value, list):
            return False
        return any(_strict_json_equal(fact_value, elem) for elem in target_value)

    if op == "not_in":
        if not isinstance(target_value, list):
            return False
        return not any(_strict_json_equal(fact_value, elem) for elem in target_value)

    if op == "contains_any":
        if not isinstance(fact_value, str) or not isinstance(target_value, list):
            return False
        if not target_value:
            return False
        norm_fact = unicodedata.normalize("NFC", fact_value).lower()
        for elem in target_value:
            if not isinstance(elem, str):
                continue
            norm_elem = unicodedata.normalize("NFC", elem).lower()
            if norm_elem in norm_fact:
                return True
        return False

    return False
