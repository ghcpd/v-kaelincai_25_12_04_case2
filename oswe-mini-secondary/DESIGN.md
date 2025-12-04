# Greenfield Replacement Design — Weather Forecast Service (issue_project)

## 1. Target-state overview
Objective: Replace legacy synchronous, brittle weather forecast service with a resilient, observable, and maintainable microservice that supports safe migration and robust behavior for partial/invalid upstream data.

Key characteristics:
- Well-defined service boundaries: `forecast-api` (HTTP), `forecast-core` (processing), `weather-fetcher` (external API communication).
- Defensive data validation at ingress and at boundary layers.
- Idempotency and correlation: every request carries a unique Request ID and optional idempotency key if client retries.
- Resilience: retry/backoff for external fetch, circuit-breaker for persistent downstream failure, timeouts, bulkheads where applicable.
- Observability: structured logs, metrics (request success, retries, errors), traces for latency and root cause.
- Data durability where needed: use a small persistent store for audit and reconciliation (e.g., PostgreSQL or DynamoDB) and transactional outbox for async downstreams.
- Migration-friendly: support shadow/dual-write and read-only backfill so new service can run in parallel.

---

## 2. High-level service decomposition and responsibilities

1) forecast-api (public):
   - HTTP entry point for clients (/v2/weather/{city})
   - Input validation, authentication, idempotency key handling, simple rate limiting
   - Convert client request to internal message (forecast request) and forward to forecast-core
   - Responsible for returning synchronous responses for quick reads or provide a 202 + location for async operations if requested

2) weather-fetcher (worker):
   - Responsible for resiliently calling upstream external weather APIs, with retries/backoff, timeouts, and circuit breaker.
   - Normalize upstream responses to a canonical schema and emit events or store results in a durable store.
   - Implement an outbox for guaranteed delivery to forecast-core/event bus.

3) forecast-core (processing):
   - Validates and processes normalized weather data into daily forecasts including safe temperature conversions.
   - Implements idempotency using request ID / idempotency keys.
   - Applies compensation logic if partial data or failures are detected (Saga patterns for multi-step operations when writing to storage or notifying downstreams).
   - Exposes a small query API for reads (e.g., latest cached forecast) and reconciliation endpoints.

4) persistor / audit store:
   - Holds canonical normalized records (raw upstream responses + processed forecasts).
   - Suitable for reconciliation and backfill.

5) observability & infra services:
   - Metrics backend (e.g., Prometheus), logs (structured e.g., JSON logs), tracing (OpenTelemetry), and alerting rules.

---

## 3. Data models & validation (canonical)

API request (forecast request):
```json
{
  "request_id": "uuid-v4",          // mandatory server-generated if not provided
  "city": "string",                 // non-empty, max 128 chars, pattern [A-Za-z \-]+ (approx.)
  "days": 7,                          // integer 1..30
  "idempotency_key": "optional-str" // optional client-supplied string, max 128
}
```

Canonical weather response (internal):
```json
{
  "request_id": "uuid-v4",
  "city": "Springfield",
  "requested_days": 7,
  "returned_days": 5,
  "forecast": [
    {
      "date": "2025-12-05",
      "temperature_c": null,           // can be null
      "temperature_f": null,           // null if c is null
      "condition": "unknown",
      "humidity": 0,
      "status": "partial|ok|missing" // enum describing quality
    }
  ],
  "metadata": {
    "source": "external-weather-1",
    "fetch_ts": "2025-12-04T00:00:00Z",
    "fetch_status": "ok|partial|error",
    "retries": 1
  }
}
```

Field constraints & validation notes:
- `temperature_c`: float or null. If null, do not attempt arithmetic (return null `temperature_f`), flag `status: missing`.
- `date`: ISO-8601 date string
- `returned_days` must be <= `requested_days`.

---

## 4. Idempotency, retries, timeouts & circuit-breakers

- Idempotency
  - Client may provide `idempotency_key`. Server tolerates duplicate requests and responds from stored response for the same key+city+days within a TTL (e.g., 24h) — stored in controller cache/db.
  - All operations carry `request_id` (UUID) — used in logs, tracing and to correlate multi-step flows.

- Retries
  - weather-fetcher should perform retries using exponential backoff with jitter (e.g., initial=200ms, max=3 retries) for transient errors (5xx, network timeouts).
  - Each retry increments a `retry_count` metric and is logged with `request_id` + attempt number.

- Timeouts
  - HTTP/external calls must have reasonable timeouts (client: 2.5s, external API call: 2s) and a global pipeline timeout (e.g., 5s) to avoid long-running threads.

- Circuit-breaker
  - After N failures within sliding window, circuit opens for a cooldown window and rejects calls early (returns 503 to caller) with observability reasons.

- Compensation / Saga
  - For multi-step operations that persist state or notify downstream systems, implement Sagas or an outbox pattern so partial failures can be reconciled.

---

## 5. Migration & parallel run strategy

Modes supported:
1) Read-only consumer parallel: Keep legacy service live, deploy v2 in shadow mode receiving requests (mirrored) and writing to a separate store for verification.
2) Dual-write (safe): For writes, perform dual-write to both legacy and new store until confidence is established; use reconciliation jobs to compare outputs.
3) Read cutover: Switch clients to read from new service gradually using canary percentages and health checks.
4) Rollback: Use client traffic routing and feature flags to return traffic to the legacy service if anomalies detected.

Backfill strategy:
- Use persisted raw-backups to re-run processing in `forecast-core` for older dates and populate the new db.

---

## 6. Observability / Logging schema
Use structured JSON logs with the following core fields:
- timestamp
- level
- request_id
- idempotency_key (optional)
- service (forecast-api | weather-fetcher | forecast-core)
- city
- endpoint
- message
- error (brief)
- error_stack (masked or truncated)
- user_context (masked; no PII)

Mask sensitive fields (none in the weather service input) but always avoid logging raw auth tokens, cookies.

---

## 7. Acceptance criteria & SLO
- 99.9% success rate for valid requests (requests with complete data) over 1m window once deployed
- For incomplete external data (e.g., null temperatures): service returns 200 with `status: partial` and `returned_days < requested_days` OR 200 with `temperature` null rather than raising 500
- API 95th percentile latency for typical request under 200ms (depends on external fetch; if external fetch used, allow async pattern with 95th <= 500ms)

---

## 8. Next step
Create a minimal PoC replacement implementation (v2) in `oswe-mini-secondary` that demonstrates the architecture points: defensive processing, idempotency, retries/timeouts in mocks, structured logging, and test harness with >=5 integration tests covering healthy & failure scenarios.

<!-- End DESIGN.md -->
