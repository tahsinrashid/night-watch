from __future__ import annotations

from datetime import datetime
from typing import Any

from app.core.constants import BUILTIN_FACT_KEYWORDS
from app.core.timestamps import whole_minutes_between, within_window_minutes
from app.features.builtins import compute_builtin_fact
from app.features.event_fields import extract_path, get_event_field
from app.features.history import HistoricalEvent
from app.features.registry import FEATURE_REGISTRY, FeatureSpec


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _passes_filter(payload: dict[str, Any], filter_kind: str | None) -> bool:
    if filter_kind is None:
        return True
    if filter_kind == "success_false":
        val = extract_path(payload, "success")
        return isinstance(val, bool) and val is False
    if filter_kind == "success_true":
        val = extract_path(payload, "success")
        return isinstance(val, bool) and val is True
    if filter_kind == "amount_gte_10000":
        amt = extract_path(payload, "amount")
        return _is_int(amt) and amt >= 10000
    if filter_kind == "amount_lte_100":
        amt = extract_path(payload, "amount")
        return _is_int(amt) and amt <= 100
    if filter_kind == "first_seen_missing":
        return extract_path(payload, "counterparty.first_seen") is None
    return False


def _strict_key_equal(a: Any, b: Any) -> bool:
    """Strict JSON equality so booleans never equal integers."""
    if type(a) is not type(b):
        return False
    return a == b


def compute_feature(
    spec: FeatureSpec,
    current_payload: dict[str, Any],
    current_ts: datetime,
    history: list[HistoricalEvent],
) -> Any:
    """Compute one historical feature according to Rule Language Section 1.6 & Section 2."""
    current_key = extract_path(current_payload, spec.match_key)
    if current_key is None:
        return None

    # Gather matching candidate events in chronological/seq order
    candidates: list[tuple[datetime, dict[str, Any]]] = []
    for past in history:
        if past.event_type not in spec.event_types:
            continue
        past_key = extract_path(past.payload, spec.match_key)
        if past_key is None or not _strict_key_equal(past_key, current_key):
            continue
        if not _passes_filter(past.payload, spec.filter_kind):
            continue
        if spec.window_minutes is not None:
            if not within_window_minutes(past.ts, current_ts, spec.window_minutes):
                continue
        candidates.append((past.ts, past.payload))

    if spec.include_current:
        curr_type = current_payload.get("type")
        if curr_type in spec.event_types and _passes_filter(current_payload, spec.filter_kind):
            candidates.append((current_ts, current_payload))

    if spec.agg == "count":
        return len(candidates)

    if spec.agg == "count_distinct":
        assert spec.target_field is not None
        seen: set[tuple[str, Any]] = set()
        for _, payload in candidates:
            val = extract_path(payload, spec.target_field)
            if val is not None and not isinstance(val, (dict, list)):
                seen.add((type(val).__name__, val))
        return len(seen)

    if spec.agg == "sum":
        assert spec.target_field is not None
        total = 0
        for _, payload in candidates:
            val = extract_path(payload, spec.target_field)
            if _is_int(val):
                total += val
        return total

    if spec.agg == "max":
        assert spec.target_field is not None
        values: list[int] = []
        for _, payload in candidates:
            val = extract_path(payload, spec.target_field)
            if _is_int(val):
                values.append(val)
        return max(values) if values else None

    if spec.agg == "mins_since":
        if not candidates:
            return None
        latest_ts = candidates[-1][0]
        return whole_minutes_between(latest_ts, current_ts)

    if spec.agg == "last_value":
        assert spec.target_field is not None
        if not candidates:
            return None
        latest_payload = candidates[-1][1]
        return extract_path(latest_payload, spec.target_field)

    return spec.default_value


class FactCalculator:
    """Computes only the facts/features read by enabled rules of the live ruleset."""

    def __init__(
        self,
        current_payload: dict[str, Any],
        current_ts: datetime,
        available_balance: int | None,
        confirmed_fraud_payees: set[str],
        history: list[HistoricalEvent],
    ) -> None:
        self.current_payload = current_payload
        self.current_ts = current_ts
        self.available_balance = available_balance
        self.confirmed_fraud_payees = confirmed_fraud_payees
        self.history = history
        self._cache: dict[str, Any] = {}

    def get_fact(self, keyword: str) -> Any:
        if keyword in self._cache:
            return self._cache[keyword]

        if keyword.startswith("event."):
            val = get_event_field(self.current_payload, keyword)
        elif keyword in BUILTIN_FACT_KEYWORDS:
            val = compute_builtin_fact(
                keyword=keyword,
                current_payload=self.current_payload,
                current_ts=self.current_ts,
                available_balance=self.available_balance,
                confirmed_fraud_payees=self.confirmed_fraud_payees,
                history=self.history,
            )
        elif keyword in FEATURE_REGISTRY:
            val = compute_feature(
                spec=FEATURE_REGISTRY[keyword],
                current_payload=self.current_payload,
                current_ts=self.current_ts,
                history=self.history,
            )
        else:
            # Unknown keyword not in the official table counts as missing
            val = None

        self._cache[keyword] = val
        return val

    def compute_response_facts(self, referenced_keywords: list[str]) -> dict[str, Any]:
        """Return only official built-in facts and f.* features referenced by enabled rules.

        Never echoes event.* fields, disabled rules' facts, or unknown keywords.
        """
        result: dict[str, Any] = {}
        for kw in referenced_keywords:
            if kw in result:
                continue
            if kw in BUILTIN_FACT_KEYWORDS or kw in FEATURE_REGISTRY:
                result[kw] = self.get_fact(kw)
        return result
