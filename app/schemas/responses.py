from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict


class ActionSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["FREEZE"]
    account_id: str


class DecisionResponseSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["APPROVE", "HOLD", "DECLINE", "ACK"]
    reason_codes: list[str]
    matched_rules: list[str]
    actions: list[ActionSchema]
    balance_after: int | None = None
    facts: dict[str, Any] | None = None
    explanation: str | None = None

    def to_clean_dict(self) -> dict[str, Any]:
        """Serialize omitting optional fields that are None (for non-money / pre-rule events)."""
        data: dict[str, Any] = {
            "decision": self.decision,
            "reason_codes": self.reason_codes,
            "matched_rules": self.matched_rules,
            "actions": [a.model_dump() for a in self.actions],
        }
        if self.balance_after is not None:
            data["balance_after"] = self.balance_after
        if self.facts is not None:
            data["facts"] = self.facts
        if self.explanation is not None:
            data["explanation"] = self.explanation
        return data


class ErrorResponseSchema(BaseModel):
    error: str


class HealthResponseSchema(BaseModel):
    status: Literal["ok"] = "ok"
