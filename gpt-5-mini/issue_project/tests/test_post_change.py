import json
import time
from src.appointment_service import AppointmentStore, AppointmentService
from src.mock_api import MockProviderAPI

def load_cases():
    with open('data/test_data.json') as f:
        return json.load(f)

def test_integration_run(tmp_path):
    store = AppointmentStore()
    service = AppointmentService(store)
    api = MockProviderAPI(mode='immediate')

    cases = load_cases()
    results = []
    for c in cases:
        payload = c['payload']
        try:
            # simulate provider availability check
            avail = api.check_availability(payload.get('provider_id',''), payload.get('start_time'))
            if not avail.get('available'):
                results.append({'case': c['case'], 'status': 'provider_pending'})
                continue
            res = service.book(payload)
            results.append({'case': c['case'], 'status': 'ok', 'request_id': res['request_id']})
        except Exception as e:
            results.append({'case': c['case'], 'status': 'error', 'error': str(e)})

    out = tmp_path / 'results_post.json'
    out.write_text(json.dumps(results, indent=2))

    # Basic assertions
    ok_cases = [r for r in results if r['status']=='ok']
    assert any(r['case']=='healthy_path' for r in ok_cases)
    assert any(r['case']=='idempotent_repeat' for r in ok_cases)
