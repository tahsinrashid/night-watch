from __future__ import annotations

import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api.decide import router as decide_router
from app.api.health import router as health_router
from app.config import get_settings
from app.core.errors import NightWatchError
from app.db.database import create_all_tables, init_db_engine

logger = logging.getLogger("night_watch")


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None, None]:
    settings = get_settings()
    logging.basicConfig(level=getattr(logging, settings.log_level.upper(), logging.INFO))
    engine = init_db_engine(settings.normalized_database_url)
    create_all_tables(engine)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version="1.0.0",
        lifespan=lifespan,
    )

    @app.exception_handler(NightWatchError)
    async def handle_night_watch_error(_request: Request, exc: NightWatchError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content=exc.to_response_body())

    @app.exception_handler(Exception)
    async def handle_unexpected_error(_request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled exception: %s", exc)
        return JSONResponse(status_code=500, content={"error": "INTERNAL_ERROR"})

    app.include_router(health_router)
    app.include_router(decide_router)
    return app


app = create_app()
