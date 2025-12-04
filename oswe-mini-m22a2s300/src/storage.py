import threading
from typing import Dict, Any, Optional

_DB: Dict[str, Dict[str, Any]] = {}
_LOCK = threading.Lock()


def create_appointment(record: Dict[str, Any]) -> Dict[str, Any]:
    with _LOCK:
        _DB[record['appointment_id']] = record.copy()
    return _DB[record['appointment_id']]


def get_appointment(appointment_id: str) -> Optional[Dict[str, Any]]:
    return _DB.get(appointment_id)


def delete_appointment(appointment_id: str) -> bool:
    with _LOCK:
        if appointment_id in _DB:
            del _DB[appointment_id]
            return True
        return False


def list_appointments():
    return list(_DB.values())
