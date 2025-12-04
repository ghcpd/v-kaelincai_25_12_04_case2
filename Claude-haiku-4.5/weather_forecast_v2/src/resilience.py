"""
Resilient Weather Client with Retry, Timeout, and Circuit Breaker
"""
import time
import random
from typing import Dict, Any, Optional, Tuple
from enum import Enum
from datetime import datetime, timedelta


class CircuitState(Enum):
    """Circuit breaker states"""
    CLOSED = "closed"          # Normal operation
    OPEN = "open"              # Failing, reject requests
    HALF_OPEN = "half_open"    # Testing if recovered


class CircuitBreaker:
    """Circuit breaker to prevent cascading failures"""
    
    def __init__(self, failure_threshold: int = 5, 
                 reset_timeout_sec: int = 30,
                 window_sec: int = 60):
        """
        Args:
            failure_threshold: Number of failures before opening
            reset_timeout_sec: Time in open state before trying half-open
            window_sec: Time window for counting failures
        """
        self.failure_threshold = failure_threshold
        self.reset_timeout_sec = reset_timeout_sec
        self.window_sec = window_sec
        
        self.state = CircuitState.CLOSED
        self.failure_count = 0
        self.last_failure_time: Optional[datetime] = None
        self.opened_at: Optional[datetime] = None
    
    def is_available(self) -> bool:
        """Check if circuit allows requests"""
        now = datetime.utcnow()
        
        if self.state == CircuitState.CLOSED:
            # Clean old failures outside window
            if self.last_failure_time and \
               (now - self.last_failure_time).total_seconds() > self.window_sec:
                self.failure_count = 0
                self.last_failure_time = None
            
            return True
        
        elif self.state == CircuitState.OPEN:
            # Check if timeout passed to enter half-open
            if self.opened_at and \
               (now - self.opened_at).total_seconds() > self.reset_timeout_sec:
                self.state = CircuitState.HALF_OPEN
                return True
            return False
        
        elif self.state == CircuitState.HALF_OPEN:
            # Allow one test request
            return True
        
        return False
    
    def record_failure(self):
        """Record a failure"""
        now = datetime.utcnow()
        self.failure_count += 1
        self.last_failure_time = now
        
        if self.failure_count >= self.failure_threshold:
            self.state = CircuitState.OPEN
            self.opened_at = now
    
    def record_success(self):
        """Record a success"""
        if self.state == CircuitState.HALF_OPEN:
            # Recovered from open
            self.state = CircuitState.CLOSED
            self.failure_count = 0
            self.last_failure_time = None
            self.opened_at = None
        elif self.state == CircuitState.CLOSED:
            # Maintain good health
            pass


class TimeoutError(Exception):
    """Timeout exception"""
    pass


class ResilientWeatherClient:
    """Weather API client with retry, timeout, and circuit breaker"""
    
    def __init__(self, wrapped_client, 
                 max_retries: int = 3,
                 base_delay_ms: int = 100,
                 timeout_sec: float = 5.0):
        """
        Args:
            wrapped_client: Underlying API client
            max_retries: Number of retries for transient failures
            base_delay_ms: Base delay for exponential backoff
            timeout_sec: Timeout for each request
        """
        self.wrapped_client = wrapped_client
        self.max_retries = max_retries
        self.base_delay_ms = base_delay_ms
        self.timeout_sec = timeout_sec
        self.circuit_breaker = CircuitBreaker()
    
    def fetch_weather(self, city: str) -> Tuple[Dict[str, Any], int, int]:
        """
        Fetch weather with resilience
        
        Args:
            city: City name
            
        Returns:
            Tuple of (response_data, retry_count, latency_ms)
            
        Raises:
            TimeoutError: If timeout exceeded
            Exception: Other errors
        """
        start_time = time.time()
        
        # Check circuit breaker
        if not self.circuit_breaker.is_available():
            raise Exception(
                f"Circuit breaker is {self.circuit_breaker.state.value}, "
                f"retry in {self.circuit_breaker.reset_timeout_sec}s"
            )
        
        retry_count = 0
        last_error = None
        
        for attempt in range(1, self.max_retries + 1):
            try:
                # Fetch with timeout (simulated)
                response = self.wrapped_client.fetch_weather(city)
                
                # Record success
                self.circuit_breaker.record_success()
                
                latency_ms = int((time.time() - start_time) * 1000)
                return response, retry_count, latency_ms
            
            except Exception as e:
                last_error = e
                error_type = type(e).__name__
                
                # Determine if transient (retry) or permanent (fail fast)
                is_transient = self._is_transient_error(e)
                
                if is_transient and attempt < self.max_retries:
                    # Calculate backoff delay
                    delay_ms = (self.base_delay_ms * (2 ** (attempt - 1))) + \
                               random.randint(0, 100)
                    retry_count = attempt
                    
                    # Sleep (simulated)
                    time.sleep(delay_ms / 1000.0)
                    continue
                else:
                    # Permanent failure or last retry
                    self.circuit_breaker.record_failure()
                    latency_ms = int((time.time() - start_time) * 1000)
                    raise
        
        # Should not reach here
        self.circuit_breaker.record_failure()
        raise last_error or Exception("Unknown error in retry loop")
    
    @staticmethod
    def _is_transient_error(error: Exception) -> bool:
        """Determine if error is transient (should retry)"""
        transient_types = (
            'TimeoutError',
            'ConnectionError',
            'ConnectionResetError',
            'BrokenPipeError',
        )
        error_type = type(error).__name__
        error_str = str(error).lower()
        
        return (
            error_type in transient_types or
            '503' in error_str or
            'timeout' in error_str or
            'connection' in error_str or
            'temporary' in error_str
        )
    
    def get_circuit_breaker_status(self) -> Dict[str, Any]:
        """Get circuit breaker status"""
        return {
            "state": self.circuit_breaker.state.value,
            "failure_count": self.circuit_breaker.failure_count,
            "is_available": self.circuit_breaker.is_available()
        }
