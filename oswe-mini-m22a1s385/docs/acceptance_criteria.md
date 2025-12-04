# Acceptance Criteria and SLOs

Acceptance tests (Given/When/Then):
1. Idempotency: Given request_id X when two identical requests are made then second returns same response without double processing.
2. Retry + Backoff: Given transient failures when client retries then system succeeds within 3 attempts 95% of the time.
3. Timeout + Circuit Breaker: Given slow downstream service when timeouts exceed threshold then circuit opens and fails fast.
4. Outbox/Compensation: Given downstream delivery failure when outbox flush fails then message remains and is retried by background worker until delivered; audit shows undelivered items.
5. Healthy path: Given valid external data when request made then status success and full forecast returned.

SLOs:
- 99.9% availability
- 99% success for healthy paths
- 95% success within 3 retries for transient errors
- p95 latency < 500ms

Test coverage: Unit tests and integration tests cover idempotency, retries, timeouts, circuit breaker, and outbox semantics.
