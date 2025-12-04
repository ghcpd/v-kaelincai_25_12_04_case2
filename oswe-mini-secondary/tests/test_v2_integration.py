import json
import os
import pytest

from src.app import create_app
from src.fetcher import WeatherFetcher


@pytest.fixture
def app():
    fetcher = WeatherFetcher()
    store = None
    app = create_app(fetcher=fetcher)
    return app


def load_data():
    here = os.path.dirname(__file__)
    path = os.path.join(here, '..', 'data', 'test_data.json')
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)


def test_v2_healthy_path(app):
    client = app.test_client()
    fetcher: WeatherFetcher = app.fetcher
    data = load_data()
    fetcher.set_mock('NewYork', data['NewYork'])

    resp = client.get('/v2/weather/NewYork?days=7')
    assert resp.status_code == 200
    j = resp.get_json()
    assert j['status'] == 'success'
    assert j['returned_days'] == 7
    assert j['forecast'][0]['temperature_c'] == 5
    assert j['forecast'][0]['temperature_f'] == pytest.approx(41.0)


def test_v2_missing_temperature(app):
    client = app.test_client()
    fetcher: WeatherFetcher = app.fetcher
    data = load_data()
    fetcher.set_mock('Springfield', data['Springfield'])

    resp = client.get('/v2/weather/Springfield?days=7')
    assert resp.status_code == 200
    j = resp.get_json()
    assert j['status'] == 'success'
    # returned days are 5 because mock has only 5 rows
    assert j['returned_days'] == 5
    # first two entries have null temperature and must not crash
    assert j['forecast'][0]['temperature_c'] is None
    assert j['forecast'][0]['temperature_f'] is None


def test_v2_idempotency(app):
    client = app.test_client()
    fetcher: WeatherFetcher = app.fetcher
    fetcher.set_mock('NewYork', load_data()['NewYork'])

    key = 'idem-123'
    r1 = client.get(f'/v2/weather/NewYork?days=3&idempotency_key={key}')
    assert r1.status_code == 200
    j1 = r1.get_json()

    # second identical request returns same shape and is fetched from idempotent cache
    r2 = client.get(f'/v2/weather/NewYork?days=3&idempotency_key={key}')
    assert r2.status_code == 200
    j2 = r2.get_json()
    assert j1['forecast'] == j2['forecast']


def test_v2_retry_backoff_success(app):
    client = app.test_client()
    fetcher: WeatherFetcher = app.fetcher

    # set mock to fail twice then succeed
    fetcher.set_mock('RetryVille', {'city': 'RetryVille', 'daily_forecasts': [{'date': '2025-12-05','temperature': 20}]}, fail_times=2)

    resp = client.get('/v2/weather/RetryVille?days=1')
    assert resp.status_code == 200
    j = resp.get_json()
    assert j['returned_days'] == 1


def test_v2_circuit_open_after_permanent_fail(app):
    client = app.test_client()
    fetcher: WeatherFetcher = app.fetcher
    # simulate permanent failure
    fetcher.set_mock('BrokenCity', {'city': 'BrokenCity', 'daily_forecasts': []}, permanent_fail=True)

    resp = client.get('/v2/weather/BrokenCity?days=1')
    assert resp.status_code == 503
    j = resp.get_json()
    assert j['error'] == 'service_unavailable'
