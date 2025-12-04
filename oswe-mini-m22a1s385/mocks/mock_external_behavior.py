"""
Mock helpers for external API responses used by tests.
"""
from requests.models import Response
import json


def make_response(json_obj, status=200):
    r = Response()
    r.status_code = status
    r._content = json.dumps(json_obj).encode('utf-8')
    return r


MOCKS = {
    'NewYork': make_response({
        'city': 'NewYork',
        'daily_forecasts': [
            {'date': f'2025-12-{5+i:02d}', 'temperature': 20+i, 'condition': 'sunny', 'humidity': 50}
            for i in range(7)
        ]
    }),
    'Springfield': make_response({
        'city': 'Springfield',
        'daily_forecasts': [
            {'date': '2025-12-05', 'temperature': None, 'condition': 'unknown', 'humidity': 0},
            {'date': '2025-12-06', 'temperature': None, 'condition': 'unknown', 'humidity': 0},
            {'date': '2025-12-07', 'temperature': 18, 'condition': 'cloudy', 'humidity': 65},
            {'date': '2025-12-08', 'temperature': 19, 'condition': 'rainy', 'humidity': 80},
            {'date': '2025-12-09', 'temperature': 17, 'condition': 'cloudy', 'humidity': 70}
        ]
    })
}
