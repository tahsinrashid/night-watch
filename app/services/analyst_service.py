from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.db.repositories import SessionRepository
from app.schemas.events import AnalystVerdictEvent
from app.services.response_service import build_ack_response


def handle_analyst_verdict(
    db: Session,
    event: AnalystVerdictEvent,
    raw_payload: dict[str, Any],
    req_hash: str,
) -> tuple[int, dict[str, Any]]:
    """Apply analyst verdict effects per Problem Statement Section 10.4.

    - If ref_seq has an OPEN hold:
      - FRAUD -> release reserved amount back to sender, mark hold RELEASED.
      - LEGIT -> mark hold CAPTURED, and credit receiving account if INTERNAL transfer.
    - If verdict is FRAUD and referenced event is a TRANSFER (regardless of its decision),
      confirm counterparty.account_id as fraudster for the rest of the night.
    - Repeated verdicts or non-HOLD/missing ref_seq have no money effect.
    """
    repo = SessionRepository(db)

    hold = repo.get_hold(event.session_id, event.ref_seq, for_update=True)
    if hold is not None and hold.status == "OPEN":
        if event.verdict == "FRAUD":
            sender = repo.get_account(event.session_id, hold.source_account_id, for_update=True)
            if sender is not None:
                sender.available_balance += hold.amount
            hold.status = "RELEASED"
        elif event.verdict == "LEGIT":
            hold.status = "CAPTURED"
            if hold.receiving_account_id is not None:
                receiver = repo.get_account(event.session_id, hold.receiving_account_id, for_update=True)
                if receiver is not None:
                    receiver.available_balance += hold.amount

    # Confirm fraud counterparty on ANY TRANSFER with FRAUD verdict
    if event.verdict == "FRAUD":
        ref_event = repo.get_event_by_seq(event.session_id, event.ref_seq)
        if (
            ref_event is not None
            and ref_event.processing_status == "PROCESSED"
            and ref_event.event_type == "TRANSFER"
            and ref_event.counterparty_account_id
        ):
            repo.mark_confirmed_fraud_counterparty(
                session_id=event.session_id,
                payee_account_id=ref_event.counterparty_account_id,
                confirmed_by_seq=event.seq,
            )

    repo.save_event(
        session_id=event.session_id,
        seq=event.seq,
        event_type=event.type,
        event_ts=event.ts,
        received_ts=event.received_at,
        payload_json=raw_payload,
        processing_status="PROCESSED",
    )
    resp_body = build_ack_response()
    repo.save_response(event.session_id, event.seq, 200, resp_body, req_hash)
    return 200, resp_body
