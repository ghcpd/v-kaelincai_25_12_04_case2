1. Clarifications & Missing Data / Assumptions

1.1 Missing data (request):
- Production traffic patterns (QPS, p50/p95 latency, peak windows)
- DB snapshots & schemas (transactions, isolation requirements)
- Downstream SLA for calendar provider (timeouts, retry policies)
- Current idempotency practices and existing request identifiers
- Monitoring/alert thresholds and where logs/metrics are stored
- Authorisation/PII policy (what fields are sensitive)

1.2 Assumptions made for v2 design:
- Appointments described by user_id, ISO8601 datetime, duration_minutes, optional notes
- System must be horizontally scalable and cloud-native (stateless app + durable backing store)
- Downstream calendar provider can be called via HTTP API with eventual consistency
- Rollout will be via shadow traffic, with ability to cutover reads/writes per-service


2. Collection checklist (for handoff / discovery)
- Code: all service repos, deployment manifests, infra-as-code
- Tests: unit, integration, e2e, load tests, flaky tests
- Logs: structured log samples, request ids, traces
- Traffic: historical traces (request ids, headers, payloads), QPS, percentiles
- DB: snapshot or schema dumps, table sizes, retention and indexing
- Downstream: calendar API contracts, error codes, rate limits
- Monitoring: dashboards, alerts, SLOs, runbooks
- Incidents: postmortems and RCA for recurring failures


3. Background Reconstruction (Inference from visible assets)

3.1 Inferred business context:
- Legacy repo was a simple weather/forecast service; visible bugs indicate lack of null-checks and incomplete error handling.
- Appointment scenario (our design target) is not in visible code; we assume the legacy domain had appointment creation integrated with an external calendar provider.

3.2 Core flows and boundaries:
- API ingress (Create appointment endpoint)
- Validation & idempotency at API edge
- Persist to primary DB (strong write), then enqueue event to outbox
- Outbox worker processes events to create calendar entries (eventual consistency)
- Health, metrics, and reconciliation services to detect divergence

3.3 Uncertainties
- Exact transactional needs (is immediate calendar creation required?)
- Guarantee level: Exactly-once vs At-least-once vs At-most-once
- Operational constraints: cost targets, multi-region, compliance


4. Current-State Scan & Root-Cause Analysis (summary table)

Category | Symptom | Likely Root Cause | Evidence / Needed Evidence
---|---|---|---
Functionality | Null pointer and index errors in forecast processing | Missing input validation and defensive coding | Source shows raw_data access without checks; need logs and failing requests
Performance | Slow downstream timeouts | No retries/backoff or circuit breakers | Need latency traces and p95 values
Reliability | Partial failures lead to inconsistent state | No transactional outbox or compensation flows | Evidence: missing outbox; look for manual reconciliations
Security | No structured logging or masking | Sensitive fields logged in plaintext | Need log samples and policy docs
Maintainability | Monolith-like code with tight coupling | Single code path doing fetch + process + return | Repo shows tight coupling in WeatherService
Cost | Unbounded retries or no circuit breaker | Inefficient retries increase downstream calls | Need cloud provider billing/metrics

For high-priority issues: example hypothesis & validation path
- Issue: Data processing fails when forecasts shorter than days param.
  Hypothesis: _process_forecast assumes 7 items; uses array indexing without checks.
  Validation: Reproduce with mock responses having fewer items; add unit test that calls _process_forecast with 3 items and days=7.
  Fix Path: Add bounds checks, default behavior (pad with nulls or return available days).


5. New System Design (Greenfield Replacement)

5.1 Target state (principles):
- Small stateless services (FastAPI) with well-defined interfaces
- Durable backing stores for canonical state (SQL for appointments + transactional outbox table)
- Event-driven delivery for downstream systems (outbox + worker)
- Idempotent ingress with keys and dedup store
- Retries with exponential backoff + circuit breaker for downstream calls
- Compensation flows for partial failures (Saga pattern where full txn not possible)
- Observability: structured logs, request/appointment IDs, metrics, traces

5.2 Service decomposition
- api-service: ingress, validation, idempotency, write to DB + outbox
- worker-service: reads outbox, calls downstream calendar API with retry/circuit-breaker
- reconciliation-service: periodically compares DB state with calendar and emits audit events
- mock-services: downstream calendar mock for integration tests

5.3 Unified state machine
- States: init -> created (DB) -> calendar_pending -> calendar_confirmed -> reconciled | failed_compensated
- Transitions use idempotency keys + event-sourced records in the outbox to avoid double work

5.4 Idempotency / Retry / Timeouts / Circuit Breaker
- API-level idempotency: header X-Idempotency-Key stored in dedup table (TTL e.g., 72 hours)
- Worker-level retries: exponential backoff (base=100ms, factor=2, max_attempts=5)
- Timeouts: per-call timeout (e.g., 2s); worker should not block other items
- Circuit-breaker: open on N consecutive failures (e.g., 5), cooldown (e.g., 30s), half-open probe

5.5 Compensation / Saga / Outbox
- Use transactional outbox pattern: write appointment and outbox event in same DB transaction
- Worker reads outbox and attempts delivery; on ultimate failure, mark outbox failed and emit compensation event (e.g., cancel appointment or mark for manual review)

5.6 Architecture diagram (ASCII)

API Client -> [api-service (validation, idempotency, DB write + outbox)] -> DB (appointments + outbox)
    worker-service (poll outbox) -> Calendar API
    reconciliation-service -> compares DB vs Calendar API

5.7 Key interfaces and sample JSON schema
- POST /appointments
  Request JSON:
  {
    "id": "optional client id",
    "user_id": "string (min 1)",
    "datetime": "ISO8601",
    "duration_minutes": integer (5-480),
    "notes": "optional string <= 1000 chars"
  }
  Constraints: all fields validated; datetime canonicalized to UTC; client-provided id optional

- Event schema (outbox):
  {
    "id": "event id (uuid)",
    "type": "appointment_created",
    "payload": { appointment record },
    "attempts": 0
  }


6. Migration & Parallel Run

6.1 Strategy options:
- Shadow: Send a copy of production traffic to v2 (read-only or dual-write) and compare results
- Dual-write: Writes go to both legacy and new system; reconciliation ensures parity
- Read Cutover: Start by routing reads to v2 while writes remain to legacy; smoother rollback

6.2 Backfill & Data sync
- For past appointments, backfill via a migration job that creates outbox events for missing calendar entries
- Ensure consumer idempotency keys and use reconciliation to avoid duplicates

6.3 Rollback paths
- If errors exceed threshold (e.g., >1% failures or >0.1% unreconciled transactions), switch traffic back to legacy and pause ingestion into v2


7. Testing & Acceptance (derived from crash points)

7.1 Repeatable integration tests (derived):
Test 1: Healthy path
- Target issue: Basic correctness
- Preconditions: Clean DB, calendar mock healthy
- Steps: POST /appointments
- Expected outcome: 201, appointment created, outbox event queued, calendar event eventually created
- Observability: logs contain request_id, success metric increments, outbox processed count

Test 2: Idempotency
- Target: Duplicate suppression
- Preconditions: None
- Steps: POST same payload twice with same X-Idempotency-Key
- Expected: First returns 201, second returns 200 with same appointment_id
- Observability: dedup table record exists, no double writes to DB or calendar

Test 3: Retry + Backoff + Success
- Target: Transient downstream failures
- Preconditions: Mock calendar fails first N attempts then succeeds
- Steps: POST appointment
- Expected: Appointment created; worker retries and eventually calendar created; success metric shows retries>0
- Observability: retry count metric, logs show backoff timings

Test 4: Timeout Propagation & Circuit Breaker
- Target: Protect against slow/downstream flapping
- Preconditions: Mock calendar persistently failing or timing out
- Steps: POST appointment; trigger worker
- Expected: Circuit opens after threshold; outbox item retried but not pushed continuously; health alerts triggered as per SLA
- Observability: circuit_breaker_open_count metric, throttle logs

Test 5: Compensation / Reconciliation
- Target: Partial failure where calendar created but DB write fails (or vice versa)
- Preconditions: Force a scenario via mocks
- Steps: Simulate DB write failure after calendar call; ensure compensation (delete calendar event) or create reconciliation ticket
- Expected: Compensation executed or reconciliation ticket created; audit log emitted
- Observability: compensation events, audit/reconciliation logs, manual review queue increment

7.2 Acceptance Criteria (GIVEN-WHEN-THEN and SLOs)
- GIVEN healthy downstreams and test data WHEN running the healthy path test THEN 99.9% success within p95 latency < 1s and no duplicate calendar events
- GIVEN intermittent downstream failures WHEN executing retry/backoff THEN eventual success >= 99% within 5 retries
- SLA: Overall availability 99.9%; Calendar integration success >= 99.5% when downstream within SLA
- Rollout stop: If reconciliation mismatch > 0.1% over a 24h window


8. Observability & Logging Schema
- All logs must contain: timestamp, level, request_id, appointment_id, user_id (hashed), outcome, error_code
- Sensitive fields masked (e.g., PII, credentials)
- Metrics: success_rate, retry_count, circuit_open_count, p50/p95 latency

Logging JSON sample:
{
  "timestamp": "2025-12-04T...Z",
  "level": "INFO",
  "request_id": "uuid",
  "appointment_id": "uuid",
  "user_id": "<masked>",
  "event": "appointment_created",
  "duration_ms": 143
}


9. One-click fixture & artifacts
- run_tests.sh: runs tests and processor to generate results/results_post.json
- run_all.sh: orchestrates test runs, captures logs, writes compare_report.md
- results/ : results_post.json, results_pre.json (if needed), aggregated_metrics.json
- logs/ : log_post.txt


10. Next steps & Deliverables
- Collect missing data (see checklist) and review with SRE/DB owners
- Implement transactional outbox in durable DB (not in-memory) and integrate job processing service
- Add more extensive load tests (10k QPS scenarios) and run chaos testing
- Draft rollout runbook and incident playbooks

