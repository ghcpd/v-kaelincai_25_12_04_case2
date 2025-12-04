import os
import sys
import json
import time
from pathlib import Path
import statistics

import pytest

# Ensure project root is on sys.path
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.repository import InMemoryAppointmentRepository
from src.idempotency import InMemoryIdempotencyStore
from src.outbox import InMemoryOutbox
from src.circuit_breaker import CircuitBreaker
from src.service import AppointmentService
from mocks.api.v2.mock_external_api import MockExternalCalendar


@pytest.fixture()
def service_factory():
    def _factory(mode="immediate_success", fail_n=0, delay_seconds=0.0):
        repo = InMemoryAppointmentRepository()
        idemp = InMemoryIdempotencyStore(ttl_seconds=3600)
        outbox = InMemoryOutbox()
        cb = CircuitBreaker(failure_threshold=2, recovery_timeout=1)
        external = MockExternalCalendar(mode=mode, fail_n=fail_n, delay_seconds=delay_seconds)
        service = AppointmentService(repo, idemp, outbox, external, cb, max_attempts=3, backoff_base_seconds=0.01)
        return service, repo, idemp, outbox, cb, external
    return _factory


# --- Result collection ---
TEST_RESULTS = {}


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_protocol(item, nextitem):
    start = time.time()
    outcome = yield
    duration = time.time() - start
    nodeid = item.nodeid
    if nodeid not in TEST_RESULTS:
        TEST_RESULTS[nodeid] = {}
    TEST_RESULTS[nodeid]["duration_s"] = duration


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    nodeid = report.nodeid
    if nodeid not in TEST_RESULTS:
        TEST_RESULTS[nodeid] = {}
    if report.when == "call":
        TEST_RESULTS[nodeid]["outcome"] = report.outcome
        if report.failed:
            TEST_RESULTS[nodeid]["longrepr"] = str(report.longrepr)


@pytest.hookimpl(tryfirst=True)
def pytest_sessionfinish(session, exitstatus):
    results_dir = ROOT / "results"
    results_dir.mkdir(exist_ok=True)
    durations = [v.get("duration_s", 0) for v in TEST_RESULTS.values()]
    if durations:
        sorted_d = sorted(durations)
        n = len(sorted_d)
        p50 = statistics.median(sorted_d)
        p95_index = min(n - 1, int(0.95 * (n - 1)))
        p95 = sorted_d[p95_index]
    else:
        p50 = p95 = 0
    summary = {
        "total_tests": len(TEST_RESULTS),
        "pass_count": sum(1 for v in TEST_RESULTS.values() if v.get("outcome") == "passed"),
        "fail_count": sum(1 for v in TEST_RESULTS.values() if v.get("outcome") == "failed"),
        "p50_duration_s": p50,
        "p95_duration_s": p95,
        "tests": TEST_RESULTS,
    }
    out_file = results_dir / "results_post.json"
    out_file.write_text(json.dumps(summary, indent=2))
