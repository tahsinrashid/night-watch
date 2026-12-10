from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from typing import Any

from app.core.constants import MONEY_EVENT_TYPES
from app.core.errors import (
    NightWatchError,
    PayloadMismatchError,
    StaleSeqError,
    UnknownAccountError,
    UnknownSessionError,
)
from app.core.serialization import payload_hash
from app.db.database import session_scope
from app.db.repositories import SessionRepository
from app.schemas.events import ParsedEvent, SessionStartEvent, TransferEvent, validate_event_payload
from app.services.event_service import process_in_sequence_event


@dataclass
class BufferedEntry:
    seq: int
    event: ParsedEvent
    raw_payload: dict[str, Any]
    req_hash: str
    future: asyncio.Future[tuple[int, dict[str, Any]]]


@dataclass
class SessionCoordinatorState:
    condition: asyncio.Condition = field(default_factory=asyncio.Condition)
    buffer: dict[int, BufferedEntry] = field(default_factory=dict)
    gap_start_seq: int | None = None
    gap_deadline: float | None = None


class SequencingCoordinator:
    """Coordinates per-session event ordering, out-of-order buffering, gap timeouts, and idempotency.

    Never holds a database transaction open while waiting on gap timeouts.
    Each session_id has its own isolated asyncio.Condition and buffer.
    """

    def __init__(self) -> None:
        self._sessions: dict[str, SessionCoordinatorState] = {}

    def _get_state(self, session_id: str) -> SessionCoordinatorState:
        state = self._sessions.get(session_id)
        if state is None:
            state = SessionCoordinatorState()
            self._sessions[session_id] = state
        return state

    def reset(self) -> None:
        """Clear in-memory coordinator state (used between isolated test runs)."""
        self._sessions.clear()

    async def handle_event(self, raw_payload: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        # 1. Strict schema validation (400 errors never touch sequence state!)
        event = validate_event_payload(raw_payload)
        req_hash = payload_hash(raw_payload)

        # 2. Pre-validate session and account existence (400 errors never touch sequence state!)
        gap_timeout_ms = self._validate_session_and_accounts(event)

        state = self._get_state(event.session_id)
        loop = asyncio.get_running_loop()

        async with state.condition:
            # 3. Check already-processed response in DB (duplicate vs PAYLOAD_MISMATCH)
            existing = self._lookup_existing_response(event.session_id, event.seq)
            if existing is not None:
                stored_status, stored_body, stored_hash = existing
                if stored_hash != req_hash:
                    raise PayloadMismatchError(f"Payload mismatch for seq={event.seq}")
                return stored_status, stored_body

            # 4. Check currently buffered out-of-order entries
            if event.seq in state.buffer:
                buffered = state.buffer[event.seq]
                if buffered.req_hash != req_hash:
                    raise PayloadMismatchError(f"Payload mismatch for buffered seq={event.seq}")
                waiter = buffered.future
            else:
                waiter = None

            if waiter is None:
                # 5. Check current expected_seq from DB
                expected_seq = self._get_expected_seq(event.session_id, is_start=isinstance(event, SessionStartEvent))

                if event.seq < expected_seq:
                    raise StaleSeqError(f"Stale seq={event.seq}, expected_seq={expected_seq}")

                if event.seq == expected_seq:
                    # Process immediately in DB transaction, then drain contiguous buffered events
                    result = self._process_single(event, raw_payload, req_hash)
                    self._drain_buffered_locked(state, event.session_id, gap_timeout_ms)
                    state.condition.notify_all()
                    return result

                # Out-of-order: seq > expected_seq -> buffer and wait
                future: asyncio.Future[tuple[int, dict[str, Any]]] = loop.create_future()
                state.buffer[event.seq] = BufferedEntry(
                    seq=event.seq,
                    event=event,
                    raw_payload=raw_payload,
                    req_hash=req_hash,
                    future=future,
                )
                now = time.monotonic()
                if state.gap_start_seq != expected_seq or state.gap_deadline is None:
                    state.gap_start_seq = expected_seq
                    state.gap_deadline = now + (gap_timeout_ms / 1000.0)
                waiter = future

            # Wait loop (releases state.condition lock while awaiting; NO DB transaction held!)
            while not waiter.done():
                expected_seq = self._get_expected_seq(event.session_id, is_start=False)
                now = time.monotonic()

                if state.gap_start_seq != expected_seq or state.gap_deadline is None:
                    state.gap_start_seq = expected_seq
                    state.gap_deadline = now + (gap_timeout_ms / 1000.0)

                remaining = state.gap_deadline - now
                if remaining <= 0:
                    # Gap timeout expired -> give up missing slot(s) up to smallest buffered seq
                    self._advance_past_gap_and_drain_locked(state, event.session_id, gap_timeout_ms)
                    state.condition.notify_all()
                    continue

                try:
                    await asyncio.wait_for(state.condition.wait(), timeout=remaining)
                except asyncio.TimeoutError:
                    # Re-check on next loop iteration
                    pass

            return waiter.result()

    def _validate_session_and_accounts(self, event: ParsedEvent) -> int:
        if isinstance(event, SessionStartEvent):
            return event.config.gap_timeout_ms

        with session_scope() as db:
            repo = SessionRepository(db)
            night_session = repo.get_session(event.session_id)
            if night_session is None:
                raise UnknownSessionError(f"Unknown session: {event.session_id}")

            if event.type in MONEY_EVENT_TYPES:
                account_id: str = event.account_id  # type: ignore[attr-defined]
                if not repo.account_exists(event.session_id, account_id):
                    raise UnknownAccountError(f"Unknown account: {account_id}")
                if isinstance(event, TransferEvent) and event.rail == "INTERNAL":
                    cp_id = event.counterparty.account_id
                    if not repo.account_exists(event.session_id, cp_id):
                        raise UnknownAccountError(f"Unknown internal receiving account: {cp_id}")

            return night_session.gap_timeout_ms

    def _lookup_existing_response(
        self, session_id: str, seq: int
    ) -> tuple[int, dict[str, Any], str] | None:
        with session_scope() as db:
            repo = SessionRepository(db)
            rec = repo.get_response(session_id, seq)
            if rec is None:
                return None
            return rec.http_status, rec.response_json, rec.payload_hash

    def _get_expected_seq(self, session_id: str, is_start: bool) -> int:
        if is_start:
            return 1
        with session_scope() as db:
            repo = SessionRepository(db)
            night_session = repo.get_session(session_id)
            if night_session is None:
                raise UnknownSessionError(f"Unknown session: {session_id}")
            return night_session.expected_seq

    def _process_single(
        self, event: ParsedEvent, raw_payload: dict[str, Any], req_hash: str
    ) -> tuple[int, dict[str, Any]]:
        with session_scope() as db:
            return process_in_sequence_event(db, event, raw_payload, req_hash)

    def _drain_buffered_locked(
        self, state: SessionCoordinatorState, session_id: str, gap_timeout_ms: int
    ) -> None:
        """Process all contiguous buffered events starting at current expected_seq."""
        while True:
            expected_seq = self._get_expected_seq(session_id, is_start=False)
            entry = state.buffer.pop(expected_seq, None)
            if entry is None:
                break
            try:
                res = self._process_single(entry.event, entry.raw_payload, entry.req_hash)
                if not entry.future.done():
                    entry.future.set_result(res)
            except Exception as exc:
                if not entry.future.done():
                    entry.future.set_exception(exc)

        # Reset gap timer for any remaining buffered events
        if state.buffer:
            new_expected = self._get_expected_seq(session_id, is_start=False)
            state.gap_start_seq = new_expected
            state.gap_deadline = time.monotonic() + (gap_timeout_ms / 1000.0)
        else:
            state.gap_start_seq = None
            state.gap_deadline = None

    def _advance_past_gap_and_drain_locked(
        self, state: SessionCoordinatorState, session_id: str, gap_timeout_ms: int
    ) -> None:
        """Advance expected_seq to the smallest buffered seq, then drain contiguous events."""
        if not state.buffer:
            state.gap_start_seq = None
            state.gap_deadline = None
            return
        next_available = min(state.buffer.keys())
        with session_scope() as db:
            repo = SessionRepository(db)
            night_session = repo.get_session(session_id, for_update=True)
            if night_session is not None and next_available > night_session.expected_seq:
                night_session.expected_seq = next_available

        self._drain_buffered_locked(state, session_id, gap_timeout_ms)


coordinator = SequencingCoordinator()
