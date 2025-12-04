"""
Structured Logging Configuration
Provides correlation ID tracking and sensitive field masking
"""
import logging
import json
from typing import Any, Dict
from datetime import datetime


class StructuredLogger:
    """Logger with request correlation and structured output"""
    
    def __init__(self, name: str = "weather_api_v2"):
        self.logger = logging.getLogger(name)
        self.logger.setLevel(logging.DEBUG)
        
        # JSON formatter
        handler = logging.StreamHandler()
        formatter = logging.Formatter('%(message)s')
        handler.setFormatter(formatter)
        self.logger.addHandler(handler)
    
    def _mask_sensitive_fields(self, obj: Dict[str, Any]) -> Dict[str, Any]:
        """Mask sensitive fields in log data"""
        sensitive_keys = {'password', 'token', 'api_key', 'secret', 'authorization'}
        
        def _mask_dict(d):
            if not isinstance(d, dict):
                return d
            return {k: '***' if k.lower() in sensitive_keys else v 
                    for k, v in d.items()}
        
        return _mask_dict(obj)
    
    def log_event(self, request_id: str, event_type: str, 
                  level: str = "INFO", **kwargs):
        """Log structured event"""
        log_entry = {
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "request_id": request_id,
            "event_type": event_type,
            "level": level,
            **self._mask_sensitive_fields(kwargs)
        }
        
        getattr(self.logger, level.lower())(json.dumps(log_entry))
    
    def log_request_received(self, request_id: str, city: str, days: int, user_id: str = None):
        """Log incoming request"""
        self.log_event(
            request_id, "REQUEST_RECEIVED",
            city=city, days=days, user_id=user_id or "anonymous"
        )
    
    def log_api_call(self, request_id: str, attempt: int, timeout_sec: float):
        """Log external API call"""
        self.log_event(
            request_id, "API_CALL", attempt=attempt, timeout_sec=timeout_sec
        )
    
    def log_api_error(self, request_id: str, attempt: int, error_type: str, message: str):
        """Log external API error"""
        self.log_event(
            request_id, "API_ERROR", level="WARN",
            attempt=attempt, error_type=error_type, message=message
        )
    
    def log_api_success(self, request_id: str, latency_ms: int, data_points: int):
        """Log successful API response"""
        self.log_event(
            request_id, "API_SUCCESS",
            latency_ms=latency_ms, data_points=data_points
        )
    
    def log_validation_issue(self, request_id: str, issue: str):
        """Log data validation issue"""
        self.log_event(
            request_id, "VALIDATION_ISSUE", level="WARN", issue=issue
        )
    
    def log_response_sent(self, request_id: str, status_code: int, 
                         response_time_ms: int, days_returned: int):
        """Log outgoing response"""
        self.log_event(
            request_id, "RESPONSE_SENT",
            status_code=status_code, response_time_ms=response_time_ms,
            days_returned=days_returned
        )
    
    def log_error(self, request_id: str, error_code: str, message: str, 
                  exception_type: str = None, stack_trace: str = None):
        """Log error with context"""
        self.log_event(
            request_id, "ERROR", level="ERROR",
            error_code=error_code, message=message,
            exception_type=exception_type, stack_trace=stack_trace
        )


# Global logger instance
logger = StructuredLogger()
