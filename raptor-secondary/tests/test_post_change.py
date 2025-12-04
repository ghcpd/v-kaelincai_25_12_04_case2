import pytest

from src.models import AppointmentRequest
from src.state import AppointmentState, EventType
from src.service import CircuitOpenError, ReservationFailed


def _make_request(idempotency_key: str = "idem-1", customer_id: str = "cust-1"):
    from datetime import datetime, timezone, timedelta

    return AppointmentRequest(
        idempotency_key=idempotency_key,
        customer_id=customer_id,
        slot_start=datetime.now(timezone.utc) + timedelta(hours=1),
        duration_minutes=30,
        notes="checkup",
    )


def test_healthy_path(service_factory):
    service, repo, idemp, outbox, cb, external = service_factory(mode="immediate_success")
    req = _make_request()
    appt = service.create_appointment(req, request_id="req-healthy")
    assert appt.state == AppointmentState.CONFIRMED
    assert len(outbox.get_pending()) == 2  # created + confirmed


def test_idempotency_returns_same_appointment(service_factory):
    service, repo, idemp, outbox, cb, external = service_factory(mode="immediate_success")
    req = _make_request(idempotency_key="idem-x")
    appt1 = service.create_appointment(req, request_id="req-1")
    appt2 = service.create_appointment(req, request_id="req-2")
    assert appt1.id == appt2.id
    # ensure idempotency did not enqueue more events (still 2)
    assert len(outbox.get_pending()) == 2


def test_retry_with_backoff_eventually_succeeds(service_factory):
    service, repo, idemp, outbox, cb, external = service_factory(mode="fail_n_then_success", fail_n=2)
    req = _make_request(idempotency_key="idem-retry")
    appt = service.create_appointment(req, request_id="req-retry")
    assert appt.state == AppointmentState.CONFIRMED
    assert appt.attempts == 3


def test_timeout_opens_circuit(service_factory):
    service, repo, idemp, outbox, cb, external = service_factory(mode="always_timeout", delay_seconds=0.2)
    req = _make_request(idempotency_key="idem-timeout")
    with pytest.raises(ReservationFailed):
        service.create_appointment(req, request_id="req-timeout")
    # circuit should be open after threshold failures
    exc_req = _make_request(idempotency_key="idem-timeout-2")
    with pytest.raises(CircuitOpenError):
        service.create_appointment(exc_req, request_id="req-timeout-2")


def test_compensation_and_outbox_on_failure(service_factory):
    service, repo, idemp, outbox, cb, external = service_factory(mode="always_fail")
    req = _make_request(idempotency_key="idem-fail")
    with pytest.raises(ReservationFailed):
        service.create_appointment(req, request_id="req-fail")
    # appointment should be marked failed
    appt = repo.list_all()[0]
    assert appt.state == AppointmentState.FAILED
    # outbox should contain a failed event
    events = outbox.get_pending()
    assert any(e.type == EventType.APPOINTMENT_FAILED for e in events)


def test_outbox_dispatch_marks_sent(service_factory):
    service, repo, idemp, outbox, cb, external = service_factory(mode="immediate_success")
    req = _make_request(idempotency_key="idem-dispatch")
    appt = service.create_appointment(req, request_id="req-dispatch")
    # dispatch
    service.process_outbox(external.dispatch_event)
    from src.state import OutboxStatus

    assert all(e.status == OutboxStatus.SENT for e in outbox._events)
