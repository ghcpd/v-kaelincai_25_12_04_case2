import time
import httpx
from typing import Optional

class CircuitOpen(Exception):
    pass


class CalendarClient:
    def __init__(self, base_url: str, max_retries: int = 3, timeout_seconds: float = 2.0):
        self.base_url = base_url
        self.max_retries = max_retries
        self.timeout_seconds = timeout_seconds
        self._failure_count = 0
        self._circuit_open_until = 0

    def _circuit_is_open(self) -> bool:
        return time.time() < self._circuit_open_until

    def _open_circuit(self, duration: float = 10.0):
        self._circuit_open_until = time.time() + duration

    def create_event(self, appointment_id: str, start_iso: str, end_iso: str) -> dict:
        if self._circuit_is_open():
            raise CircuitOpen("Circuit is open to calendar service")

        url = f"{self.base_url}/calendar/create"
        payload = {"appointment_id": appointment_id, "start": start_iso, "end": end_iso}

        backoff = 0.1
        for attempt in range(1, self.max_retries + 1):
            try:
                with httpx.Client(timeout=self.timeout_seconds) as client:
                    r = client.post(url, json=payload)
                    r.raise_for_status()
                    self._failure_count = 0
                    return r.json()
            except (httpx.RequestError, httpx.HTTPStatusError, httpx.TimeoutException) as e:
                self._failure_count += 1
                backoff *= 2
                time.sleep(backoff)
                # On repeated failures, open circuit
                if self._failure_count >= self.max_retries:
                    self._open_circuit(duration=30.0)
                    raise
        raise Exception("unhandled calendar error")
