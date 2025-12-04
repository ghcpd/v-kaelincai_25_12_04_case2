import time
import random
from typing import Dict, Any


class TransientError(Exception):
    pass


class PermanentError(Exception):
    pass


class WeatherFetcher:
    """Simulated external fetcher with configurable mock behaviours.

    Supports transient failures, timeouts and permanent failures and a simple
    circuit breaker that opens after repeated failures.
    """

    def __init__(self):
        self._mocks = {}
        self._failure_counters = {}
        self._circuit_open_until = {}

    def set_mock(self, city: str, data: Dict[str, Any], *, fail_times: int = 0, delay_ms: int = 0, permanent_fail: bool = False):
        self._mocks[city] = {
            "data": data,
            "fail_times": fail_times,
            "delay_ms": delay_ms,
            "permanent": permanent_fail
        }
        self._failure_counters[city] = 0
        self._circuit_open_until.pop(city, None)

    def fetch(self, city: str) -> Dict[str, Any]:
        mock = self._mocks.get(city)
        if not mock:
            # default synthetic response
            return self._default(city)

        now = time.time()
        # simple circuit breaker: if we opened the circuit, short-circuit
        if self._circuit_open_until.get(city, 0) > now:
            raise PermanentError("circuit-open")

        # simulate delay
        if mock.get("delay_ms", 0):
            time.sleep(mock["delay_ms"] / 1000.0)

        # simulate permanent failure
        if mock.get("permanent"):
            # open the circuit for 2 seconds
            self._circuit_open_until[city] = now + 2.0
            raise PermanentError("permanent-failure")

        # simulate transient failures for first N calls
        if self._failure_counters.get(city, 0) < mock.get("fail_times", 0):
            self._failure_counters[city] = self._failure_counters.get(city, 0) + 1
            raise TransientError("transient")

        return mock.get("data")

    def _default(self, city: str):
        return {"city": city, "daily_forecasts": [{"date": f"2025-12-{5+i:02d}", "temperature": 20 + i, "condition":"sunny", "humidity": 50} for i in range(7)]}
