from __future__ import annotations
import hashlib
import threading
from datetime import datetime, timedelta, timezone
from typing import Dict, Tuple, Optional

from .models import IdempotencyRecord, Appointment


class InMemoryIdempotencyStore:
    def __init__(self, ttl_seconds: int = 3600):
        self.ttl = timedelta(seconds=ttl_seconds)
        self._store: Dict[Tuple[str, str], IdempotencyRecord] = {}
        self._lock = threading.Lock()

    def _hash_response(self, appointment: Appointment) -> str:
        data = appointment.model_dump_json()
        return hashlib.sha256(data.encode("utf-8")).hexdigest()

    def get_or_set(self, key: str, operation: str, appointment: Appointment) -> IdempotencyRecord:
        now = datetime.now(timezone.utc)
        with self._lock:
            rec = self._store.get((key, operation))
            if rec:
                # Return existing if not expired
                if now - rec.created_at <= self.ttl:
                    return rec
                else:
                    self._store.pop((key, operation), None)
            # create new record
            rec = IdempotencyRecord(
                key=key,
                operation=operation,
                response_hash=self._hash_response(appointment),
                appointment_id=appointment.id,
            )
            self._store[(key, operation)] = rec
            return rec

    def clear_expired(self):
        now = datetime.now(timezone.utc)
        with self._lock:
            expired_keys = [k for k, v in self._store.items() if now - v.created_at > self.ttl]
            for k in expired_keys:
                self._store.pop(k, None)

    def get(self, key: str, operation: str) -> Optional[IdempotencyRecord]:
        now = datetime.now(timezone.utc)
        rec = self._store.get((key, operation))
        if rec and now - rec.created_at <= self.ttl:
            return rec
        return None
