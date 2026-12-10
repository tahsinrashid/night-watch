from __future__ import annotations

from typing import Literal

from pydantic import StrictBool, StrictInt, StrictStr

from app.schemas.envelope import BaseStrictModel


class RuleDefaultSchema(BaseStrictModel):
    decision: Literal["APPROVE", "HOLD", "DECLINE"]
    reason: Literal[
        "ACCOUNT_TAKEOVER",
        "MULE_ACTIVITY",
        "SOCIAL_ENGINEERING_SCAM",
        "CARD_TESTING",
        "DORMANT_REACTIVATION",
        "NONE",
    ]


class RuleInputSchema(BaseStrictModel):
    id: StrictStr
    priority: StrictInt
    enabled: StrictBool
    text: StrictStr


class RulesetInputSchema(BaseStrictModel):
    version: StrictStr
    default: RuleDefaultSchema
    rules: list[RuleInputSchema]
