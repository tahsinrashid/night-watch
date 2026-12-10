from __future__ import annotations

from datetime import date, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.database import is_postgres
from app.db.models import (
    Account,
    ConfirmedFraudCounterparty,
    EventRecord,
    EventResponseRecord,
    HoldRecord,
    HourlyHoldUsage,
    NightSession,
    RulesetRecord,
)


class SessionRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_session(self, session_id: str, for_update: bool = False) -> NightSession | None:
        stmt = select(NightSession).where(NightSession.session_id == session_id)
        if for_update and is_postgres(self.db):
            stmt = stmt.with_for_update()
        return self.db.execute(stmt).scalar_one_or_none()

    def create_session(
        self,
        session_id: str,
        night_start: datetime,
        night_end: datetime,
        gap_timeout_ms: int,
        hold_capacity_per_hour: int,
        default_decision: str,
        default_reason: str,
        expected_seq: int = 1,
    ) -> NightSession:
        rec = NightSession(
            session_id=session_id,
            night_start=night_start,
            night_end=night_end,
            gap_timeout_ms=gap_timeout_ms,
            hold_capacity_per_hour=hold_capacity_per_hour,
            expected_seq=expected_seq,
            status="ACTIVE",
            default_decision=default_decision,
            default_reason=default_reason,
        )
        self.db.add(rec)
        self.db.flush()
        return rec

    def create_accounts(self, session_id: str, accounts: list[dict[str, Any]]) -> None:
        for acc in accounts:
            self.db.add(
                Account(
                    session_id=session_id,
                    account_id=acc["account_id"],
                    customer_id=acc["customer_id"],
                    opening_balance=acc["balance"],
                    available_balance=acc["balance"],
                    is_frozen=False,
                )
            )
        self.db.flush()

    def get_account(
        self, session_id: str, account_id: str, for_update: bool = False
    ) -> Account | None:
        stmt = select(Account).where(
            Account.session_id == session_id,
            Account.account_id == account_id,
        )
        if for_update and is_postgres(self.db):
            stmt = stmt.with_for_update()
        return self.db.execute(stmt).scalar_one_or_none()

    def account_exists(self, session_id: str, account_id: str) -> bool:
        stmt = select(Account.id).where(
            Account.session_id == session_id,
            Account.account_id == account_id,
        )
        return self.db.execute(stmt).scalar_one_or_none() is not None

    def get_response(self, session_id: str, seq: int) -> EventResponseRecord | None:
        stmt = select(EventResponseRecord).where(
            EventResponseRecord.session_id == session_id,
            EventResponseRecord.seq == seq,
        )
        return self.db.execute(stmt).scalar_one_or_none()

    def save_response(
        self,
        session_id: str,
        seq: int,
        http_status: int,
        response_json: dict[str, Any],
        req_payload_hash: str,
    ) -> EventResponseRecord:
        rec = EventResponseRecord(
            session_id=session_id,
            seq=seq,
            http_status=http_status,
            response_json=response_json,
            payload_hash=req_payload_hash,
        )
        self.db.add(rec)
        self.db.flush()
        return rec

    def save_event(
        self,
        session_id: str,
        seq: int,
        event_type: str,
        event_ts: datetime,
        received_ts: datetime,
        payload_json: dict[str, Any],
        processing_status: str = "PROCESSED",
    ) -> EventRecord:
        customer = payload_json.get("customer") if isinstance(payload_json.get("customer"), dict) else {}
        counterparty = (
            payload_json.get("counterparty") if isinstance(payload_json.get("counterparty"), dict) else {}
        )
        rec = EventRecord(
            session_id=session_id,
            seq=seq,
            event_type=event_type,
            event_ts=event_ts,
            received_ts=received_ts,
            account_id=payload_json.get("account_id"),
            customer_id=customer.get("id") if customer else None,
            counterparty_account_id=counterparty.get("account_id") if counterparty else None,
            device_id=payload_json.get("device_id"),
            card_id=payload_json.get("card_id"),
            payload_json=payload_json,
            processing_status=processing_status,
        )
        self.db.add(rec)
        self.db.flush()
        return rec

    def get_event_by_seq(self, session_id: str, seq: int) -> EventRecord | None:
        stmt = select(EventRecord).where(
            EventRecord.session_id == session_id,
            EventRecord.seq == seq,
        )
        return self.db.execute(stmt).scalar_one_or_none()

    def list_history_events(self, session_id: str, before_seq: int) -> list[EventRecord]:
        stmt = (
            select(EventRecord)
            .where(
                EventRecord.session_id == session_id,
                EventRecord.seq < before_seq,
                EventRecord.processing_status == "PROCESSED",
            )
            .order_by(EventRecord.seq.asc())
        )
        return list(self.db.execute(stmt).scalars().all())

    def save_ruleset(
        self,
        session_id: str,
        source_seq: int,
        version: str,
        original_json: dict[str, Any],
        compiled_json: dict[str, Any] | None,
        compilation_status: str,
        error_detail: str | None = None,
    ) -> RulesetRecord:
        rec = RulesetRecord(
            session_id=session_id,
            source_seq=source_seq,
            version=version,
            original_json=original_json,
            compiled_json=compiled_json,
            compilation_status=compilation_status,
            error_detail=error_detail,
        )
        self.db.add(rec)
        self.db.flush()
        return rec

    def get_ruleset_by_id(self, ruleset_id: int) -> RulesetRecord | None:
        stmt = select(RulesetRecord).where(RulesetRecord.id == ruleset_id)
        return self.db.execute(stmt).scalar_one_or_none()

    def get_hold(self, session_id: str, source_seq: int, for_update: bool = False) -> HoldRecord | None:
        stmt = select(HoldRecord).where(
            HoldRecord.session_id == session_id,
            HoldRecord.source_seq == source_seq,
        )
        if for_update and is_postgres(self.db):
            stmt = stmt.with_for_update()
        return self.db.execute(stmt).scalar_one_or_none()

    def create_hold(
        self,
        session_id: str,
        source_seq: int,
        source_account_id: str,
        receiving_account_id: str | None,
        amount: int,
        hold_date: date,
        hold_hour: int,
    ) -> HoldRecord:
        rec = HoldRecord(
            session_id=session_id,
            source_seq=source_seq,
            source_account_id=source_account_id,
            receiving_account_id=receiving_account_id,
            amount=amount,
            dhaka_date=hold_date,
            dhaka_hour=hold_hour,
            status="OPEN",
        )
        self.db.add(rec)
        self.db.flush()
        return rec

    def get_or_create_hourly_usage(
        self, session_id: str, hold_date: date, hold_hour: int, for_update: bool = False
    ) -> HourlyHoldUsage:
        stmt = select(HourlyHoldUsage).where(
            HourlyHoldUsage.session_id == session_id,
            HourlyHoldUsage.dhaka_date == hold_date,
            HourlyHoldUsage.dhaka_hour == hold_hour,
        )
        if for_update and is_postgres(self.db):
            stmt = stmt.with_for_update()
        rec = self.db.execute(stmt).scalar_one_or_none()
        if rec is None:
            rec = HourlyHoldUsage(
                session_id=session_id,
                dhaka_date=hold_date,
                dhaka_hour=hold_hour,
                used_capacity=0,
            )
            self.db.add(rec)
            self.db.flush()
        return rec

    def is_confirmed_fraud_counterparty(self, session_id: str, payee_account_id: str) -> bool:
        stmt = select(ConfirmedFraudCounterparty.id).where(
            ConfirmedFraudCounterparty.session_id == session_id,
            ConfirmedFraudCounterparty.payee_account_id == payee_account_id,
        )
        return self.db.execute(stmt).scalar_one_or_none() is not None

    def mark_confirmed_fraud_counterparty(
        self, session_id: str, payee_account_id: str, confirmed_by_seq: int
    ) -> None:
        if not self.is_confirmed_fraud_counterparty(session_id, payee_account_id):
            self.db.add(
                ConfirmedFraudCounterparty(
                    session_id=session_id,
                    payee_account_id=payee_account_id,
                    confirmed_by_seq=confirmed_by_seq,
                )
            )
            self.db.flush()
