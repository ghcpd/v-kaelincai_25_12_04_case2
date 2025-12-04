# Raptor Secondary – Appointment Service v2 (Greenfield)

## 1️⃣ Overview
- **Context:** Greenfield replacement for legacy weather-like service, refocused on **appointment scheduling** with robust idempotency, retries, circuit breaking, and transactional outbox.
- **Goals:** Prevent null/partial data crashes, enforce state machine, provide predictable retries and compensation, and emit structured logs for audit.

## 2️⃣ Capabilities
- **Unified state machine:** `initiated → reserved → confirmed → cancellation_pending → cancelled/failed`.
- **Idempotency keys:** Prevent duplicate creates; deterministic responses.
- **Retries + backoff:** External reserve calls retried with exponential backoff.
- **Circuit breaker + timeouts:** Opens after threshold failures; propagates timeout errors.
- **Saga/outbox:** Events enqueued for downstream dispatch; compensation on failure.
- **Structured logging:** JSON logs with `request_id`, `appointment_id`, and masked sensitive fields.

## 3️⃣ Architecture (ASCII)
```
+-----------+      +------------------+      +-----------------+
|  Client   | ---> |  AppointmentSvc  | ---> |  External Cal   |
+-----------+      | (idempotency,    |      |  Mock Adapter   |
                    |  state machine,  |<--+  +-----------------+
                    |  retries, CB,    |   |
                    |  outbox)         |   |  +-----------------+
                    +------------------+   +--| Outbox Dispatcher|
                              |                +-----------------+
                              v
                       +-------------+
                       | In-Mem Repo |
                       +-------------+
```

## 4️⃣ Core Schemas
**AppointmentRequest (JSON)**
```json
{
  "idempotency_key": "idem-123",  // 1..64 chars
  "customer_id": "cust-42",       // 1..64 chars
  "slot_start": "2025-12-05T10:00:00Z",
  "duration_minutes": 30,          // 1..480
  "notes": "optional",            // <=1024 chars
  "metadata": { "tags": ["vip"] }
}
```
**Appointment (internal)**
- `id: uuid`
- `state: initiated|reserved|confirmed|cancellation_pending|cancelled|failed`
- `version: int` (optimistic concurrency-like)
- `attempts: int`
- `created_at/updated_at: UTC`

**OutboxEvent**
- `id, appointment_id, type (appointment.created|confirmed|cancelled|failed), payload, status (pending|sent|failed)`

## 5️⃣ State Machine
| From                | Allowed To                                    |
|---------------------|-----------------------------------------------|
| initiated           | reserved, failed                              |
| reserved            | confirmed, cancellation_pending, failed       |
| confirmed           | cancellation_pending                          |
| cancellation_pending| cancelled, failed                             |
| cancelled/failed    | (terminal)                                    |

## 6️⃣ Key Files
- `src/service.py` — orchestration, retries, idempotency, circuit breaker, saga/outbox
- `src/state.py` — state machine constants
- `src/models.py` — Pydantic schemas
- `src/idempotency.py` — in-memory idempotency store
- `src/outbox.py` — in-memory transactional outbox
- `mocks/api/v2/mock_external_api.py` — mock external calendar behaviors
- `tests/test_post_change.py` — ≥6 integration tests across risk areas
- `tests/conftest.py` — metrics + `results/results_post.json`

## 7️⃣ How to Run
```bash
# Setup (Unix)
./setup.sh

# Setup (Windows PowerShell)
./setup.ps1

# Run tests
./run_tests.sh        # or run_tests.ps1

# One-click pre/post compare (Unix)
./Shared/run_all.sh   # runs issue_project and raptor-secondary
```
Artifacts:
- `results/results_post.json` — pass/fail + p50/p95 durations
- `logs/log_post.txt` — structured logs

## 8️⃣ Observability
- Logs in JSON: `{level, message, logger, request_id, appointment_id, idempotency_key, attempt, error, reason}`
- Metrics: p50/p95 test durations from pytest hook
- Events: Outbox status (pending→sent/failed)

## 9️⃣ Backfill & Migration (summary)
- **Shadow read:** Route read-only traffic to v2 alongside v1; compare responses (see `Shared/compare_report.md`).
- **Backfill:** Export open appointments from v1; import into v2 repository with `state=confirmed` or appropriate transitional state.
- **Cutover:** Enable idempotency keys at the edge; dual-write for a window; monitor logs/outbox for anomalies.
- **Rollback:** Keep v1 hot; disable v2 writes via feature flag if error budget exceeded.

## 🔟 Limitations & Next Steps
- In-memory stores only (swap to DB/queue for production)
- Simple mock external; integrate real provider SDK
- API served via FastAPI (`src/api.py`) not covered by tests
- Add persistence, observability pipelines, and SLA dashboards
