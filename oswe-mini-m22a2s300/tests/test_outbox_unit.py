import time
import pytest
from src.outbox import push_event, pop_events_batch, remove_event
from src.calendar_client import CalendarClient, CircuitOpen


def test_outbox_push_and_pop():
    push_event({"id":"evt-1","type":"appointment_created","payload":{}})
    batch = pop_events_batch()
    assert any(e['id']=='evt-1' for e in batch)


def test_calendar_client_retries_and_opens_circuit(monkeypatch):
    calls = {'count': 0}

    def failing_post(self, *args, **kwargs):
        calls['count'] += 1
        import httpx
        raise httpx.RequestError("downstream failure")

    client = CalendarClient(base_url="http://example.invalid", max_retries=2, timeout_seconds=0.01)
    # Monkeypatch httpx.Client.post to simulate failures
    import httpx

    class DummyResponse:
        def raise_for_status(self):
            return
        def json(self):
            return {"status":"ok"}

    class DummyClient:
        def __enter__(self):
            return self
        def __exit__(self, exc_type, exc, tb):
            return False
        def post(self, *args, **kwargs):
            return failing_post(self, *args, **kwargs)

    monkeypatch.setattr(httpx, 'Client', lambda timeout: DummyClient())

    with pytest.raises(Exception):
        client.create_event('a1','2025-12-10T09:00Z','2025-12-10T09:30Z')

    # After failures, circuit should be open and raise CircuitOpen
    with pytest.raises(CircuitOpen):
        client.create_event('a1','2025-12-10T09:00Z','2025-12-10T09:30Z')


def test_circuit_allows_call_after_cooldown(monkeypatch):
    # Ensure that after circuit cooldown, calls are allowed again
    client = CalendarClient(base_url="http://example.invalid", max_retries=1, timeout_seconds=0.01)
    # Force open circuit
    client._open_circuit(duration=0.5)
    with pytest.raises(CircuitOpen):
        client.create_event('a1','s','e')
    # Wait for cooldown
    time.sleep(0.6)
    # Now monkeypatch to succeed
    import httpx
    class SuccessClient:
        def __enter__(self):
            return self
        def __exit__(self, exc_type, exc, tb):
            return False
        def post(self, *args, **kwargs):
            class R:
                def raise_for_status(self):
                    return
                def json(self):
                    return {"status":"ok"}
            return R()
    monkeypatch.setattr(httpx, 'Client', lambda timeout: SuccessClient())
    res = client.create_event('a2','s','e')
    assert res['status']=='ok'
