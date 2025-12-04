import json
from typing import Dict, Any

SENSITIVE_FIELDS = {'user_ssn', 'credit_card', 'password'}


def mask_sensitive(data: Dict[str, Any]) -> Dict[str, Any]:
    out = {}
    for k, v in data.items():
        if k in SENSITIVE_FIELDS:
            out[k] = '****'
        else:
            out[k] = v
    return out


def structured_log(level: str, req_id: str, appointment_id: str, payload: Dict[str, Any]) -> str:
    entry = {
        'level': level,
        'request_id': req_id,
        'appointment_id': appointment_id,
        'payload': mask_sensitive(payload)
    }
    return json.dumps(entry)
