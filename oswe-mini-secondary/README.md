# oswe-mini-secondary — Weather Forecast v2 PoC

This is a small PoC demonstrating a redesigned weather forecast microservice with defensive processing, idempotency, retry/backoff and simple circuit-breaker behavior.

How to run tests (Windows PowerShell):

```powershell
cd oswe-mini-secondary
python -m pip install -r requirements.txt
.\run_tests.ps1
```

On Unix-like systems:

```bash
cd oswe-mini-secondary
pip install -r requirements.txt
./run_tests.sh
```

Artifacts generated:
- results_post.txt — pytest output snapshot
- data/test_data.json — test fixtures
