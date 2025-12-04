from __future__ import annotations
from datetime import datetime, timezone
from typing import Optional, Dict, Any
from pydantic import BaseModel, Field, ConfigDict
import uuid

from .state import AppointmentState, EventType, OutboxStatus


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class AppointmentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    idempotency_key: str = Field(..., min_length=1, max_length=64)
    customer_id: str = Field(..., min_length=1, max_length=64)
    slot_start: datetime
    duration_minutes: int = Field(..., gt=0, le=480)
    notes: Optional[str] = Field(None, max_length=1024)
    metadata: Optional[Dict[str, Any]] = None


class Appointment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    request: AppointmentRequest
    state: AppointmentState = AppointmentState.INITIATED
    version: int = 0
    attempts: int = 0
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)

    def bump_version(self):
        self.version += 1
        self.updated_at = utcnow()


class OutboxEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    appointment_id: str
    type: EventType
    payload: Dict[str, Any]
    status: OutboxStatus = OutboxStatus.PENDING
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)

    def mark_sent(self):
        self.status = OutboxStatus.SENT
        self.updated_at = utcnow()

    def mark_failed(self):
        self.status = OutboxStatus.FAILED
        self.updated_at = utcnow()


class IdempotencyRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str
    operation: str
    response_hash: str
    appointment_id: str
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)
