from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.core.errors import CompilationFailedError
from app.db.models import NightSession
from app.db.repositories import SessionRepository
from app.rule_engine.ast_nodes import CompiledRuleset
from app.rule_engine.compiler import compile_ruleset
from app.schemas.events import RulesUpdateEvent, SessionEndEvent, SessionStartEvent
from app.services.response_service import build_ack_response


def handle_session_start(
    db: Session,
    event: SessionStartEvent,
    raw_payload: dict[str, Any],
    req_hash: str,
) -> tuple[int, dict[str, Any]]:
    """Create session, accounts, and compile initial ruleset.

    If compilation fails (422):
    - Session and accounts STILL exist with default decision/reason and no compiled rules.
    - Response 422 {"error":"COMPILATION_FAILED"} is stored under seq=1 and expected_seq becomes 2.
    """
    repo = SessionRepository(db)
    cfg = event.config

    night_session = repo.create_session(
        session_id=event.session_id,
        night_start=cfg.night_start,
        night_end=cfg.night_end,
        gap_timeout_ms=cfg.gap_timeout_ms,
        hold_capacity_per_hour=cfg.hold_capacity_per_hour,
        default_decision=cfg.rules.default.decision,
        default_reason=cfg.rules.default.reason,
        expected_seq=2,
    )
    repo.create_accounts(
        event.session_id,
        [acc.model_dump() for acc in cfg.accounts],
    )

    try:
        compiled = compile_ruleset(cfg.rules)
        ruleset_rec = repo.save_ruleset(
            session_id=event.session_id,
            source_seq=event.seq,
            version=cfg.rules.version,
            original_json=cfg.rules.model_dump(),
            compiled_json=compiled.to_dict(),
            compilation_status="COMPILED",
        )
        night_session.active_ruleset_id = ruleset_rec.id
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
    except CompilationFailedError as exc:
        repo.save_ruleset(
            session_id=event.session_id,
            source_seq=event.seq,
            version=cfg.rules.version,
            original_json=cfg.rules.model_dump(),
            compiled_json=None,
            compilation_status="FAILED",
            error_detail=exc.detail,
        )
        repo.save_event(
            session_id=event.session_id,
            seq=event.seq,
            event_type=event.type,
            event_ts=event.ts,
            received_ts=event.received_at,
            payload_json=raw_payload,
            processing_status="COMPILATION_FAILED",
        )
        resp_body = exc.to_response_body()
        repo.save_response(event.session_id, event.seq, 422, resp_body, req_hash)
        return 422, resp_body


def handle_rules_update(
    db: Session,
    night_session: NightSession,
    event: RulesUpdateEvent,
    raw_payload: dict[str, Any],
    req_hash: str,
) -> tuple[int, dict[str, Any]]:
    """Compile replacement ruleset; keep previous active ruleset on 422 failure."""
    repo = SessionRepository(db)
    try:
        compiled = compile_ruleset(event.rules)
        ruleset_rec = repo.save_ruleset(
            session_id=event.session_id,
            source_seq=event.seq,
            version=event.rules.version,
            original_json=event.rules.model_dump(),
            compiled_json=compiled.to_dict(),
            compilation_status="COMPILED",
        )
        night_session.active_ruleset_id = ruleset_rec.id
        night_session.default_decision = event.rules.default.decision
        night_session.default_reason = event.rules.default.reason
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
    except CompilationFailedError as exc:
        repo.save_ruleset(
            session_id=event.session_id,
            source_seq=event.seq,
            version=event.rules.version,
            original_json=event.rules.model_dump(),
            compiled_json=None,
            compilation_status="FAILED",
            error_detail=exc.detail,
        )
        repo.save_event(
            session_id=event.session_id,
            seq=event.seq,
            event_type=event.type,
            event_ts=event.ts,
            received_ts=event.received_at,
            payload_json=raw_payload,
            processing_status="COMPILATION_FAILED",
        )
        resp_body = exc.to_response_body()
        repo.save_response(event.session_id, event.seq, 422, resp_body, req_hash)
        return 422, resp_body


def handle_session_end(
    db: Session,
    night_session: NightSession,
    event: SessionEndEvent,
    raw_payload: dict[str, Any],
    req_hash: str,
) -> tuple[int, dict[str, Any]]:
    repo = SessionRepository(db)
    night_session.status = "ENDED"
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


def load_active_ruleset(db: Session, night_session: NightSession) -> CompiledRuleset:
    """Return the active compiled ruleset, or an empty default-only ruleset if SESSION_START failed."""
    repo = SessionRepository(db)
    if night_session.active_ruleset_id is not None:
        rec = repo.get_ruleset_by_id(night_session.active_ruleset_id)
        if rec is not None and rec.compiled_json is not None:
            return CompiledRuleset.from_dict(rec.compiled_json)
    return CompiledRuleset(
        version="DEFAULT_ONLY",
        default_decision=night_session.default_decision,
        default_reason=night_session.default_reason,
        rules=(),
    )
