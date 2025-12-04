from typing import Dict, Any, Optional
from src.storage import create_appointment
from src.outbox import push_event
import uuid


def handle_create_appointment(payload: Dict[str, Any], idempotency_key: Optional[str] = None) -> tuple[Dict[str, Any], int]:
    """Create appointment logic extracted from FastAPI handler so it can be
    executed in environments without FastAPI available.

    Returns (response_dict, status_code)
    """
    # generate request id
    req_id = str(uuid.uuid4())

    # Simple in-memory idempotency store is defined at app-level, but for
    # service-level tests we keep a process-local map. The app module will still
    # maintain IDEMPOTENCY for actual running server; tests can pass a mock key.
    # Here we simply honor a provided idempotency_key via a module-level map.
    # Use shared IDEMPOTENCY store so fallback client and real app share state
    from src.state import IDEMPOTENCY

    if idempotency_key and idempotency_key in IDEMPOTENCY:
        appointment_id = IDEMPOTENCY[idempotency_key]
        return {"status": "ok", "appointment_id": appointment_id}, 200

    # Create appointment id
    appointment_id = payload.get('id') or f"apt-{req_id}"

    record = {
        "appointment_id": appointment_id,
        "user_id": payload['user_id'],
        "datetime": payload['datetime'],
        "duration_minutes": payload['duration_minutes'],
        "notes": payload.get('notes')
    }

    create_appointment(record)

    if idempotency_key:
        try:
            IDEMPOTENCY[idempotency_key] = appointment_id
        except Exception:
            # IDEMPOTENCY may be a local dict; ignore if not writable in tests
            pass

    push_event({
        "id": appointment_id,
        "type": "appointment_created",
        "payload": record
    })

    return {"status": "created", "appointment_id": appointment_id}, 201
