import time
import random
from typing import Dict, Any

class MockProviderAPI:
    """Simulates provider availability API with immediate/pending/delayed responses."""
    def __init__(self, mode: str = 'immediate'):
        self.mode = mode

    def check_availability(self, provider_id: str, start_time: str) -> Dict[str, Any]:
        if self.mode == 'immediate':
            return {'available': True, 'provider_id': provider_id}
        if self.mode == 'delayed':
            time.sleep(0.5 + random.random()*0.5)
            return {'available': True, 'provider_id': provider_id}
        if self.mode == 'pending':
            # pending indicates eventual consistency: not immediately available
            return {'available': False, 'reason': 'pending'}
        return {'available': False, 'reason': 'unknown mode'}
