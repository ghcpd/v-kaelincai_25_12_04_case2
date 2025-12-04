from enum import Enum
from typing import Dict, Set


class AppointmentState(str, Enum):
    INITIATED = "initiated"
    RESERVED = "reserved"
    CONFIRMED = "confirmed"
    CANCELLATION_PENDING = "cancellation_pending"
    CANCELLED = "cancelled"
    FAILED = "failed"


class OutboxStatus(str, Enum):
    PENDING = "pending"
    SENT = "sent"
    FAILED = "failed"


class EventType(str, Enum):
    APPOINTMENT_CREATED = "appointment.created"
    APPOINTMENT_CONFIRMED = "appointment.confirmed"
    APPOINTMENT_CANCELLED = "appointment.cancelled"
    APPOINTMENT_FAILED = "appointment.failed"


# Allowed transitions for the unified state machine
ALLOWED_TRANSITIONS: Dict[AppointmentState, Set[AppointmentState]] = {
    AppointmentState.INITIATED: {AppointmentState.RESERVED, AppointmentState.FAILED},
    AppointmentState.RESERVED: {AppointmentState.CONFIRMED, AppointmentState.CANCELLATION_PENDING, AppointmentState.FAILED},
    AppointmentState.CONFIRMED: {AppointmentState.CANCELLATION_PENDING},
    AppointmentState.CANCELLATION_PENDING: {AppointmentState.CANCELLED, AppointmentState.FAILED},
    AppointmentState.CANCELLED: set(),
    AppointmentState.FAILED: set(),
}


def can_transition(from_state: AppointmentState, to_state: AppointmentState) -> bool:
    return to_state in ALLOWED_TRANSITIONS.get(from_state, set())
