import uuid
import time
from typing import Dict, Any, Optional

class AppointmentStore:
    def __init__(self):
        self._store: Dict[str, Dict[str, Any]] = {}

    def create(self, appointment: Dict[str, Any]) -> Dict[str, Any]:
        request_id = appointment.get('request_id') or str(uuid.uuid4())
        appointment['request_id'] = request_id
        appointment['status'] = 'created'
        appointment['created_at'] = time.time()
        self._store[request_id] = appointment.copy()
        return self._store[request_id]

    def get(self, request_id: str) -> Optional[Dict[str, Any]]:
        return self._store.get(request_id)

    def update_status(self, request_id: str, status: str) -> bool:
        if request_id in self._store:
            self._store[request_id]['status'] = status
            self._store[request_id]['updated_at'] = time.time()
            return True
        return False


class AppointmentService:
    def __init__(self, store: AppointmentStore):
        self.store = store

    def book(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        # Basic validation
        required = ['patient_id', 'provider_id', 'start_time']
        for r in required:
            if r not in payload:
                raise ValueError(f"missing {r}")

        # Idempotency key handling
        idempotency_key = payload.get('idempotency_key')
        if idempotency_key:
            existing = self.store.get(idempotency_key)
            if existing:
                return existing

        appointment = {
            'patient_id': payload['patient_id'],
            'provider_id': payload['provider_id'],
            'start_time': payload['start_time'],
            'notes': payload.get('notes'),
        }
        if idempotency_key:
            appointment['request_id'] = idempotency_key

        created = self.store.create(appointment)
        return created
