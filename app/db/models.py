from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class NightSession(Base):
    __tablename__ = "sessions"

    session_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    night_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    night_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    gap_timeout_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=1500)
    hold_capacity_per_hour: Mapped[int] = mapped_column(Integer, nullable=False)
    expected_seq: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="ACTIVE")
    active_ruleset_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    default_decision: Mapped[str] = mapped_column(String(16), nullable=False, default="APPROVE")
    default_reason: Mapped[str] = mapped_column(String(64), nullable=False, default="NONE")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)


class Account(Base):
    __tablename__ = "accounts"
    __table_args__ = (
        UniqueConstraint("session_id", "account_id", name="uq_accounts_session_account"),
        Index("ix_accounts_session_account", "session_id", "account_id"),
        Index("ix_accounts_session_customer", "session_id", "customer_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("sessions.session_id", ondelete="CASCADE"), nullable=False
    )
    account_id: Mapped[str] = mapped_column(String(128), nullable=False)
    customer_id: Mapped[str] = mapped_column(String(128), nullable=False)
    opening_balance: Mapped[int] = mapped_column(BigInteger, nullable=False)
    available_balance: Mapped[int] = mapped_column(BigInteger, nullable=False)
    is_frozen: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class EventRecord(Base):
    __tablename__ = "events"
    __table_args__ = (
        UniqueConstraint("session_id", "seq", name="uq_events_session_seq"),
        Index("ix_events_session_seq", "session_id", "seq"),
        Index("ix_events_session_type", "session_id", "event_type"),
        Index("ix_events_session_ts", "session_id", "event_ts"),
        Index("ix_events_session_account", "session_id", "account_id"),
        Index("ix_events_session_customer", "session_id", "customer_id"),
        Index("ix_events_session_counterparty", "session_id", "counterparty_account_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("sessions.session_id", ondelete="CASCADE"), nullable=False
    )
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    event_ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    received_ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    account_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    customer_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    counterparty_account_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    device_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    card_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    payload_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    processing_status: Mapped[str] = mapped_column(String(32), nullable=False, default="PROCESSED")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)


class EventResponseRecord(Base):
    __tablename__ = "event_responses"
    __table_args__ = (
        UniqueConstraint("session_id", "seq", name="uq_event_responses_session_seq"),
        Index("ix_event_responses_session_seq", "session_id", "seq"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("sessions.session_id", ondelete="CASCADE"), nullable=False
    )
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    http_status: Mapped[int] = mapped_column(Integer, nullable=False)
    response_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)


class RulesetRecord(Base):
    __tablename__ = "rulesets"
    __table_args__ = (Index("ix_rulesets_session_seq", "session_id", "source_seq"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("sessions.session_id", ondelete="CASCADE"), nullable=False
    )
    source_seq: Mapped[int] = mapped_column(Integer, nullable=False)
    version: Mapped[str] = mapped_column(String(128), nullable=False)
    original_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    compiled_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    compilation_status: Mapped[str] = mapped_column(String(32), nullable=False)
    error_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)


class HoldRecord(Base):
    __tablename__ = "holds"
    __table_args__ = (
        UniqueConstraint("session_id", "source_seq", name="uq_holds_session_source_seq"),
        Index("ix_holds_session_source_seq", "session_id", "source_seq"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("sessions.session_id", ondelete="CASCADE"), nullable=False
    )
    source_seq: Mapped[int] = mapped_column(Integer, nullable=False)
    source_account_id: Mapped[str] = mapped_column(String(128), nullable=False)
    receiving_account_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    amount: Mapped[int] = mapped_column(BigInteger, nullable=False)
    dhaka_date: Mapped[date] = mapped_column(Date, nullable=False)
    dhaka_hour: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="OPEN")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)


class HourlyHoldUsage(Base):
    __tablename__ = "hourly_hold_usage"
    __table_args__ = (
        UniqueConstraint("session_id", "dhaka_date", "dhaka_hour", name="uq_hold_usage_session_hour"),
        Index("ix_hold_usage_session_hour", "session_id", "dhaka_date", "dhaka_hour"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("sessions.session_id", ondelete="CASCADE"), nullable=False
    )
    dhaka_date: Mapped[date] = mapped_column(Date, nullable=False)
    dhaka_hour: Mapped[int] = mapped_column(Integer, nullable=False)
    used_capacity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class ConfirmedFraudCounterparty(Base):
    __tablename__ = "confirmed_fraud_counterparties"
    __table_args__ = (
        UniqueConstraint("session_id", "payee_account_id", name="uq_confirmed_fraud_session_payee"),
        Index("ix_confirmed_fraud_session_payee", "session_id", "payee_account_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("sessions.session_id", ondelete="CASCADE"), nullable=False
    )
    payee_account_id: Mapped[str] = mapped_column(String(128), nullable=False)
    confirmed_by_seq: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
