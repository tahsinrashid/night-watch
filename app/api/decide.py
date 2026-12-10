from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from app.core.serialization import parse_json_object
from app.services.sequencing_service import coordinator

router = APIRouter()


@router.post("/decide")
async def decide(request: Request) -> JSONResponse:
    """Receive one banking event JSON object and return the synchronous decision or error."""
    raw_body = await request.body()
    payload = parse_json_object(raw_body)
    status_code, body = await coordinator.handle_event(payload)
    return JSONResponse(status_code=status_code, content=body)
