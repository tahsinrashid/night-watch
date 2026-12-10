from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from app.core.timestamps import parse_dhaka_timestamp


@dataclass(frozen=True)
class HistoricalEvent:
    seq: int
    event_type: str
    ts: datetime
    payload: dict[str, Any]

    @classmethod
    def from_record(cls, seq: int, event_type: str, ts: datetime, payload: dict[str, Any]) -> HistoricalEvent:
        # Ensure we use the exact Dhaka ts from payload if DB returned naive datetime (e.g. SQLite)
        raw_ts = payload.get("ts")
        parsed_ts = parse_dhaka_timestamp(raw_ts) if isinstance(raw_ts, str) else ts
        return cls(seq=seq, event_type=event_type, ts=parsed_ts, payload=payload)
