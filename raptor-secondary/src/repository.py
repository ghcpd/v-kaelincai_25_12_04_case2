from __future__ import annotations
import threading
from typing import Dict, Optional, List

from .models import Appointment


class AppointmentRepository:
    def save(self, appointment: Appointment) -> Appointment:
        raise NotImplementedError

    def get(self, appointment_id: str) -> Optional[Appointment]:
        raise NotImplementedError

    def list_all(self) -> List[Appointment]:
        raise NotImplementedError


class InMemoryAppointmentRepository(AppointmentRepository):
    def __init__(self):
        self._store: Dict[str, Appointment] = {}
        self._lock = threading.Lock()

    def save(self, appointment: Appointment) -> Appointment:
        with self._lock:
            self._store[appointment.id] = appointment
            return appointment

    def get(self, appointment_id: str) -> Optional[Appointment]:
        with self._lock:
            return self._store.get(appointment_id)

    def list_all(self) -> List[Appointment]:
        with self._lock:
            return list(self._store.values())
