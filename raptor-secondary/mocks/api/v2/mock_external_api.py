from __future__ import annotations
import time
from typing import Optional


class MockExternalCalendar:
    def __init__(self, mode: str = "immediate_success", fail_n: int = 0, delay_seconds: float = 0.0):
        self.mode = mode
        self.fail_n = fail_n
        self.delay_seconds = delay_seconds
        self._attempts = 0

    def reserve_slot(self, appointment, timeout_seconds: Optional[float] = None):
        self._attempts += 1
        # simulate delay
        if self.delay_seconds:
            time.sleep(self.delay_seconds)
        if timeout_seconds and self.delay_seconds and self.delay_seconds > timeout_seconds:
            raise TimeoutError("reserve timeout")

        if self.mode == "immediate_success":
            return True
        if self.mode == "always_timeout":
            raise TimeoutError("reserve timeout")
        if self.mode == "always_fail":
            raise RuntimeError("reservation failed")
        if self.mode == "fail_n_then_success":
            if self._attempts <= self.fail_n:
                raise RuntimeError("reservation failed")
            return True
        return True

    def release_slot(self, appointment, timeout_seconds: Optional[float] = None):
        if self.mode == "release_fail":
            raise RuntimeError("release failed")
        return True

    def dispatch_event(self, event) -> bool:
        # For outbox dispatch simulation; always succeed
        return True
