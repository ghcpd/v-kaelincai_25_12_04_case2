from __future__ import annotations
import sys
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse

# Ensure project root is on path for mocks
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from .models import AppointmentRequest
from .repository import InMemoryAppointmentRepository
from .idempotency import InMemoryIdempotencyStore
from .outbox import InMemoryOutbox
from .circuit_breaker import CircuitBreaker
from .service import AppointmentService, CircuitOpenError, ReservationFailed
from .logging_utils import get_logger
from .state import OutboxStatus
from mocks.api.v2.mock_external_api import MockExternalCalendar

app = FastAPI(title="Appointment Service v2")
logger = get_logger(__name__)

_repo = InMemoryAppointmentRepository()
_idemp = InMemoryIdempotencyStore()
_outbox = InMemoryOutbox()
_cb = CircuitBreaker()
_external = MockExternalCalendar()
_service = AppointmentService(_repo, _idemp, _outbox, _external, _cb)


@app.post("/appointments")
def create_appointment(req: AppointmentRequest):
    try:
        appt = _service.create_appointment(req)
        return appt.model_dump()
    except CircuitOpenError:
        raise HTTPException(status_code=503, detail="circuit open")
    except ReservationFailed:
        raise HTTPException(status_code=502, detail="reservation failed")


@app.post("/appointments/{appointment_id}/cancel")
def cancel_appointment(appointment_id: str):
    appt = _service.cancel_appointment(appointment_id)
    return appt.model_dump()


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/outbox/dispatch")
def dispatch_outbox():
    _service.process_outbox(_external.dispatch_event)
    sent = [e.model_dump() for e in _outbox.get_pending() if e.status == OutboxStatus.SENT]
    return JSONResponse({"sent": sent})
