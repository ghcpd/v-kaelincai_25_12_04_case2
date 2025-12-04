import time
from typing import Any, Dict


class InMemoryStore:
    """A tiny in-memory store for idempotency and audit (PoC only)."""

    def __init__(self):
        self._idempotency = {}  # idempotency_key -> (timestamp, response)
        self._audit = []

    def get_idempotent(self, key: str):
        entry = self._idempotency.get(key)
        if not entry:
            return None
        ts, resp = entry
        # TTL of 24 hours for stored idempotent responses
        if ts + 24 * 3600 < time.time():
            self._idempotency.pop(key, None)
            return None
        return resp

    def set_idempotent(self, key: str, response: Any):
        self._idempotency[key] = (time.time(), response)

    def audit(self, entry: Dict[str, Any]):
        self._audit.append(entry)

    def metrics(self):
        return {
            "idempotent_cached": len(self._idempotency),
            "audit_count": len(self._audit),
        }
