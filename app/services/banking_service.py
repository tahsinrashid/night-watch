from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.constants import MONEY_IN_TYPES
from app.core.errors import UnknownAccountError
from app.core.timestamps import dhaka_date, dhaka_hour
from app.db.models import ConfirmedFraudCounterparty, NightSession
from app.db.repositories import SessionRepository
from app.features.calculator import FactCalculator
from app.features.history import HistoricalEvent
from app.rule_engine.evaluator import evaluate_ruleset
from app.schemas.events import ParsedEvent, TransferEvent
from app.services.response_service import (
    build_money_in_response,
    build_pre_rule_decline_response,
    build_rule_money_response,
)
from app.services.session_service import load_active_ruleset


def handle_money_event(
    db: Session,
    night_session: NightSession,
    event: ParsedEvent,
    raw_payload: dict[str, Any],
    req_hash: str,
) -> tuple[int, dict[str, Any]]:
    """Execute the exact 7-step banking decision pipeline (Problem Statement §10.2)."""
    repo = SessionRepository(db)
    account_id: str = event.account_id  # type: ignore[attr-defined]
    amount: int = event.amount  # type: ignore[attr-defined]

    is_internal = isinstance(event, TransferEvent) and event.rail == "INTERNAL"
    receiver_id = event.counterparty.account_id if is_internal else None

    # Lock accounts in deterministic order to avoid deadlocks on concurrent INTERNAL transfers
    if receiver_id is not None and receiver_id != account_id:
        first_id, second_id = sorted((account_id, receiver_id))
        first_acc = repo.get_account(event.session_id, first_id, for_update=True)
        second_acc = repo.get_account(event.session_id, second_id, for_update=True)
        src_account = first_acc if first_id == account_id else second_acc
        dst_account = second_acc if first_id == account_id else first_acc
    else:
        src_account = repo.get_account(event.session_id, account_id, for_update=True)
        dst_account = src_account if receiver_id == account_id else None

    if src_account is None:
        raise UnknownAccountError(f"Unknown account: {account_id}")
    if is_internal and dst_account is None:
        raise UnknownAccountError(f"Unknown internal receiving account: {receiver_id}")

    # Step 1: Money coming in (SALARY_CREDIT, REMITTANCE_IN)
    # Credited even if account is frozen; no fraud rules evaluated.
    if event.type in MONEY_IN_TYPES:
        src_account.available_balance += amount
        repo.save_event(
            session_id=event.session_id,
            seq=event.seq,
            event_type=event.type,
            event_ts=event.ts,
            received_ts=event.received_at,
            payload_json=raw_payload,
            processing_status="PROCESSED",
        )
        resp_body = build_money_in_response(
            event_type=event.type,
            amount=amount,
            account_id=account_id,
            balance_after=src_account.available_balance,
        )
        repo.save_response(event.session_id, event.seq, 200, resp_body, req_hash)
        return 200, resp_body

    # Step 2: Frozen account check
    if src_account.is_frozen:
        repo.save_event(
            session_id=event.session_id,
            seq=event.seq,
            event_type=event.type,
            event_ts=event.ts,
            received_ts=event.received_at,
            payload_json=raw_payload,
            processing_status="PROCESSED",
        )
        resp_body = build_pre_rule_decline_response(
            reason_code="ACCOUNT_FROZEN",
            account_id=account_id,
            amount=amount,
            balance_after=src_account.available_balance,
        )
        repo.save_response(event.session_id, event.seq, 200, resp_body, req_hash)
        return 200, resp_body

    # Step 3: Available funds check
    if src_account.available_balance < amount:
        repo.save_event(
            session_id=event.session_id,
            seq=event.seq,
            event_type=event.type,
            event_ts=event.ts,
            received_ts=event.received_at,
            payload_json=raw_payload,
            processing_status="PROCESSED",
        )
        resp_body = build_pre_rule_decline_response(
            reason_code="INSUFFICIENT_FUNDS",
            account_id=account_id,
            amount=amount,
            balance_after=src_account.available_balance,
        )
        repo.save_response(event.session_id, event.seq, 200, resp_body, req_hash)
        return 200, resp_body

    # Step 4: Rule engine
    ruleset = load_active_ruleset(db, night_session)
    history_rows = repo.list_history_events(event.session_id, before_seq=event.seq)
    history = [
        HistoricalEvent.from_record(
            seq=row.seq,
            event_type=row.event_type,
            ts=row.event_ts,
            payload=row.payload_json,
        )
        for row in history_rows
    ]

    confirmed_fraud_payees = set(
        db.execute(
            select(ConfirmedFraudCounterparty.payee_account_id).where(
                ConfirmedFraudCounterparty.session_id == event.session_id
            )
        )
        .scalars()
        .all()
    )

    calculator = FactCalculator(
        current_payload=raw_payload,
        current_ts=event.ts,
        available_balance=src_account.available_balance,
        confirmed_fraud_payees=confirmed_fraud_payees,
        history=history,
    )
    eval_result = evaluate_ruleset(ruleset, calculator)

    decision = eval_result.decision
    reason_codes = list(eval_result.reason_codes)
    matched_rules = list(eval_result.matched_rules)
    actions: list[dict[str, str]] = []

    # Step 5: Hold capacity (per Dhaka calendar date + hour)
    event_date = dhaka_date(event.ts)
    event_hour = dhaka_hour(event.ts)
    if decision == "HOLD":
        usage = repo.get_or_create_hourly_usage(
            event.session_id, event_date, event_hour, for_update=True
        )
        if usage.used_capacity >= night_session.hold_capacity_per_hour:
            decision = "APPROVE"
            reason_codes = ["HOLD_CAPACITY_EXCEEDED"]
            # matched_rules does NOT change; capacity is NOT consumed
        else:
            usage.used_capacity += 1

    # Step 6: Freeze action
    if decision == "DECLINE" and eval_result.should_freeze:
        src_account.is_frozen = True
        actions = [{"type": "FREEZE", "account_id": account_id}]

    # Step 7: Apply money effect and store
    if decision == "APPROVE":
        src_account.available_balance -= amount
        if is_internal and dst_account is not None:
            dst_account.available_balance += amount
    elif decision == "HOLD":
        src_account.available_balance -= amount
        repo.create_hold(
            session_id=event.session_id,
            source_seq=event.seq,
            source_account_id=account_id,
            receiving_account_id=receiver_id if is_internal else None,
            amount=amount,
            hold_date=event_date,
            hold_hour=event_hour,
        )
    # DECLINE: no balance change

    repo.save_event(
        session_id=event.session_id,
        seq=event.seq,
        event_type=event.type,
        event_ts=event.ts,
        received_ts=event.received_at,
        payload_json=raw_payload,
        processing_status="PROCESSED",
    )
    resp_body = build_rule_money_response(
        decision=decision,
        reason_codes=reason_codes,
        matched_rules=matched_rules,
        actions=actions,
        balance_after=src_account.available_balance,
        facts=eval_result.facts,
    )
    repo.save_response(event.session_id, event.seq, 200, resp_body, req_hash)
    return 200, resp_body
