from __future__ import annotations
import threading
from typing import List, Callable

from .models import OutboxEvent
from .state import OutboxStatus


class InMemoryOutbox:
    def __init__(self):
        self._events: List[OutboxEvent] = []
        self._lock = threading.Lock()

    def enqueue(self, event: OutboxEvent):
        with self._lock:
            self._events.append(event)

    def get_pending(self) -> List[OutboxEvent]:
        with self._lock:
            return [e for e in self._events if e.status == OutboxStatus.PENDING]

    def mark_sent(self, event_id: str):
        with self._lock:
            for e in self._events:
                if e.id == event_id:
                    e.mark_sent()
                    return e
        return None

    def mark_failed(self, event_id: str):
        with self._lock:
            for e in self._events:
                if e.id == event_id:
                    e.mark_failed()
                    return e
        return None

    def poll_and_dispatch(self, dispatcher: Callable[[OutboxEvent], bool]):
        for event in self.get_pending():
            try:
                ok = dispatcher(event)
                if ok:
                    self.mark_sent(event.id)
                else:
                    self.mark_failed(event.id)
            except Exception:
                self.mark_failed(event.id)
