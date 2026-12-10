from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import StrictInt, StrictStr, field_validator

from app.core.timestamps import parse_dhaka_timestamp
from app.schemas.envelope import BaseStrictModel
from app.schemas.rules import RulesetInputSchema


class AccountConfigSchema(BaseStrictModel):
    account_id: StrictStr
    customer_id: StrictStr
    balance: StrictInt

    @field_validator("account_id", "customer_id")
    @classmethod
    def validate_non_empty(cls, value: str) -> str:
        if not value:
            raise ValueError("Identifier must be non-empty")
        return value

    @field_validator("balance")
    @classmethod
    def validate_balance(cls, value: int) -> int:
        if value < 0:
            raise ValueError("balance must be non-negative")
        return value


class SessionConfigSchema(BaseStrictModel):
    night_start: datetime
    night_end: datetime
    hold_capacity_per_hour: StrictInt
    gap_timeout_ms: StrictInt
    accounts: list[AccountConfigSchema]
    rules: RulesetInputSchema

    @field_validator("night_start", "night_end", mode="before")
    @classmethod
    def validate_timestamp(cls, value: Any) -> datetime:
        return parse_dhaka_timestamp(value)

    @field_validator("hold_capacity_per_hour", "gap_timeout_ms")
    @classmethod
    def validate_non_negative(cls, value: int) -> int:
        if value < 0:
            raise ValueError("Value must be non-negative")
        return value
