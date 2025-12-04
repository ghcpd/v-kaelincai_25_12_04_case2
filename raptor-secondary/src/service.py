from __future__ import annotations
import time
from typing import Callable, Optional

from .models import AppointmentRequest, Appointment, OutboxEvent
from .repository import AppointmentRepository
from .idempotency import InMemoryIdempotencyStore
from .outbox import InMemoryOutbox
from .state import AppointmentState, EventType
from .circuit_breaker import CircuitBreaker
from .logging_utils import get_logger, log_structured


class CircuitOpenError(Exception):
    pass


class ReservationFailed(Exception):
    pass


class AppointmentService:
    def __init__(
        self,
        repo: AppointmentRepository,
        idempotency_store: InMemoryIdempotencyStore,
        outbox: InMemoryOutbox,
        external_client: "ExternalCalendarClient",
        circuit_breaker: CircuitBreaker,
        max_attempts: int = 3,
        backoff_base_seconds: float = 0.01,
    ):
        self.repo = repo
        self.idempotency_store = idempotency_store
        self.outbox = outbox
        self.external_client = external_client
        self.circuit_breaker = circuit_breaker
        self.max_attempts = max_attempts
        self.backoff_base_seconds = backoff_base_seconds
        self.logger = get_logger(__name__)

    def create_appointment(self, req: AppointmentRequest, request_id: Optional[str] = None) -> Appointment:
        op = "create_appointment"
        # idempotency check first
        rec = self.idempotency_store.get(req.idempotency_key, op)
        if rec:
            existing = self.repo.get(rec.appointment_id)
            if existing:
                log_structured(
                    self.logger,
                    "info",
                    "idempotent-return",
                    request_id=request_id,
                    appointment_id=existing.id,
                    idempotency_key=req.idempotency_key,
                )
                return existing

        if not self.circuit_breaker.allow():
            log_structured(self.logger, "error", "circuit-open", request_id=request_id)
            raise CircuitOpenError("circuit open")

        appointment = Appointment(request=req)
        self.repo.save(appointment)
        log_structured(self.logger, "info", "appointment-initiated", request_id=request_id, appointment_id=appointment.id)

        # Reserve slot with retries
        reserved = False
        for attempt in range(1, self.max_attempts + 1):
            appointment.attempts = attempt
            try:
                self.external_client.reserve_slot(appointment, timeout_seconds=0.1 if request_id else 0.2)
                reserved = True
                self.circuit_breaker.record_success()
                break
            except TimeoutError:
                self.circuit_breaker.record_failure()
                log_structured(
                    self.logger,
                    "warning",
                    "reserve-timeout",
                    request_id=request_id,
                    appointment_id=appointment.id,
                    attempt=attempt,
                )
            except Exception as ex:
                self.circuit_breaker.record_failure()
                log_structured(
                    self.logger,
                    "error",
                    "reserve-exception",
                    request_id=request_id,
                    appointment_id=appointment.id,
                    attempt=attempt,
                    error=str(ex),
                )
            if attempt < self.max_attempts:
                time.sleep(self.backoff_base_seconds * (2 ** (attempt - 1)))

        if not reserved:
            appointment.state = AppointmentState.FAILED
            appointment.bump_version()
            self.repo.save(appointment)
            # compensation (no reservation succeeded, so just record failure)
            event = OutboxEvent(
                appointment_id=appointment.id,
                type=EventType.APPOINTMENT_FAILED,
                payload={"reason": "reservation_failed"},
            )
            self.outbox.enqueue(event)
            log_structured(
                self.logger,
                "error",
                "appointment-failed",
                request_id=request_id,
                appointment_id=appointment.id,
                reason="reservation_failed",
            )
            raise ReservationFailed("could not reserve slot")

        # Update state to reserved
        appointment.state = AppointmentState.RESERVED
        appointment.bump_version()
        self.repo.save(appointment)
        self.outbox.enqueue(
            OutboxEvent(
                appointment_id=appointment.id,
                type=EventType.APPOINTMENT_CREATED,
                payload={"state": appointment.state},
            )
        )

        # Confirm immediately (for this simplified flow)
        appointment.state = AppointmentState.CONFIRMED
        appointment.bump_version()
        self.repo.save(appointment)
        self.outbox.enqueue(
            OutboxEvent(
                appointment_id=appointment.id,
                type=EventType.APPOINTMENT_CONFIRMED,
                payload={"state": appointment.state},
            )
        )
        log_structured(
            self.logger,
            "info",
            "appointment-confirmed",
            request_id=request_id,
            appointment_id=appointment.id,
        )

        # Write idempotency record
        self.idempotency_store.get_or_set(req.idempotency_key, op, appointment)

        return appointment

    def cancel_appointment(self, appointment_id: str, request_id: Optional[str] = None) -> Appointment:
        appt = self.repo.get(appointment_id)
        if not appt:
            raise ValueError("not found")
        if appt.state in (AppointmentState.CANCELLED, AppointmentState.FAILED):
            return appt
        # transition to cancellation pending
        appt.state = AppointmentState.CANCELLATION_PENDING
        appt.bump_version()
        self.repo.save(appt)
        # call external to release
        try:
            self.external_client.release_slot(appt, timeout_seconds=0.1)
            appt.state = AppointmentState.CANCELLED
            appt.bump_version()
            self.repo.save(appt)
            self.outbox.enqueue(
                OutboxEvent(
                    appointment_id=appt.id,
                    type=EventType.APPOINTMENT_CANCELLED,
                    payload={"state": appt.state},
                )
            )
            log_structured(self.logger, "info", "appointment-cancelled", request_id=request_id, appointment_id=appt.id)
        except Exception as ex:
            appt.state = AppointmentState.FAILED
            appt.bump_version()
            self.repo.save(appt)
            self.outbox.enqueue(
                OutboxEvent(
                    appointment_id=appt.id,
                    type=EventType.APPOINTMENT_FAILED,
                    payload={"reason": "cancel_failed", "error": str(ex)},
                )
            )
            log_structured(self.logger, "error", "cancel-failed", request_id=request_id, appointment_id=appt.id, error=str(ex))
        return appt

    def process_outbox(self, dispatcher: Callable[[OutboxEvent], bool]):
        self.outbox.poll_and_dispatch(dispatcher)
