from __future__ import annotations

from datetime import date
from typing import Any, Literal, Union

from pydantic import StrictBool, StrictInt, StrictStr, ValidationError, field_validator

from app.core.constants import EVENT_TYPES
from app.core.errors import InvalidFieldError, MissingFieldError, UnknownTypeError
from app.core.timestamps import parse_iso_date
from app.schemas.envelope import BaseStrictModel, EventEnvelope
from app.schemas.rules import RulesetInputSchema
from app.schemas.session import SessionConfigSchema


class CustomerBlockSchema(BaseStrictModel):
    id: StrictStr
    segment: Literal["STUDENT", "SALARIED", "BUSINESS", "ELDERLY", "EXPAT_FAMILY", "GENERAL"]
    age_band: Literal["18-25", "26-35", "36-45", "46-59", "60+"]
    account_age_days: StrictInt
    last_active_days: StrictInt
    avg_monthly_out: StrictInt
    home_geo: StrictStr

    @field_validator("account_age_days", "last_active_days", "avg_monthly_out")
    @classmethod
    def validate_non_negative(cls, value: int) -> int:
        if value < 0:
            raise ValueError("Customer numeric field must be >= 0")
        return value


class CounterpartyBlockSchema(BaseStrictModel):
    account_id: StrictStr
    bank: StrictStr
    name: StrictStr
    first_seen: date | None

    @field_validator("first_seen", mode="before")
    @classmethod
    def validate_first_seen(cls, value: Any) -> date | None:
        if value is None:
            return None
        return parse_iso_date(value)


class BeneficiaryBlockSchema(BaseStrictModel):
    account_id: StrictStr
    bank: StrictStr
    name: StrictStr


class MerchantBlockSchema(BaseStrictModel):
    id: StrictStr
    category: StrictStr
    country: StrictStr


class SessionStartEvent(EventEnvelope):
    type: Literal["SESSION_START"]
    config: SessionConfigSchema

    @field_validator("seq")
    @classmethod
    def validate_start_seq(cls, value: int) -> int:
        if value != 1:
            raise ValueError("SESSION_START must have seq=1")
        return value


class SessionEndEvent(EventEnvelope):
    type: Literal["SESSION_END"]


class LoginEvent(EventEnvelope):
    type: Literal["LOGIN"]
    customer: CustomerBlockSchema
    device_id: StrictStr
    geo: StrictStr
    success: StrictBool


class SimSwapEvent(EventEnvelope):
    type: Literal["SIM_SWAP"]
    customer: CustomerBlockSchema


class DeviceChangeEvent(EventEnvelope):
    type: Literal["DEVICE_CHANGE"]
    customer: CustomerBlockSchema
    old_device_id: StrictStr
    new_device_id: StrictStr


class PasswordResetEvent(EventEnvelope):
    type: Literal["PASSWORD_RESET"]
    customer: CustomerBlockSchema
    device_id: StrictStr
    method: StrictStr


class BeneficiaryAddEvent(EventEnvelope):
    type: Literal["BENEFICIARY_ADD"]
    customer: CustomerBlockSchema
    beneficiary: BeneficiaryBlockSchema


class RulesUpdateEvent(EventEnvelope):
    type: Literal["RULES_UPDATE"]
    rules: RulesetInputSchema


class TransferEvent(EventEnvelope):
    type: Literal["TRANSFER"]
    customer: CustomerBlockSchema
    account_id: StrictStr
    amount: StrictInt
    rail: Literal["NPSB", "BEFTN", "RTGS", "INTERNAL"]
    device_id: StrictStr
    geo: StrictStr
    counterparty: CounterpartyBlockSchema
    memo: StrictStr | None = None

    @field_validator("amount")
    @classmethod
    def validate_amount(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("amount must be positive")
        return value


class MfsCashoutEvent(EventEnvelope):
    type: Literal["MFS_CASHOUT"]
    customer: CustomerBlockSchema
    account_id: StrictStr
    amount: StrictInt
    agent_id: StrictStr
    geo: StrictStr
    memo: StrictStr | None = None

    @field_validator("amount")
    @classmethod
    def validate_amount(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("amount must be positive")
        return value


class CardTxnEvent(EventEnvelope):
    type: Literal["CARD_TXN"]
    customer: CustomerBlockSchema
    account_id: StrictStr
    amount: StrictInt
    card_id: StrictStr
    merchant: MerchantBlockSchema
    entry_mode: Literal["ONLINE", "POS"]

    @field_validator("amount")
    @classmethod
    def validate_amount(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("amount must be positive")
        return value


class BillPayEvent(EventEnvelope):
    type: Literal["BILL_PAY"]
    customer: CustomerBlockSchema
    account_id: StrictStr
    amount: StrictInt
    biller_category: StrictStr

    @field_validator("amount")
    @classmethod
    def validate_amount(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("amount must be positive")
        return value


class SalaryCreditEvent(EventEnvelope):
    type: Literal["SALARY_CREDIT"]
    customer: CustomerBlockSchema
    account_id: StrictStr
    amount: StrictInt
    source: StrictStr

    @field_validator("amount")
    @classmethod
    def validate_amount(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("amount must be positive")
        return value


class RemittanceInEvent(EventEnvelope):
    type: Literal["REMITTANCE_IN"]
    customer: CustomerBlockSchema
    account_id: StrictStr
    amount: StrictInt
    source_country: StrictStr

    @field_validator("amount")
    @classmethod
    def validate_amount(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("amount must be positive")
        return value


class AnalystVerdictEvent(EventEnvelope):
    type: Literal["ANALYST_VERDICT"]
    ref_seq: StrictInt
    verdict: Literal["FRAUD", "LEGIT"]

    @field_validator("ref_seq")
    @classmethod
    def validate_ref_seq(cls, value: int) -> int:
        if value < 1:
            raise ValueError("ref_seq must be >= 1")
        return value


ParsedEvent = Union[
    SessionStartEvent,
    SessionEndEvent,
    LoginEvent,
    SimSwapEvent,
    DeviceChangeEvent,
    PasswordResetEvent,
    BeneficiaryAddEvent,
    RulesUpdateEvent,
    TransferEvent,
    MfsCashoutEvent,
    CardTxnEvent,
    BillPayEvent,
    SalaryCreditEvent,
    RemittanceInEvent,
    AnalystVerdictEvent,
]

EVENT_MODEL_BY_TYPE: dict[str, type[EventEnvelope]] = {
    "SESSION_START": SessionStartEvent,
    "SESSION_END": SessionEndEvent,
    "LOGIN": LoginEvent,
    "SIM_SWAP": SimSwapEvent,
    "DEVICE_CHANGE": DeviceChangeEvent,
    "PASSWORD_RESET": PasswordResetEvent,
    "BENEFICIARY_ADD": BeneficiaryAddEvent,
    "RULES_UPDATE": RulesUpdateEvent,
    "TRANSFER": TransferEvent,
    "MFS_CASHOUT": MfsCashoutEvent,
    "CARD_TXN": CardTxnEvent,
    "BILL_PAY": BillPayEvent,
    "SALARY_CREDIT": SalaryCreditEvent,
    "REMITTANCE_IN": RemittanceInEvent,
    "ANALYST_VERDICT": AnalystVerdictEvent,
}


def _check_required_keys(
    obj: dict[str, Any],
    required_keys: tuple[str, ...],
    nullable_keys: tuple[str, ...] = (),
) -> None:
    """Check presence and non-nullness of required keys before Pydantic validation."""
    for key in required_keys:
        if key not in obj:
            raise MissingFieldError(f"Missing required field: {key}")
        if obj[key] is None and key not in nullable_keys:
            raise MissingFieldError(f"Required field is null: {key}")


def _precheck_null_and_missing(raw: dict[str, Any]) -> str:
    """Enforce exact MISSING_FIELD vs UNKNOWN_TYPE vs INVALID_FIELD distinction."""
    # Check envelope keys
    _check_required_keys(raw, ("session_id", "seq", "type", "ts", "received_at"))

    event_type = raw["type"]
    if not isinstance(event_type, str):
        raise InvalidFieldError("type must be a string")
    if event_type not in EVENT_TYPES:
        raise UnknownTypeError(f"Unknown event type: {event_type}")

    # Event-specific required top-level and nested object null checks
    req_by_type: dict[str, tuple[str, ...]] = {
        "SESSION_START": ("config",),
        "SESSION_END": (),
        "LOGIN": ("customer", "device_id", "geo", "success"),
        "SIM_SWAP": ("customer",),
        "DEVICE_CHANGE": ("customer", "old_device_id", "new_device_id"),
        "PASSWORD_RESET": ("customer", "device_id", "method"),
        "BENEFICIARY_ADD": ("customer", "beneficiary"),
        "RULES_UPDATE": ("rules",),
        "TRANSFER": ("customer", "account_id", "amount", "rail", "device_id", "geo", "counterparty"),
        "MFS_CASHOUT": ("customer", "account_id", "amount", "agent_id", "geo"),
        "CARD_TXN": ("customer", "account_id", "amount", "card_id", "merchant", "entry_mode"),
        "BILL_PAY": ("customer", "account_id", "amount", "biller_category"),
        "SALARY_CREDIT": ("customer", "account_id", "amount", "source"),
        "REMITTANCE_IN": ("customer", "account_id", "amount", "source_country"),
        "ANALYST_VERDICT": ("ref_seq", "verdict"),
    }
    _check_required_keys(raw, req_by_type[event_type])

    if "customer" in req_by_type[event_type]:
        cust = raw["customer"]
        if not isinstance(cust, dict):
            raise InvalidFieldError("customer must be an object")
        _check_required_keys(
            cust,
            ("id", "segment", "age_band", "account_age_days", "last_active_days", "avg_monthly_out", "home_geo"),
        )

    if event_type == "TRANSFER":
        cp = raw["counterparty"]
        if not isinstance(cp, dict):
            raise InvalidFieldError("counterparty must be an object")
        _check_required_keys(cp, ("account_id", "bank", "name", "first_seen"), nullable_keys=("first_seen",))

    if event_type == "BENEFICIARY_ADD":
        ben = raw["beneficiary"]
        if not isinstance(ben, dict):
            raise InvalidFieldError("beneficiary must be an object")
        _check_required_keys(ben, ("account_id", "bank", "name"))

    if event_type == "CARD_TXN":
        merch = raw["merchant"]
        if not isinstance(merch, dict):
            raise InvalidFieldError("merchant must be an object")
        _check_required_keys(merch, ("id", "category", "country"))

    if event_type == "SESSION_START":
        cfg = raw["config"]
        if not isinstance(cfg, dict):
            raise InvalidFieldError("config must be an object")
        _check_required_keys(
            cfg,
            ("night_start", "night_end", "hold_capacity_per_hour", "gap_timeout_ms", "accounts", "rules"),
        )
        if not isinstance(cfg["accounts"], list):
            raise InvalidFieldError("config.accounts must be a list")
        for acc in cfg["accounts"]:
            if not isinstance(acc, dict):
                raise InvalidFieldError("Each account must be an object")
            _check_required_keys(acc, ("account_id", "customer_id", "balance"))
        _check_ruleset_structure(cfg["rules"])

    if event_type == "RULES_UPDATE":
        _check_ruleset_structure(raw["rules"])

    return event_type


def _check_ruleset_structure(rules_obj: Any) -> None:
    if not isinstance(rules_obj, dict):
        raise InvalidFieldError("rules must be an object")
    _check_required_keys(rules_obj, ("version", "default", "rules"))
    if not isinstance(rules_obj["default"], dict):
        raise InvalidFieldError("rules.default must be an object")
    _check_required_keys(rules_obj["default"], ("decision", "reason"))
    if not isinstance(rules_obj["rules"], list):
        raise InvalidFieldError("rules.rules must be a list")
    for item in rules_obj["rules"]:
        if not isinstance(item, dict):
            raise InvalidFieldError("Each rule must be an object")
        _check_required_keys(item, ("id", "priority", "enabled", "text"))


def validate_event_payload(raw: dict[str, Any]) -> ParsedEvent:
    """Validate raw JSON dict against the official schema and raise exact 400 errors."""
    event_type = _precheck_null_and_missing(raw)
    model_cls = EVENT_MODEL_BY_TYPE[event_type]
    try:
        return model_cls.model_validate(raw)  # type: ignore[return-value]
    except ValidationError as exc:
        for err in exc.errors():
            if err.get("type") == "missing":
                raise MissingFieldError(str(err.get("msg"))) from exc
        raise InvalidFieldError(str(exc.errors()[0].get("msg", "Invalid field"))) from exc
