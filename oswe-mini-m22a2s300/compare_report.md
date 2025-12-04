Compare Report: Pre vs Post

Summary:
- Correctness diff: TBD
- Latency: p50/p95: TBD
- Errors/Retries: TBD

Rollout guidance:
1. Start with shadow traffic and compare against legacy system for 2 weeks.
2. Monitor idempotency collision rate, reconciliation mismatches, and retries.
3. If >0.1% of transactions require manual reconciliation, pause rollout.

Metrics to collect:
- Success rate
- Retry counts per transaction
- Circuit-breaker open events
- Median and p95 latency for critical paths
