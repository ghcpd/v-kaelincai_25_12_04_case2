# Legacy System Analysis & Root-Cause Findings (issue_project)

## Summary (quick)
- The current `issue_project` is a minimal weather forecast service with a Flask API, a mock weather API client, and a service layer (`WeatherService`).
- Tests intentionally fail exposing two defects: (1) null temperature handling (TypeError/NullPointerException equivalent) and (2) out-of-bounds access when forecast data contains fewer days than requested (IndexError).
- Evidence: tests reproduce a 500 API error when `Springfield` mock input has null temperatures and fewer than requested days.

---

## 3.1 Missing data / Assumptions
### Missing data (not present in repo):
1. Production traffic patterns (request volume, percent of cities with partial/missing data).
2. External API contract details (rate-limits, fields that can be null, guaranteed presence of fields).
3. Real error logs from production and historical incidents.
4. Database schema (system currently in-memory/mock; no persistence present).
5. Authentication, authorization, or policy constraints on the API.
6. SLOs for availability, latency, and correctness.

### Initial assumptions (stated up-front):
- External weather API may return partial data or nulls; client must be defensive.
- There is no persistent store in legacy repo; production version likely uses a database/event bus that we must integrate with in v2.
- API clients may request arbitrary `days` values; defaults to 7 in code.

---

## Collection checklist (what we would gather to fully analyze):
- Code: full repository, build artifacts, and CI logs.
- Tests: unit / integration / e2e test suites and historical test runs.
- Logs: runtime logs from app + external API traces (request IDs, timestamps), structured logs.
- Traffic: HTTP traces (headers, payloads), P50/P95 latency, error rate by endpoint.
- DB snapshots or schema + sample rows for appointments/requests if applicable.
- Metrics: request/sec, CPU, memory, retries, circuit-breaker transitions.
- Monitoring alerts / runbooks tied to incidents.
- Security scans / dependency vulnerability reports.

---

## 3.2 Background reconstruction (inferred)
From the code & tests we can infer the following legacy business context and flows:

- Purpose: Expose a simple weather forecasting API that aggregates external data into an internal forecast format for clients.
- Core flows (per `src/api.py` and `WeatherService`):
  1. Client -> /weather/<city>?days=N endpoint
  2. Flask handler calls `WeatherService.get_forecast(city_name, days)`
  3. Service calls the API client `WeatherAPIClient.fetch_weather(city_name)`
  4. `WeatherService` processes raw response (list of daily forecasts) into per-day entries including Celsius & Fahrenheit conversions
  5. Handler returns `status: success` or `status: error` with 500 for unhandled errors

- Boundaries & dependencies:
  - External dependency: `WeatherAPIClient` (represents external API) — presently mocked.
  - No persistence is present; all processing is ephemeral and synchronous.

- Uncertainties:
  - Whether external API promises list length exactly equals `days` request.
  - Whether temperature can be null and how to compensate (e.g., skip, estimate, fallback value).
  - Operational constraints (throughput, latency, concurrency limits).

---

## 3.3 Current-state scan & Root-Cause Analysis

Observed problems by category (from tests and code review):

| Category        | Symptom / Example | Likely Root Cause | Evidence / Needed Evidence |
|-----------------|-------------------|-------------------|----------------------------|
| Functionality   | 500 returned for Springfield request | Code assumes `temperature` non-null and forecast list length >= requested `days` | Tests + stack traces from pytest; `weather_service._process_forecast` uses direct indexing and arithmetic without checks (lines 50-66 in source)
| Reliability     | Uncaught exceptions bubble to API -> 500 | No validation or defensive programming; error handling lumps many exceptions into `500` | Flask handler has broad except handlers; no retries or error classification
| Performance     | N/A in sample code | No caching, no rate limiting, potentially blocking external calls | Source has synchronous calls only; no backoff or retries
| Security        | N/A in sample code | No auth/ACL; but this is a toy app — needs security in production | No auth logic in repo; tests don't cover security
| Maintainability | Processing and validation mixed inside service; inlined magic numbers like default days; poor decomposition | Single service method does fetching + processing; no DTOs or schemas | Code review: `_process_forecast` contains processing and conversions without validation
| Cost            | N/A (mock) | If external API charged per request, naive synchronous calls at scale could be costly | No caching or bulk API aggregation


### High-priority issues & hypothesis chains (evidence-driven):

1) Symptom: 500 for /weather/Springfield?days=7 (NullPointerException)
   - Hypothesis chain:
     a) WeatherAPI returned `daily_forecasts` with `temperature: null` fields (evidence: mock JSON)
     b) `WeatherService._process_forecast` does `temp_celsius = day_data['temperature']` then `temp_celsius * 9/5` causing TypeError
     c) No defensive checks or validation exist, so exception propagates to Flask -> 500
   - Validation method: Unit test that passes `temperature: None` and expects graceful handling (e.g., use None-safe conversion or default value). Observability: logs showing request id, city, day index, field null
   - Fix path: Add validation to `_process_forecast` to skip, default, or flag missing temperature; modify `_celsius_to_fahrenheit` to safely handle None; return partial results or 4xx/422 for bad input.

2) Symptom: IndexError when requested days > available forecasts
   - Hypothesis chain:
     a) External response contains fewer forecast elements than requested days (evidence: Springfield fixture with 5 elements)
     b) `_process_forecast` loops for i in range(days) and accesses forecasts[i] without bounds check
     c) IndexError thrown and propagated to API
   - Validation method: Unit test requesting more days than available to ensure function returns partial list or raises a controlled exception with helpful message
   - Fix path: Use loop over available `forecasts[:days]` and return partial results; optionally indicate `requested_days` vs `returned_days` in response

---

### Crash points (explicit)
- Unchecked arithmetic with possible None in `_celsius_to_fahrenheit` -> TypeError
- Out-of-bounds indexing in `_process_forecast` -> IndexError
- Broad exception handling in `api.py` returns `500` without structured logs or correlation IDs

---

## Evidence outputs
- pytest run: 1 failed (API integration for Springfield returns 500), 7 passed
- Example failure response (from test):
```json
{"error":"Internal Server Error","message":"NullPointerException: unsupported operand type(s) for *: 'NoneType' and 'int'","status":"error"}
```

---

## Next step
Bridge the findings into a greenfield replacement design with resilient interfaces, state machine guidance, idempotency, and a plan to implement a PoC replacement under `oswe-mini-secondary` with integration tests and a one-click test harness.


<!-- End ANALYSIS.md -->
