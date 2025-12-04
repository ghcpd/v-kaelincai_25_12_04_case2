# compare_report.md

This document compares legacy `issue_project` behavior with the v2 PoC results produced under `oswe-mini-secondary`.

Summary of test results (artifacts are in `results/`):

| Run | tests run | passed | failed | notes |
|-----|-----------:|-------:|------:|-------|
| pre-change (legacy) | 8 | 7 | 1 | Failing test: Springfield returns 500 on null temperature (see results_pre.json) |
| post-change (v2 PoC) | 5 | 5 | 0 | All PoC integration tests passed; v2 returns partial results for missing data, supports idempotency and retry/backoff |

Key metrics (derived):
- Legacy success rate: 7/8 = 87.5%
- v2 PoC success rate: 5/5 = 100%

Behavioral improvements in v2 PoC:
- Null temperature handling: service returns `temperature_c: null` and `temperature_f: null` while still returning success and partial results, instead of failing with 500;
- Defensive bounds: requesting more days than available returns a partial forecast rather than an IndexError crash;
- Idempotency: `idempotency_key` stores responses and returns cached responses for repeated requests;
- Resilience: fetcher retries transient errors and fails fast for permanent errors (503), avoiding 500 internal errors leaking stack traces.

Rollout guidance:
- Run PoC service in shadow mode for live traffic and collect comparison metrics for errors, latencies, and returned data correctness.
- Increase coverage for edge-cases using synthetic and historical data in the persisted store.

