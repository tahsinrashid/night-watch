from __future__ import annotations

from typing import Any


def extract_path(event_dict: dict[str, Any], dotted_path: str) -> Any:
    """Extract a nested value by dotted path from an event dictionary.

    Returns None if any segment is absent, null, or attempts to index into a list.
    Empty string "", 0, and False are preserved as present values.
    """
    if not dotted_path:
        return None
    parts = dotted_path.split(".")
    current: Any = event_dict
    for part in parts:
        if not isinstance(current, dict):
            return None
        if part not in current:
            return None
        current = current[part]
        if current is None:
            return None
    if isinstance(current, list):
        return None
    return current


def get_event_field(event_dict: dict[str, Any], keyword: str) -> Any:
    """Resolve an `event.<path>` keyword from the current event payload."""
    if not keyword.startswith("event."):
        return None
    return extract_path(event_dict, keyword[len("event.") :])
