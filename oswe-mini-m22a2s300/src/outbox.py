import threading
import time
from typing import List, Dict, Any

_QUEUE: List[Dict[str, Any]] = []
_LOCK = threading.Lock()


def push_event(event: Dict[str, Any]):
    with _LOCK:
        event['created_at'] = time.time()
        event['attempts'] = 0
        _QUEUE.append(event.copy())


def pop_events_batch(batch_size: int = 10) -> List[Dict[str, Any]]:
    with _LOCK:
        batch = _QUEUE[:batch_size]
        # mark popped (but keep in queue until processed)
        return [e.copy() for e in batch]


def remove_event(event_id: str):
    with _LOCK:
        idx = next((i for i,e in enumerate(_QUEUE) if e.get('id')==event_id), None)
        if idx is not None:
            _QUEUE.pop(idx)
