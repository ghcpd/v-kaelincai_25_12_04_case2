import unittest
from unittest.mock import patch
import json
from src.v2_weather_service import WeatherServiceV2
from mocks.mock_external_behavior import MOCKS, make_response
import requests
from src.utils import mask_sensitive


class TestWeatherServiceV2(unittest.TestCase):
    def setUp(self):
        # point to fake external base URL (requests will be patched)
        self.svc = WeatherServiceV2('http://mock-external')

    def test_normal_path_returns_ok(self):
        payload = {'city': 'NewYork', 'days': 7}
        with patch('requests.get') as mock_get:
            mock_get.return_value = MOCKS['NewYork']
            res = self.svc.get_forecast(payload)
            self.assertEqual(res['city'], 'NewYork')
            self.assertEqual(len(res['forecast']), 7)
            self.assertEqual(res['status'], 'success')

    def test_null_temperatures_handled(self):
        payload = {'city': 'Springfield', 'days': 7}
        with patch('requests.get') as mock_get:
            mock_get.return_value = MOCKS['Springfield']
            res = self.svc.get_forecast(payload)
            # Should not raise; missing temps should be None in forecast
            temps = [d['temperature_c'] for d in res['forecast']]
            self.assertIn(None, temps)

    def test_partial_days_returned_with_warning(self):
        payload = {'city': 'Springfield', 'days': 7}
        with patch('requests.get') as mock_get:
            mock_get.return_value = MOCKS['Springfield']
            res = self.svc.get_forecast(payload)
            # Only 5 days exist
            self.assertTrue(len(res['forecast']) < 7)

    def test_idempotency_cached_response(self):
        payload = {'city': 'NewYork', 'days': 7, 'request_id': 'abc123'}
        with patch('requests.get') as mock_get:
            mock_get.return_value = MOCKS['NewYork']
            res1 = self.svc.get_forecast(payload)
            # second call should be served from cache; patch still present but not called again
            mock_get.return_value = make_response({'city': 'NewYork', 'daily_forecasts': []})
            res2 = self.svc.get_forecast(payload)
            self.assertEqual(res1, res2)

    def test_retry_and_circuit_breaker(self):
        payload = {'city': 'RetryVille', 'days': 3}
        # Simulate initial failures then success
        def side_effect(url, timeout):
            # count attempts by attaching attribute
            side_effect.attempts = getattr(side_effect, 'attempts', 0) + 1
            if side_effect.attempts < 2:
                raise requests.exceptions.ConnectTimeout()
            return make_response({'city': 'RetryVille', 'daily_forecasts': [ {'date':'2025-12-05','temperature':10,'condition':'sunny','humidity':10} ]})

        with patch('requests.get', side_effect=side_effect) as mock_get:
            res = self.svc.get_forecast(payload)
            self.assertEqual(res['city'], 'RetryVille')
            self.assertEqual(len(res['forecast']), 1)

    def test_outbox_and_flush(self):
        payload = {'city': 'NewYork', 'days': 7, 'request_id': 'outbox-1'}
        with patch('requests.get') as mock_get:
            mock_get.return_value = MOCKS['NewYork']
            res = self.svc.get_forecast(payload)
            self.assertEqual(res['request_id'], 'outbox-1')
            # outbox should have one message
            self.assertEqual(len(self.svc._outbox), 1)
            flushed = self.svc.flush_outbox()
            self.assertEqual(flushed, 1)
            self.assertEqual(len(self.svc._outbox), 0)

    def test_timeout_propagation_and_circuit_open(self):
        payload = {'city': 'SlowVille', 'days': 1}

        def always_timeout(url, timeout):
            raise requests.exceptions.ReadTimeout()

        with patch('requests.get', side_effect=always_timeout):
            # After repeated timeouts the circuit breaker may open and tenacity will raise a RetryError
            from tenacity import RetryError
            with self.assertRaises(RetryError):
                self.svc.get_forecast(payload)

    def test_mask_sensitive_util(self):
        # expected mask count is len - left - right = 9 - 3 - 2 = 4
        self.assertEqual(mask_sensitive('user12345'), 'use****45')
        self.assertEqual(mask_sensitive('ab'), '**')


if __name__ == '__main__':
    unittest.main(verbosity=2)
