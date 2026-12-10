from __future__ import annotations

import hashlib
import json
from typing import Any


def _type_tag(value: Any) -> Any:
    """Recursively tag values so JSON booleans and ints cannot collide during equality checks."""
    if value is None:
        return ["null", None]
    if isinstance(value, bool):
        return ["bool", value]
    if isinstance(value, int):
        return ["int", value]
    if isinstance(value, float):
        return ["float", value]
    if isinstance(value, str):
        return ["str", value]
    if isinstance(value, list):
        return ["list", [_type_tag(v) for v in value]]
    if isinstance(value, dict):
        return ["dict", {k: _type_tag(v) for k, v in sorted(value.items())}]
    return ["other", str(value)]


def canonical_json(payload: Any) -> str:
    """Deterministic UTF-8 canonical JSON string with sorted keys."""
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def payload_hash(payload: Any) -> str:
    """SHA-256 hash of type-preserving canonical JSON so 1 != true != 1.0."""
    tagged = _type_tag(payload)
    encoded = json.dumps(tagged, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()
