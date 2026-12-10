#!/usr/bin/env bash
set -euo pipefail

# Run database migrations safely before accepting traffic
alembic upgrade head

# Single async Uvicorn worker keeps the per-session sequencing coordinator
# coherent across out-of-order waves while handling concurrent sessions asynchronously.
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --workers 1
