# Compare Report – Legacy vs Greenfield (Raptor Secondary)

## 3.1 Clarifications & Assumptions
**Missing data / assumptions:**
1. Legacy domain is weather forecasting; mission focuses on **appointment scheduling** → assuming a pivot to appointment domain with similar reliability concerns.
2. No production DB/schema/log samples provided → inferred behavior from `issue_project` code/tests.
3. External dependencies (calendars/notifications) unspecified → mocked via `mocks/api/v2/mock_external_api.py`.
4. SLAs/SLOs undefined → assume p95 < 1s for core flows under in-memory perf.
5. Idempotency strategy at API gateway not provided → implemented at service layer.

**Collection checklist:**
- Code & tests ✅ (`issue_project` scanned)
- Logs ❌ (none provided; generated post-change)
- Traffic samples ❌
- DB snapshots ❌
- Runbook/monitoring ❌
- Error budgets/SLOs ❌

## 3.2 Background Reconstruction (Legacy)
- **Business context (inferred):** Weather API delivering forecasts per city/day.
- **Core flow:** API → `WeatherService.get_forecast` → mock `WeatherAPIClient` → `_process_forecast` loops over requested days.
- **Boundaries:** Single service; external dependency is weather data provider.
- **Known issues:** Null temperature handling, array bounds.
- **Uncertainties:** No idempotency, retry, or partial-data strategy documented.

## 3.3 Current-State Scan & Root-Cause Analysis
| Category        | Symptom                                       | Likely Root Cause                                  | Evidence / Needed Evidence |
|-----------------|-----------------------------------------------|----------------------------------------------------|----------------------------|
| Functionality   | 500 for Springfield, partial data discarded   | Null temps unguarded; assumes 7 days always present| Code @ `weather_service.py` lines 54-56; failing test `test_api_springfield_returns_500_error` |
| Reliability     | Crashes on malformed external data            | No defensive checks / graceful degradation         | Tests + logs               |
| Maintainability | Tight coupling, no state machine or contracts | All logic inline; no schemas/idempotency           | Code structure             |
| Performance     | N/A (small)                                   | N/A                                                | Needs prod metrics         |
| Security        | N/A                                           | N/A                                                | Needs threat model         |
| Cost            | N/A                                           | N/A                                                | Needs infra data           |

**High-priority hypothesis chain:**
- If external data has null/partial fields → `_process_forecast` raises `TypeError`/`IndexError` → API returns 500.
- Validation: Run existing unit/integration tests (already failing). Fix path: validate input, clamp range, return partials with warnings.

## 3.4 New System Design (Greenfield)
**Capability boundaries:**
- Appointments microservice with clear API contract; external calendar adapter; transactional outbox for downstream events.

**State machine:** `initiated → reserved → confirmed → cancellation_pending → cancelled/failed`

**Reliability strategies:**
- **Idempotency:** Service-level store keyed by `idempotency_key+operation`.
- **Retries with backoff:** Exponential (base 10ms) up to 3 attempts for reservation.
- **Timeouts:** Reservation calls pass `timeout_seconds`; delays trigger `TimeoutError`.
- **Circuit breaker:** Opens after 2 failures; half-open after 1s; protects external dependency.
- **Saga / Compensation:** On reservation failure → mark `failed`, enqueue `appointment.failed`; on cancel failure → mark `failed`.
- **Outbox:** In-memory queue; dispatcher marks `sent`/`failed`.

**Architecture & Data Flow (ASCII):**
```
Client → API (FastAPI) → AppointmentService
    ├─ IdempotencyStore
    ├─ CircuitBreaker
    ├─ Repo (in-mem)
    ├─ Outbox → Dispatcher → Downstream
    └─ ExternalCalendar (mock)
```

**Interfaces / Schemas:**
- `POST /appointments` accepts `AppointmentRequest` (see README §4).
- `POST /appointments/{id}/cancel` cancels with compensation.
- Validation via Pydantic: lengths, required fields, numerical bounds.

**Migration & Parallel Run:**
- **Read shadowing:** Duplicate reads to v2; compare responses.
- **Backfill:** Export open appointments from v1; import to v2 with `init` state as needed.
- **Dual-write:** Temporarily write to both v1/v2 with idempotency keys.
- **Cutover:** Flip traffic when v2 error budget healthy; monitor circuit breaker openings.
- **Rollback:** Feature flag to disable v2 writes; keep v1 hot.

## 3.5 Testing & Acceptance
**Integration test matrix (≥5):**
| # | Target Issue / Risk                | Preconditions/Data                                   | Steps                                           | Expected Outcome                                  | Observability |
|---|------------------------------------|-------------------------------------------------------|-------------------------------------------------|--------------------------------------------------|---------------|
| 1 | Healthy path                       | `mode=immediate_success`                              | Create appointment                              | State `confirmed`; 2 outbox events                | Logs contain `appointment-initiated/confirmed` |
| 2 | Idempotency                        | Same `idempotency_key` twice                          | Create twice                                    | Same `appointment_id`; no extra outbox events     | Logs show `idempotent-return`                  |
| 3 | Retry + backoff                     | `mode=fail_n_then_success`, `fail_n=2`                | Create                                          | Attempts=3; final state `confirmed`               | Logs show retry errors                         |
| 4 | Timeout → circuit breaking         | `mode=always_timeout`, delay > timeout                | Create ×2                                       | First fails `ReservationFailed`; second `CircuitOpenError` | Logs show `reserve-timeout` + `circuit-open` |
| 5 | Compensation / Saga / outbox       | `mode=always_fail`                                    | Create                                          | State `failed`; outbox event `appointment.failed` | Logs show `appointment-failed`                 |
| 6 | Outbox dispatch (reconciliation)   | Any successful create                                 | Dispatch outbox                                 | Events marked `sent`                              | Outbox status `sent`                           |

**Acceptance criteria (Given-When-Then):**
1. **Idempotency:** Given duplicate `idempotency_key` when creating, then the same `appointment_id` is returned and no duplicate events are enqueued.
2. **Retries:** Given transient failures up to `fail_n < max_attempts`, when creating, then the service retries with backoff and succeeds within attempts.
3. **Timeout/Circuit:** Given sustained timeouts exceeding threshold, when a second create is attempted, then the circuit breaker returns `503/ CircuitOpenError` without hitting the dependency.
4. **Compensation:** Given reservation failures, when create exhausts retries, then the appointment transitions to `failed` and a `appointment.failed` event is enqueued.
5. **Audit:** Given outbox dispatch, when processing, then all pending events move to `sent` (or `failed`), and logs contain request/appointment IDs.

## Lifecycle Mapping & Crash Points
- **init → in-progress (reserved attempts) → success (confirmed) / failure (failed)**
- Crash points:
  - **Uncaught exceptions:** External reservation errors (handled via retries & failure state)
  - **Timeout propagation:** `TimeoutError` triggers circuit breaker; captured in logs
  - **Missing idempotency:** Addressed via `InMemoryIdempotencyStore`

## Structured Logging Schema
```json
{
  "level": "INFO|WARNING|ERROR",
  "message": "appointment-initiated|confirmed|...",
  "logger": "src.service",
  "request_id": "req-...",
  "appointment_id": "uuid",
  "idempotency_key": "optional",
  "attempt": 1,
  "error": "optional",
  "reason": "optional"
}
```
Sensitive fields (notes/metadata) are excluded from logs.

## One-Click Test Fixture
- Command: `./run_tests.sh` (or `run_tests.ps1`)
- Outputs:
  - `results/results_post.json` (pass/fail, p50/p95, per-test durations)
  - `logs/log_post.txt` (structured logs)

## Results (Pre vs Post)
| Metric                | Legacy (issue_project) | Greenfield (raptor-secondary) |
|-----------------------|------------------------|-------------------------------|
| Tests passed/total    | 7/8 (1 fail)           | 6/6 (all pass)                |
| p50 duration (s)      | N/A (not instrumented) | 0.0203                        |
| p95 duration (s)      | N/A                    | 0.0358                        |
| Null handling         | ❌ (crashes)           | ✅ (defensive)                |
| Idempotency           | ❌                     | ✅                            |
| Retries/backoff       | ❌                     | ✅                            |
| Circuit breaker       | ❌                     | ✅                            |
| Outbox/Saga           | ❌                     | ✅                            |

**Artifacts:**
- Pre: `Shared/results/results_pre.json`
- Post: `results/results_post.json` (also copied to `Shared/results` by `run_all.sh`)

## Rollout Guidance
1. Deploy v2 in shadow mode; monitor logs for circuit openings and failures.
2. Introduce idempotency keys at API gateway; enforce on create/cancel.
3. Gradually ramp write traffic (1%, 10%, 50%, 100%); watch error budget (<0.1% failures).
4. Enable outbox dispatcher integration; verify downstream consumers via reconciliation jobs.
5. Keep rollback path (v1) warm; disable v2 writes via feature flag if error budget breached.
