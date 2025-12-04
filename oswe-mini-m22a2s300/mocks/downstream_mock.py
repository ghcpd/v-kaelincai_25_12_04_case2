from fastapi import FastAPI
from pydantic import BaseModel
from typing import Optional

app = FastAPI()

class CalendarEvent(BaseModel):
    appointment_id: str
    start: str
    end: str

@app.post('/calendar/create')
def create_event(event: CalendarEvent):
    # Simulate success
    return {"status": "ok", "event_id": event.appointment_id}
