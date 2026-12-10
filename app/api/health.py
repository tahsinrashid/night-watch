from __future__ import annotations

from fastapi import APIRouter

from app.schemas.responses import HealthResponseSchema

router = APIRouter()


@router.get("/health", response_model=HealthResponseSchema, status_code=200)
async def health() -> dict[str, str]:
    """Liveness check with zero database transaction overhead."""
    return {"status": "ok"}
