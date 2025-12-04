# Compare Report - pre vs post

This document will contain results comparing legacy `issue_project` behaviour with greenfield v2 implementation.

Metrics to include: p50/p95 latency, error rates, retry counts, idempotency success rate.

Rollout guidance: shadow traffic, dual-write for stateful operations, canary percentages, rollback steps.
