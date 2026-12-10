from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.core.constants import MONEY_EVENT_TYPES
from app.core.errors import UnknownSessionError
from app.db.repositories import SessionRepository
from app.schemas.events import (
    AnalystVerdictEvent,
    ParsedEvent,
    RulesUpdateEvent,
    SessionEndEvent,
    SessionStartEvent,
)
from app.services.analyst_service import handle_analyst_verdict
from app.services.banking_service import handle_money_event
from app.services.response_service import build_ack_response
from app.services.session_service import (
    handle_rules_update,
    handle_session_end,
    handle_session_start,
)


def process_in_sequence_event(
    db: Session,
    event: ParsedEvent,
    raw_payload: dict[str, Any],
    req_hash: str,
) -> tuple[int, dict[str, Any]]:
    """Process one validated event whose sequence turn has arrived, advancing expected_seq."""
    repo = SessionRepository(db)

    if isinstance(event, SessionStartEvent):
        return handle_session_start(db, event, raw_payload, req_hash)

    night_session = repo.get_session(event.session_id, for_update=True)
    if night_session is None:
        raise UnknownSessionError(f"Unknown session: {event.session_id}")

    if isinstance(event, RulesUpdateEvent):
        status, body = handle_rules_update(db, night_session, event, raw_payload, req_hash)
    elif isinstance(event, SessionEndEvent):
        status, body = handle_session_end(db, night_session, event, raw_payload, req_hash)
    elif isinstance(event, AnalystVerdictEvent):
        status, body = handle_analyst_verdict(db, event, raw_payload, req_hash)
    elif event.type in MONEY_EVENT_TYPES:
        status, body = handle_money_event(db, night_session, event, raw_payload, req_hash)
    else:
        # Non-money informational events: LOGIN, SIM_SWAP, DEVICE_CHANGE, PASSWORD_RESET, BENEFICIARY_ADD
        repo.save_event(
            session_id=event.session_id,
            seq=event.seq,
            event_type=event.type,
            event_ts=event.ts,
            received_ts=event.received_at,
            payload_json=raw_payload,
            processing_status="PROCESSED",
        )
        body = build_ack_response()
        repo.save_response(event.session_id, event.seq, 200, body, req_hash)
        status = 200

    # Advance expected_seq past this processed event
    if event.seq >= night_session.expected_seq:
        night_session.expected_seq = event.seq + 1

    return status, body
