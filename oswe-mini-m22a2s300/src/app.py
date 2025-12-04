from fastapi import FastAPI, HTTPException, Header, Request
from pydantic import BaseModel, Field
from typing import Optional

app = FastAPI()

# Simple in-memory stores for prototype / tests
from src.state import APPOINTMENTS, IDEMPOTENCY

class AppointmentCreate(BaseModel):
    id: Optional[str] = Field(None, description="Client-assigned appointment id")
    user_id: str = Field(..., min_length=1)
    datetime: str = Field(..., description="ISO8601 timestamp")
    duration_minutes: int = Field(..., ge=5, le=480)
    notes: Optional[str] = Field(None, max_length=1000)

@app.post('/appointments')
def create_appointment(payload: AppointmentCreate, idempotency_key: Optional[str] = Header(None)):
    """Create appointment with idempotency support (delegates to service layer)"""
    from src.service import handle_create_appointment
    resp, status = handle_create_appointment(payload.dict(), idempotency_key)
    return resp, status

@app.get('/health')
def health_check():
    return {"status": "healthy"}
