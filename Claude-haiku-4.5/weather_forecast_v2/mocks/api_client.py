"""
Mock Weather API Client for Testing
Simulates various error scenarios
"""
from typing import Dict, Any, Optional
import json


class MockWeatherAPIClient:
    """Mock client that simulates various API behaviors"""
    
    def __init__(self):
        self.mock_responses = {}
        self.call_count = 0
        self.fail_until_attempt = 0  # For simulating transient failures
    
    def set_mock_response(self, city: str, response: Dict[str, Any]):
        """Set mock response for a city"""
        self.mock_responses[city] = response
    
    def set_transient_failure(self, attempts: int):
        """Simulate transient failures for N attempts"""
        self.fail_until_attempt = attempts
        self.call_count = 0
    
    def fetch_weather(self, city: str) -> Dict[str, Any]:
        """Fetch weather data"""
        self.call_count += 1
        
        # Simulate transient failure
        if self.call_count <= self.fail_until_attempt:
            raise ConnectionError(f"Simulated transient failure (attempt {self.call_count})")
        
        # Return mock response
        if city in self.mock_responses:
            return self.mock_responses[city]
        
        # Default response for unknown cities
        return {
            "city": city,
            "daily_forecasts": [
                {
                    "date": f"2025-12-{5+i:02d}",
                    "temperature": 20 + i,
                    "condition": "sunny",
                    "humidity": 50
                }
                for i in range(7)
            ]
        }
    
    def reset(self):
        """Reset mock client state"""
        self.call_count = 0
        self.fail_until_attempt = 0
        self.mock_responses = {}
