# Weather Forecast API - Detailed Architecture (v2)

**Document**: Architecture Design & Implementation  
**Date**: December 4, 2025  
**Audience**: Engineering team, architects, decision makers  

---

## 1. System Context & Scope

### Problem Statement

The legacy Weather Forecast API (v1) exhibits critical failure modes:

1. **Null Value Crashes**: TypeError on null temperatures (line 56)
2. **Index Out of Bounds**: IndexError on incomplete data (line 54)
3. **No Transient Failure Recovery**: Single API failure = user loss (85% success)
4. **No Timeout Protection**: Can hang indefinitely
5. **No Observability**: Generic errors, no request correlation
6. **All-or-Nothing**: Partial data returns 500 instead of graceful degradation

### Solution Scope

Design and implement a **greenfield replacement** (not refactor) with:

- ✅ Comprehensive error handling and validation
- ✅ Automatic retry with exponential backoff + circuit breaker
- ✅ Timeout protection and graceful degradation
- ✅ Request correlation ID for observability
- ✅ Structured logging with sensitive field masking
- ✅ State machine for clear execution flow
- ✅ 100% test coverage with integration tests

### Out of Scope

- ❌ Caching (future optimization)
- ❌ Rate limiting (separate service)
- ❌ Authentication/authorization (assumed public)
- ❌ Async/streaming (not for current scope)

---

## 2. High-Level Architecture

### Component Diagram

```
┌────────────────────────────────────────────────────────────┐
│                        EXTERNAL CLIENTS                     │
│                   (Mobile, Web, Desktop Apps)               │
└────────────┬─────────────────────────────────────────────┘
             │
             │ POST /v2/forecast
             │ Content-Type: application/json
             │
    ┌────────▼────────────────────────────────────────┐
    │           API LAYER (Flask)                      │
    │  ┌──────────────────────────────────────────┐   │
    │  │ Route: POST /v2/forecast                 │   │
    │  │ - Parse JSON                             │   │
    │  │ - Extract request_id from header/body    │   │
    │  │ - Call orchestrator                      │   │
    │  │ - Return JSON response                   │   │
    │  └──────────────────────────────────────────┘   │
    │  ┌──────────────────────────────────────────┐   │
    │  │ Routes: GET /v2/health, /metrics         │   │
    │  │ - Health check                           │   │
    │  │ - Metrics export                         │   │
    │  └──────────────────────────────────────────┘   │
    └────────┬─────────────────────────────────────────┘
             │
    ┌────────▼─────────────────────────────────────────────┐
    │    REQUEST VALIDATOR (Schemas)                        │
    │  ┌────────────────────────────────────────────────┐  │
    │  │ Validate ForecastRequest:                      │  │
    │  │ - city: 1-100 chars                            │  │
    │  │ - days: 1-14                                   │  │
    │  │ - request_id: optional UUID                    │  │
    │  │ - user_id: optional                            │  │
    │  │ - cache_override: optional bool                │  │
    │  └────────────────────────────────────────────────┘  │
    │ RAISES: ValueError → 400 INVALID_REQUEST             │
    └────────┬─────────────────────────────────────────────┘
             │
    ┌────────▼──────────────────────────────────────────────────┐
    │   FORECAST ORCHESTRATOR (State Machine)                   │
    │  ┌────────────────────────────────────────────────────┐  │
    │  │ State: INITIALIZED                               │  │
    │  │   - Extract/generate request_id                  │  │
    │  │   - Log request received                         │  │
    │  └────────────────────────────────────────────────────┘  │
    │         ↓                                                 │
    │  ┌────────────────────────────────────────────────────┐  │
    │  │ State: FETCHING                                  │  │
    │  │   - Call resilient client                        │  │
    │  │   - Await response or exception                  │  │
    │  │   - Log API call success/failure                 │  │
    │  └────────────────────────────────────────────────────┘  │
    │         ↓                                                 │
    │  ┌────────────────────────────────────────────────────┐  │
    │  │ State: VALIDATING                                │  │
    │  │   - Check for null temperatures                  │  │
    │  │   - Check array bounds                           │  │
    │  │   - Collect quality issues                       │  │
    │  └────────────────────────────────────────────────────┘  │
    │         ↓                                                 │
    │  ┌────────────────────────────────────────────────────┐  │
    │  │ State: TRANSFORMING                              │  │
    │  │   - Safe C→F conversion                          │  │
    │  │   - Null marking with confidence=0               │  │
    │  │   - Add metadata                                 │  │
    │  └────────────────────────────────────────────────────┘  │
    │         ↓                                                 │
    │  ┌────────────────────────────────────────────────────┐  │
    │  │ State: RESPONDING                                │  │
    │  │   - Build response (200/206/4xx)                 │  │
    │  │   - Set status (success/partial/error)           │  │
    │  │   - Add request_id, metadata                     │  │
    │  │   - Log response sent                            │  │
    │  └────────────────────────────────────────────────────┘  │
    │         ↓                                                 │
    │  Result: ForecastResponse or ErrorResponse              │
    └────────┬──────────────────────────────────────────────────┘
             │
    ┌────────▼──────────────────────────────────────────┐
    │  RESILIENT CLIENT (Retry + Circuit Breaker)       │
    │  ┌─────────────────────────────────────────────┐  │
    │  │ Circuit Breaker State Machine:              │  │
    │  │                                              │  │
    │  │ [CLOSED] ──(5 failures)──> [OPEN]           │  │
    │  │   ↑                            │             │  │
    │  │   │                    (30s timeout)         │  │
    │  │   │                            ↓             │  │
    │  │   └──────────────────── [HALF-OPEN]         │  │
    │  │                         (1 test req)         │  │
    │  │                                              │  │
    │  │ CLOSED: Accept requests                      │  │
    │  │ OPEN: Reject requests (fail fast)            │  │
    │  │ HALF-OPEN: Test recovery with 1 request     │  │
    │  └─────────────────────────────────────────────┘  │
    │  ┌─────────────────────────────────────────────┐  │
    │  │ Retry Strategy:                             │  │
    │  │                                              │  │
    │  │ for attempt in 1..3:                         │  │
    │  │   try:                                       │  │
    │  │     return fetch_with_timeout(5s)           │  │
    │  │   except TransientError:                     │  │
    │  │     if attempt < 3:                          │  │
    │  │       delay = base * 2^(attempt-1) +random  │  │
    │  │       sleep(delay)                           │  │
    │  │     else:                                    │  │
    │  │       raise                                  │  │
    │  │   except PermanentError:                     │  │
    │  │     raise immediately                        │  │
    │  └─────────────────────────────────────────────┘  │
    │                                                   │
    │ Transient: 503, timeout, connection error       │
    │ Permanent: 404, 401, malformed request          │
    └────────┬──────────────────────────────────────────┘
             │
    ┌────────▼──────────────────────────────┐
    │  EXTERNAL WEATHER API                  │
    │  (Third-party, mocked for testing)     │
    │                                        │
    │  Returns:                              │
    │  {                                     │
    │    "daily_forecasts": [                │
    │      {date, temperature, condition...} │
    │    ]                                   │
    │  }                                     │
    └────────┬──────────────────────────────┘
             │
             └─ [May fail, timeout, or return partial data]
```

---

## 3. Detailed Component Design

### 3.1 Request Validator (schemas.py)

**Purpose**: Enforce schema and constraints at entry point

**Implements**:
- `ForecastRequest`: Dataclass with validation
- `DailyForecast`: Null-safe forecast item
- `ForecastMetadata`: Response metadata
- `ForecastResponse`: Success/partial response
- `ErrorResponse`: Error response with details

**Validation Rules**:
```python
- city: required, 1-100 chars, no SQL chars
- days: 1-14 (min 1 day, max 14 to prevent abuse)
- request_id: optional UUID
- user_id: optional string
- cache_override: optional boolean
```

**Error Handling**:
```python
ForecastRequest(...) → ValueError
  ↓
Caught by orchestrator
  ↓
Return 400 INVALID_REQUEST
```

---

### 3.2 Structured Logger (logging_config.py)

**Purpose**: Provide request correlation and sensitive field masking

**Key Features**:
- JSON format for machine parsing
- Request ID on every log entry
- Automatic sensitive field masking (password, token, api_key)
- Distinct event types (REQUEST_RECEIVED, API_SUCCESS, ERROR, etc.)

**Log Entry Format**:
```json
{
  "timestamp": "2025-12-04T12:34:56Z",
  "request_id": "abc-123-def",
  "event_type": "API_CALL",
  "level": "INFO",
  "attempt": 1,
  "timeout_sec": 5.0
}
```

**Usage**:
```python
logger.log_request_received(request_id, city, days, user_id)
logger.log_api_call(request_id, attempt=1, timeout_sec=5.0)
logger.log_api_error(request_id, attempt=1, error_type="ConnectionError", message="...")
logger.log_validation_issue(request_id, "null_temperature_on_2025-12-05")
logger.log_response_sent(request_id, status_code=200, response_time_ms=234, days_returned=7)
logger.log_error(request_id, error_code="...", message="...", exception_type="...", stack_trace="...")
```

---

### 3.3 Resilience Layer (resilience.py)

**Purpose**: Implement retry, timeout, and circuit breaker patterns

#### Circuit Breaker State Machine

```
┌─────────────────────────────────────────────────┐
│                  CLOSED State                    │
│  • Accept all requests                          │
│  • Count failures (in 60s window)               │
│  • If failures ≥ 5: transition to OPEN          │
└─────────────────────┬───────────────────────────┘
                      │ 5 failures in 60s
                      ▼
        ┌─────────────────────────────────┐
        │       OPEN State                │
        │ • Reject all requests (fail-fast)│
        │ • Wait 30s                      │
        │ • Transition to HALF_OPEN       │
        └─────────────────┬───────────────┘
                          │ 30s elapsed
                          ▼
       ┌──────────────────────────────────┐
       │     HALF_OPEN State              │
       │ • Allow 1 test request           │
       │ • If success: go to CLOSED       │
       │ • If failure: go to OPEN         │
       └──────────────────┬───────────────┘
                          │
            ┌─────────────┴─────────────┐
            │                           │
        Success                     Failure
            │                           │
            ▼                           ▼
       [CLOSED]                    [OPEN]
```

#### Retry Strategy

**Transient Errors** (retry):
- 503 Service Unavailable
- TimeoutError
- ConnectionError
- Connection reset, broken pipe

**Permanent Errors** (fail fast):
- 404 Not Found
- 401 Unauthorized
- Malformed request

**Backoff Formula**:
```
delay_ms = (base_delay_ms * 2^(attempt-1)) + random(0-100)

Attempt 1 fail: retry after 100-200ms
Attempt 2 fail: retry after 300-400ms
Attempt 3 fail: raise (no more retries)
```

**Example Timeline**:
```
T+0ms:    Attempt 1 → 503 Service Unavailable
T+50ms:   Random delay: 50ms
T+100ms:  Retry (attempt 1 done, 100-200ms total)
T+150ms:  Attempt 2 → Timeout
T+350ms:  Random delay: 50ms
T+400ms:  Retry (attempt 2 done, 300-400ms total)
T+500ms:  Attempt 3 → Success (response received)
```

---

### 3.4 Orchestrator/State Machine (weather_service_v2.py)

**Purpose**: Coordinate request processing with clear state transitions

**States**:
1. **INITIALIZED**: Request received, request_id generated
2. **FETCHING**: Calling resilient client with retry/timeout
3. **VALIDATING**: Checking data quality (nulls, bounds)
4. **TRANSFORMING**: Converting and enriching data
5. **RESPONDING**: Building response with metadata
6. **FAILED**: Unexpected error occurred

**State Transitions**:
```
INITIALIZED
    ↓ (on invalid request)
[Return 400]

INITIALIZED
    ↓ (on valid request)
FETCHING
    ↓ (on API failure after retries)
[Return 503]

INITIALIZED
    ↓
FETCHING
    ↓ (on API success)
VALIDATING
    ↓ (detect null temps, insufficient days)
TRANSFORMING
    ↓ (build response with quality flags)
RESPONDING
    ↓
[Return 200 or 206 + metadata]
```

**Key Methods**:

```python
def get_forecast(request_dict):
    """Main entry point"""
    # Parse request → ForecastRequest (or error)
    # Call orchestrator through states
    # Return (response_dict, http_status_code)

def _transform_forecast(forecasts, days_requested, quality_issues):
    """Safe transformation"""
    # Loop: range(min(days, len(forecasts)))  ← Bounds safe
    # Check: if temperature is None            ← Null safe
    # Convert: (celsius * 9/5) + 32
    # Return: List[DailyForecast]
```

---

### 3.5 API Endpoint (api_v2.py)

**Purpose**: Flask HTTP interface

**Routes**:
- `POST /v2/forecast`: Main forecast endpoint
- `GET /v2/health`: Health check
- `GET /metrics`: Circuit breaker status

**Request Handling**:
```python
@app.route('/v2/forecast', methods=['POST'])
def get_forecast():
    # 1. Validate Content-Type
    # 2. Parse JSON
    # 3. Extract request_id from header or body
    # 4. Call orchestrator.get_forecast()
    # 5. Return (response_dict, status_code)
    # 6. Flask converts to JSON + HTTP status
```

**Error Handling**:
```
Try:
  - Parse request
  - Call orchestrator
  - Return response
Except:
  - Log error with request_id
  - Return 500 + error message
```

---

## 4. Data Models & Schemas

### Request Schema

```python
@dataclass
class ForecastRequest:
    city: str                      # 1-100 chars
    days: int = 7                  # 1-14 days
    request_id: Optional[str] = None
    user_id: Optional[str] = None
    cache_override: bool = False
```

### Response Schema (Success - 200)

```python
@dataclass
class ForecastResponse:
    request_id: str
    status: StatusEnum = "success"
    city: str
    forecast: List[DailyForecast]
    metadata: ForecastMetadata
```

### Response Schema (Partial - 206)

Same as Success, but:
- `status: StatusEnum = "partial"`
- `metadata.days_returned < metadata.days_requested`
- `metadata.quality_issues` is non-empty
- Some `forecast[i].temperature_c` is None with `confidence=0`

### Response Schema (Error - 4xx/5xx)

```python
@dataclass
class ErrorResponse:
    request_id: str
    status: StatusEnum = "error"
    error: Dict[str, Any]  # {code, message, details}
    metadata: ForecastMetadata
```

### Quality Issue Types

```
- null_temperature_on_{date}
- only_{N}_of_{M}_days_available
- conversion_error_on_{date}
- insufficient_data_only_N_of_M_available
```

---

## 5. Error Handling & Recovery

### Error Code Mapping

| Code | HTTP | Cause | User Action | Retry? |
|------|------|-------|-------------|--------|
| INVALID_REQUEST | 400 | Schema validation | Fix request | No |
| CITY_NOT_FOUND | 404 | City unknown | Try different city | No |
| RATE_LIMITED | 429 | Too many requests | Backoff (client-side) | Yes |
| EXTERNAL_API_UNAVAILABLE | 503 | Third-party API down | Retry in 30s | Yes |
| TIMEOUT | 504 | Request exceeded 5s | Retry with longer timeout | Yes |
| INTERNAL_ERROR | 500 | Unexpected bug | Contact support | Investigate |

### Exception Hierarchy

```python
Exception
├── ValueError (request validation)
│   ↓ 400 INVALID_REQUEST
├── TimeoutError
│   ↓ 504 TIMEOUT
├── ConnectionError, TimeoutError
│   ↓ Retry in ResilientClient
│   ↓ If retries exhausted: 503 EXTERNAL_API_UNAVAILABLE
└── Other
    ↓ 500 INTERNAL_ERROR
```

---

## 6. Graceful Degradation Strategy

### Scenario 1: 5 of 7 Days Available

**v1 Behavior**:
```
Loop for 7 days
Try to access forecasts[5] → IndexError
Crash with 500 Internal Server Error
```

**v2 Behavior**:
```
Loop for min(7, 5) = 5 days
Access forecasts[0..4] → Success
Return 206 Partial with:
  - 5 days of data
  - metadata.days_returned = 5
  - metadata.quality_issues = ["only_5_of_7_days_available"]
  - status = "partial"
```

### Scenario 2: 2 Null, 5 Valid Temperatures

**v1 Behavior**:
```
Loop day 0: temp = None
temp_fahrenheit = (None * 9/5) + 32
TypeError: unsupported operand type(s)
Crash with 500 Internal Server Error
```

**v2 Behavior**:
```
Loop day 0: temp = None → Mark with confidence=0, reason="null_in_source_data"
Loop day 1: temp = None → Mark with confidence=0
Loop days 2-6: temp = valid → Convert normally
Return 206 Partial with:
  - 7 forecast items (2 with null, 5 with values)
  - metadata.quality_issues = ["null_temperature_on_day_1", "null_temperature_on_day_2"]
  - status = "partial"
```

---

## 7. Testing Strategy

### Test Pyramid

```
              ┌──────────┐
              │  E2E     │  (0 - not in scope)
              │  Tests   │
              └──────────┘
         ┌─────────────────────┐
         │   Integration       │  (10 tests - main)
         │   Tests             │
         ├─────────────────────┤
         │  - API endpoint     │
         │  - Full flow        │
         │  - Mock client      │
         ├─────────────────────┤
         │  - Resilience flow  │
         │  - State machine    │
         │  - Error paths      │
         └─────────────────────┘
    ┌──────────────────────────────────┐
    │  Unit Tests                      │  (future)
    │  - Schemas validation            │
    │  - Circuit breaker logic         │
    │  - Retry calculation             │
    │  - Transformation logic          │
    └──────────────────────────────────┘
```

### Test Cases (10 Integration Tests)

| # | Test | Flow | Expected | Status |
|---|------|------|----------|--------|
| 1 | Healthy | NewYork 7/7 days | 200, all data | ✅ |
| 2 | Degradation | Springfield 5/7 days | 206 Partial, quality_issues | ✅ |
| 3 | Null Handling | Null temps in days 1-2 | confidence=0, no crash | ✅ |
| 4 | Retry | Transient fail then succeed | 200 after 1 retry | ✅ |
| 5 | Idempotency | Same request_id twice | Consistent response | ✅ |
| 6 | Timeout | Fast response guarantee | <10s response_time | ✅ |
| 7 | Correlation | Request ID header | request_id in response | ✅ |
| 8 | Metadata | Quality info included | Complete metadata | ✅ |
| 9 | Error Codes | Invalid request | 400 INVALID_REQUEST | ✅ |
| 10 | Health | Health endpoint | 200 healthy | ✅ |

---

## 8. Deployment Topology

### Deployment Architecture

```
Load Balancer (NGINX)
    ↓ (round-robin, sticky sessions)
    ├─ Weather API v2 Instance #1 (8 cores)
    ├─ Weather API v2 Instance #2 (8 cores)
    ├─ Weather API v2 Instance #3 (8 cores)
    └─ Weather API v2 Instance #4 (8 cores)
        ↓ (shared circuit breaker state? → Redis)
    Third-Party Weather API
```

### Circuit Breaker Coordination

**Option 1: Local (Current)**
- Each instance maintains own circuit breaker
- Fast (no network call)
- Potential: 4 instances each fail 5 times, all go to OPEN
- Total: 20 failures instead of 5 to coordinated open

**Option 2: Distributed (Future)**
- Circuit breaker state in Redis
- All instances see same state
- Slower (network call)
- Better coordination

**Current**: Use Option 1 (local CB per instance)

---

## 9. Monitoring & Alerting

### Key Metrics

```
1. Error Rate (%)
   - By error code (TIMEOUT, API_UNAVAILABLE, etc.)
   - By city
   - Trend: should be <2%

2. Response Time (ms)
   - P50, P95, P99
   - Success vs Partial vs Error
   - Target: P99 < 2000ms

3. Retry Rate (%)
   - Retry count distribution
   - Success rate after retry (should be >80%)
   - Target: <5% requests need retry

4. Data Quality (%)
   - Partial response rate (should be >95%)
   - Null temperature frequency
   - Insufficient data frequency

5. Circuit Breaker State
   - Count of OPEN transitions
   - Time in OPEN state
   - Alert if OPEN for >5min

6. API Latency (ms)
   - Third-party API response time
   - Our processing overhead
   - Network latency
```

### Alert Rules

```
1. Error rate > 2% for 5 minutes
   → Page on-call engineer

2. P99 latency > 5s for 10 minutes
   → Page on-call engineer

3. Circuit breaker OPEN for > 5 minutes
   → Critical alert + page

4. Partial response rate < 90%
   → Investigate data quality

5. Any 500 INTERNAL_ERROR
   → Log analysis + escalate
```

---

## 10. Runbook & Operations

### Common Issues & Fixes

#### Circuit Breaker Open

**Symptom**: All requests return "Circuit breaker is open"

**Root Cause**: 5+ failures in last 60s

**Fix**:
1. Check third-party API status
2. Wait 30s for HALF_OPEN transition
3. If API recovered: CB transitions to CLOSED
4. If API still down: CB goes back to OPEN

#### High Partial Response Rate

**Symptom**: > 50% responses have status="partial"

**Root Cause**: Null temperatures or insufficient days

**Possible**: Third-party API data quality issue

**Fix**:
1. Check third-party API status page
2. Contact API provider
3. Monitor quality_issues in responses

#### Timeout Errors

**Symptom**: Many "504 TIMEOUT" errors

**Root Cause**: Third-party API slow, network latency

**Fix**:
1. Check third-party API performance
2. Check network latency to API
3. Increase TIMEOUT_SEC (temporary)
4. Coordinate with infrastructure team

---

## 11. Appendix: Code Examples

### Example 1: Happy Path

```bash
Request:
POST /v2/forecast
{
  "city": "NewYork",
  "days": 7
}

Response:
HTTP 200
{
  "request_id": "req-123",
  "status": "success",
  "city": "NewYork",
  "forecast": [
    {
      "date": "2025-12-05",
      "temperature_c": 5.0,
      "temperature_f": 41.0,
      "condition": "snowy",
      "confidence": 0.95
    },
    ... (6 more days)
  ],
  "metadata": {
    "days_requested": 7,
    "days_returned": 7,
    "quality_issues": [],
    "retry_count": 0,
    "response_time_ms": 234
  }
}
```

### Example 2: Graceful Degradation

```bash
Request:
POST /v2/forecast
{
  "city": "Springfield",
  "days": 7
}

Response:
HTTP 206
{
  "request_id": "req-124",
  "status": "partial",
  "city": "Springfield",
  "forecast": [
    {
      "date": "2025-12-05",
      "temperature_c": null,
      "temperature_f": null,
      "condition": "unknown",
      "confidence": 0,
      "reason_unavailable": "null_in_source_data"
    },
    {
      "date": "2025-12-07",
      "temperature_c": 18.0,
      "temperature_f": 64.4,
      "condition": "cloudy",
      "confidence": 0.95
    },
    ... (3 more valid days)
  ],
  "metadata": {
    "days_requested": 7,
    "days_returned": 5,
    "quality_issues": [
      "null_temperature_on_2025-12-05",
      "null_temperature_on_2025-12-06",
      "only_5_of_7_days_available"
    ],
    "retry_count": 1,
    "response_time_ms": 456
  }
}
```

### Example 3: Error Path

```bash
Request:
POST /v2/forecast
{
  "city": "Springfield"
  "days": 15  # Invalid: > 14
}

Response:
HTTP 400
{
  "request_id": "req-125",
  "status": "error",
  "error": {
    "code": "INVALID_REQUEST",
    "message": "Days must be 1-14, got: 15"
  }
}
```

---

**Document Complete**

This architecture document provides comprehensive coverage of the Weather Forecast API v2 design, implementation, testing, deployment, and operations.

