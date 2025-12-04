import time
import json
from src.outbox import pop_events_batch, remove_event
from src.calendar_client import CalendarClient, CircuitOpen

RESULTS = {"processed": [], "metrics": {"success": 0, "fail": 0, "retries": 0}}


def process_once(base_url: str = 'http://localhost:8001'):
    batch = pop_events_batch(50)
    cc = CalendarClient(base_url=base_url)
    for event in batch:
        start = time.time()
        try:
            payload = event['payload']
            appointment_id = event['id']
            # For simplicity assume appointment payload has datetime and duration
            start_iso = payload['datetime']
            # compute end by naive minutes add for demo
            end_iso = start_iso
            res = cc.create_event(appointment_id, start_iso, end_iso)
            duration = time.time() - start
            RESULTS['processed'].append({'id': appointment_id, 'status': 'ok', 'duration': duration})
            RESULTS['metrics']['success'] += 1
            # remove_event(event['id'])
        except CircuitOpen:
            RESULTS['processed'].append({'id': event['id'], 'status': 'circuit_open'})
            RESULTS['metrics']['fail'] += 1
        except Exception as e:
            RESULTS['processed'].append({'id': event['id'], 'status': 'error', 'error': str(e)})
            RESULTS['metrics']['fail'] += 1


def dump_results(path: str = 'results/results_post.json'):
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(RESULTS, f, indent=2)


if __name__ == '__main__':
    process_once()
    dump_results()
    print('Processed events:', len(RESULTS['processed']))
