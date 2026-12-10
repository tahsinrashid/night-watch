from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, StrictInt, StrictStr, field_validator

from app.core.timestamps import parse_dhaka_timestamp


class BaseStrictModel(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True)


class EventEnvelope(BaseStrictModel):
    session_id: StrictStr
    seq: StrictInt
    type: StrictStr
    ts: datetime
    received_at: datetime

    @field_validator("session_id")
    @classmethod
    def validate_session_id(cls, value: str) -> str:
        if not value:
            raise ValueError("session_id must be non-empty")
        return value

    @field_validator("seq")
    @classmethod
    def validate_seq(cls, value: int) -> int:
        if value < 1:
            raise ValueError("seq must be >= 1")
        return value

    @field_validator("ts", "received_at", mode="before")
    @classmethod
    def validate_timestamp(cls, value: Any) -> datetime:
        return parse_dhaka_timestamp(value)
