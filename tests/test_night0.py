from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

FIXTURE_PATH = Path(__file__).resolve().parent.parent / "fixtures" / "Night_Watch_Night_0.json"

GRADED_FIELDS = ("decision", "reason_codes", "matched_rules", "actions", "balance_after", "facts")


def _assert_delivery_matches(seq: int, actual_status: int, actual_body: dict, expected_status: int, expected_body: dict) -> None:
    diffs: list[str] = []
    if actual_status != expected_status:
        diffs.append(f"HTTP status: got {actual_status}, expected {expected_status}")
    for field in GRADED_FIELDS:
        if field in expected_body:
            if field not in actual_body:
                diffs.append(f"Missing field '{field}' (expected {expected_body[field]!r})")
            elif actual_body[field] != expected_body[field]:
                diffs.append(f"Field '{field}': got {actual_body[field]!r}, expected {expected_body[field]!r}")
        elif field in actual_body and actual_body[field] is not None:
            diffs.append(f"Unexpected field '{field}': got {actual_body[field]!r}")

    # Money events must include a non-empty explanation string
    if "balance_after" in expected_body:
        if not isinstance(actual_body.get("explanation"), str) or not actual_body["explanation"].strip():
            diffs.append("Missing or empty 'explanation' on money event")

    assert not diffs, f"Night 0 seq={seq} mismatch:\n" + "\n".join(diffs)


@pytest.mark.asyncio
async def test_night_0_full_replay(client):
    fixture = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    deliveries = fixture["deliveries"]
    waves = fixture.get("waves", [])

    # Index deliveries by seq for OOO wave blocks
    by_seq = {d["event"]["seq"]: d for d in deliveries}

    i = 0
    while i < len(deliveries):
        d = deliveries[i]
        if d.get("wave") == "ooo":
            block_idx = d["block"]
            block_deliveries = []
            while i < len(deliveries) and deliveries[i].get("wave") == "ooo" and deliveries[i].get("block") == block_idx:
                block_deliveries.append(deliveries[i])
                i += 1

            order = waves[block_idx]["order"]
            tasks: dict[int, asyncio.Task] = {}
            for pos, seq in enumerate(order):
                if pos > 0:
                    await asyncio.sleep(0.05)  # simulate <= 100ms stagger
                tasks[seq] = asyncio.create_task(client.post("/decide", json=by_seq[seq]["event"]))

            for seq, task in tasks.items():
                resp = await task
                exp = by_seq[seq]
                _assert_delivery_matches(seq, resp.status_code, resp.json(), exp["status"], exp["body"])
        else:
            resp = await client.post("/decide", json=d["event"])
            _assert_delivery_matches(d["event"]["seq"], resp.status_code, resp.json(), d["status"], d["body"])
            i += 1
