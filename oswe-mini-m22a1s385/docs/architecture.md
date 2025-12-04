# Architecture and Design - Greenfield Replacement

## Summary
This greenfield design replaces a brittle legacy weather service. Although the sample code is weather-focused, the architecture and lifecycle considerations map to appointment scheduling systems (the primary scenario of interest).

## Key principles
- Service decomposition: separate API gateway, stateless service, external API adapter, persistence/outbox.
- Resilience: retry with exponential backoff, circuit breaker, timeouts and clear error propagation.
- Idempotency: request_id-based idempotency store for safe retries and duplicate suppression.
- Compensation and outbox: transactional outbox plus Saga pattern for cross-service updates to ensure eventual consistency.
- Observability: structured logs with `request_id`, masked sensitive fields, and metrics (latency, retries, errors).

## Appointment Lifecycle (state machine)
States: INIT -> SCHEDULED -> NOTIFIED -> CONFIRMED -> COMPLETED | FAILED
Transitions include timeouts, retries, and compensations (e.g., cancel on failure). Unique appointment_id and request_id are required.

## Idempotency and Retries
- Clients supply `request_id` (UUID) for idempotency.
- Requests retried by client or platform are short-circuited by the idempotency store.

## Outbox / Saga
- Use transactional outbox to store outgoing messages in the same DB transaction as state change.
- A background worker flushes outbox messages to downstream services and marks them delivered.
- For failure paths, implement compensating actions recorded and replayable.

## Data Contracts (JSON examples)
Request: {"appointment_id":"a1", "request_id":"rid-...", "patient_id":"p1", "time":"2025-12-10T09:00:00Z"}

Appointment object (DB):
- appointment_id: string (PK)
- status: enum (INIT,SCHEDULED,CONFIRMED,COMPLETED,FAILED)
- scheduled_at: timestamp
- metadata: json

## Observability and Masking
Structured log fields: timestamp, level, request_id, appointment_id, user_id (masked), message, error
Masking: mask user_id to first 3/last 2 chars by default

## Migration strategy
1. Shadow traffic and compare results
2. Dual-write for stateful ops using outbox to avoid divergence
3. Canary rollout with traffic ramp up
4. Backfill outbox and reconcile with audit jobs

## Rollback
Rollback by switching API gateway routing back to legacy endpoints and monitoring for reconciliation completions.
