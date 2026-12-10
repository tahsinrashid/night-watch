# NIGHT WATCH

Real-time banking fraud rule engine built for **RUET CSE Fest 2K27 — BYTE CITY AI Hackathon (Mission 01)**.

## Problem Overview

Night Watch receives live streams of simulated banking events across isolated micro-nights (`session_id`) over HTTP. For every event, the service must:

1. Validate the payload strictly against the official event schemas and error codes.
2. Restore per-session event order (`seq = 1..N`), handling out-of-order deliveries within `gap_timeout_ms` (1500 ms), dropped events, late copies (`STALE_SEQ`), and duplicates (`PAYLOAD_MISMATCH` vs idempotent replay).
3. Deterministically compile natural-English fraud rules into an executable AST with zero external AI API dependencies.
4. Compute all 8 official built-in facts and 49 historical features over Bangladesh Standard Time (`UTC+06:00`) event timestamps (`ts`).
5. Enforce exact integer-Taka banking mechanics: opening balances, money-in credits, frozen accounts, available balance checks, hourly Dhaka analyst hold capacity, hold reservations, internal transfer credits, and analyst verdicts.

## Architecture Overview

The service uses a layered architecture:

- **API Layer (`app/api/`, `app/main.py`)**: FastAPI routing (`GET /health`, `POST /decide`), raw JSON object parsing, and global JSON exception handling.
- **Validation Layer (`app/schemas/`)**: Strict Pydantic 2.x models distinguishing JSON strings, integers, booleans, and nulls across all 15 event types while ignoring unknown extra fields.
- **Sequencing Layer (`app/services/sequencing_service.py`)**: Per-session async coordinator (`asyncio.Condition` + buffered pending entries) that resolves out-of-order waves, enforces `gap_timeout_ms` without holding open database transactions, drains contiguous buffered events, and serves idempotent responses from `event_responses`.
- **Rule Compiler & Evaluator (`app/rule_engine/`)**: Deterministic recursive-descent parser translating natural English into typed AST nodes (`all`, `any`, `not`, leaf comparisons), enforcing strict JSON operator semantics, priority + `id` tie-breaking, `stop` flags, and `422 COMPILATION_FAILED` handling.
- **Fact & Feature Engine (`app/features/`)**: Explicit registry of all 49 official historical features (`f.*`), all 8 built-in facts, and all 35 `event.*` fields using `ts` (never `received_at`).
- **Banking & Analyst Services (`app/services/banking_service.py`, `app/services/analyst_service.py`)**: Exact 7-step decision pipeline, `SELECT ... FOR UPDATE` row locking on PostgreSQL, integer-Taka ledger, hourly hold capacity, freezes, and confirmed fraud counterparty tracking.
- **Persistence Layer (`app/db/`, `migrations/`)**: Normalized SQLAlchemy 2.x ORM models and Alembic migrations scoped by `session_id`.

## Technology Stack

- Python 3.12+ (tested on Python 3.11/3.12)
- FastAPI & Uvicorn
- PostgreSQL & SQLAlchemy 2.x (`psycopg` v3)
- Pydantic 2.x & pydantic-settings
- Alembic
- Pytest, pytest-asyncio & HTTPX

## Folder Structure

```text
night-watch/
├── app/
│   ├── main.py
│   ├── config.py
│   ├── api/            # /health and /decide routers
│   ├── core/           # constants, error classes, Dhaka timestamps, serialization
│   ├── schemas/        # strict Pydantic models for all 15 events & responses
│   ├── db/             # SQLAlchemy engine, ORM models, repositories
│   ├── services/       # sequencing, event dispatch, session, banking, analyst, response
│   ├── rule_engine/    # lexer, grammar, parser, aliases, outcomes, compiler, operators, evaluator
│   ├── features/       # 49-feature registry, event fields, built-ins, history, calculator
│   └── utils/          # type-preserving canonical JSON hashing
├── migrations/         # Alembic migration scripts
├── tests/              # unit, integration, concurrency, isolation, and Night 0 replay tests
├── fixtures/           # Night_Watch_Night_0.json
├── .env.example
├── alembic.ini
├── Dockerfile
├── docker-compose.yml
├── pytest.ini
├── render.yaml
├── requirements.txt
├── start.sh
├── GIT_COMMIT_PLAN.md
└── README.md
```

## Local Setup

### 1. Create a virtual environment and install dependencies

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure environment variables

Copy `.env.example` to `.env` and set your PostgreSQL connection string:

```bash
cp .env.example .env
```

Required / supported environment variables:

| Variable | Description | Default |
|---|---|---|
| `DATABASE_URL` | PostgreSQL connection URL (`postgresql+psycopg://...` or `postgres://...`) | `postgresql+psycopg://postgres:postgres@localhost:5432/night_watch` |
| `PORT` | HTTP server port (set automatically on Render/Railway/Fly) | `8000` |
| `HOST` | Bind host | `0.0.0.0` |
| `ENVIRONMENT` | Runtime environment (`development` / `production`) | `development` |
| `LOG_LEVEL` | Logging level (`INFO`, `DEBUG`, `WARNING`) | `INFO` |
| `DB_POOL_SIZE` | SQLAlchemy connection pool size | `20` |
| `DB_MAX_OVERFLOW` | SQLAlchemy pool overflow | `20` |

### 3. Start PostgreSQL and run migrations

Using Docker Compose:

```bash
docker compose up -d db
alembic upgrade head
```

Or with a local PostgreSQL instance:

```bash
createdb night_watch
alembic upgrade head
```

### 4. Run the API locally

```bash
./start.sh
```

Or directly with Uvicorn:

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1
```

> **Worker constraint**: Run with `--workers 1`. A single async Uvicorn worker handles concurrent sessions and burst waves concurrently via `asyncio` while keeping the per-session out-of-order buffer coherent in memory alongside PostgreSQL transactional persistence.

### 5. Run the test suite

```bash
pytest
```

## API Documentation

### `GET /health`

Response (`200 OK`):

```json
{"status": "ok"}
```

### `POST /decide`

Accepts any of the 15 official event types as a single JSON object.

Example request (`TRANSFER`):

```json
{
  "session_id": "S-014",
  "seq": 6,
  "type": "TRANSFER",
  "ts": "2026-12-10T23:20:00+06:00",
  "received_at": "2026-12-10T23:20:03+06:00",
  "customer": {
    "id": "C-113",
    "segment": "SALARIED",
    "age_band": "26-35",
    "account_age_days": 1460,
    "last_active_days": 1,
    "avg_monthly_out": 30000,
    "home_geo": "Rajshahi"
  },
  "account_id": "A-113",
  "amount": 15000,
  "rail": "NPSB",
  "device_id": "D-ff02",
  "geo": "Dhaka",
  "counterparty": {
    "account_id": "X-771",
    "bank": "Eastern Bank",
    "name": "Rakib Traders",
    "first_seen": null
  },
  "memo": "invest bonus"
}
```

Example response (`200 OK`):

```json
{
  "decision": "HOLD",
  "reason_codes": ["ACCOUNT_TAKEOVER"],
  "matched_rules": ["R-ATO-03"],
  "actions": [],
  "balance_after": 65000,
  "facts": {
    "f.mins_since_sim_swap": 15,
    "counterparty.is_new": true,
    "f.out_count_10m": 0,
    "f.failed_logins_45m": 2
  },
  "explanation": "HOLD by R-ATO-03 (ACCOUNT_TAKEOVER); facts: f.mins_since_sim_swap=15, counterparty.is_new=true, f.out_count_10m=0, f.failed_logins_45m=2."
}
```

Non-money events return:

```json
{"decision": "ACK", "reason_codes": ["NONE"], "matched_rules": [], "actions": []}
```

## Error Responses

| HTTP | Error Code | Condition |
|---|---|---|
| 400 | `MALFORMED_JSON` | Body is not valid JSON or not a JSON object |
| 400 | `MISSING_FIELD` | A required field is absent or `null` |
| 400 | `INVALID_FIELD` | Wrong JSON type or invalid value/enum/timestamp |
| 400 | `UNKNOWN_TYPE` | `type` is not one of the 15 official event types |
| 400 | `UNKNOWN_SESSION` | `session_id` has had no `SESSION_START` |
| 400 | `UNKNOWN_ACCOUNT` | `account_id` or `INTERNAL` `counterparty.account_id` is not in `config.accounts` |
| 409 | `PAYLOAD_MISMATCH` | Same `(session_id, seq)` arrived with a different payload |
| 409 | `STALE_SEQ` | Event arrived after the night moved past its `seq` |
| 422 | `COMPILATION_FAILED` | English ruleset in `SESSION_START` or `RULES_UPDATE` could not be compiled |

## Deployment

### Render (`render.yaml`)

1. Push this repository to GitHub.
2. Create a new Blueprint on Render pointing to the repository (`render.yaml` provisions the web service and PostgreSQL database automatically).
3. Render executes `pip install -r requirements.txt` and `./start.sh`, which runs `alembic upgrade head` and starts Uvicorn on `$PORT`.

### Docker

```bash
docker build -t night-watch .
docker run -p 8000:8000 -e DATABASE_URL=postgresql+psycopg://user:pass@host:5432/night_watch night-watch
```

## Known Limitations

- **Single-worker deployment**: The out-of-order request waiter (`SequencingCoordinator`) uses in-process `asyncio.Condition` per `session_id` while persisting all state in PostgreSQL; deploy with `--workers 1` as configured in `start.sh`.
- **Natural-English rule phrasing**: The deterministic rule compiler covers all conventions in `Rule Language §1.7` and all keywords in `Rule Language §2`, but highly unusual phrasing outside the published conventions should be tested and extended in `app/rule_engine/aliases.py` and `app/rule_engine/parser.py`.
- **Test database backend**: The automated Pytest suite runs against isolated SQLite databases per test; verify `alembic upgrade head` and concurrent load against your target PostgreSQL instance before final submission.

## AI Tools Used

- **Claude** (AI coding assistant) — used for architecture design, implementation, and test generation.
- **Open-source libraries**: FastAPI, Uvicorn, SQLAlchemy, Pydantic, Alembic, psycopg, Pytest, HTTPX.
