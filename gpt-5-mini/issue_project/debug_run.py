import json
from src.appointment_service import AppointmentStore, AppointmentService
from src.mock_api import MockProviderAPI

def main():
    store = AppointmentStore()
    service = AppointmentService(store)
    api = MockProviderAPI(mode='immediate')

    with open('data/test_data.json') as f:
        cases = json.load(f)

    results = []
    for c in cases:
        payload = c['payload']
        try:
            avail = api.check_availability(payload.get('provider_id',''), payload.get('start_time'))
            if not avail.get('available'):
                results.append({'case': c['case'], 'status': 'provider_pending'})
                continue
            res = service.book(payload)
            results.append({'case': c['case'], 'status': 'ok', 'request_id': res['request_id']})
        except Exception as e:
            results.append({'case': c['case'], 'status': 'error', 'error': str(e)})

    print(json.dumps(results, indent=2))

if __name__ == '__main__':
    main()
