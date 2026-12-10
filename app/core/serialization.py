from __future__ import annotations

import json
from typing import Any

from app.core.errors import MalformedJsonError
from app.utils.canonical_json import canonical_json, payload_hash


def parse_json_object(raw_body: bytes) -> dict[str, Any]:
    """Parse raw HTTP body as a JSON object; raise MalformedJsonError otherwise."""
    if not raw_body:
        raise MalformedJsonError("Empty request body")
    try:
        parsed = json.loads(raw_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise MalformedJsonError(f"Invalid JSON: {exc}") from exc
    if not isinstance(parsed, dict):
        raise MalformedJsonError("Request body must be a JSON object")
    return parsed


__all__ = ["parse_json_object", "canonical_json", "payload_hash"]
