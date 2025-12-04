"""
Data Schema Definitions for Weather Forecast API v2
Validates request/response structure and field constraints
"""
from dataclasses import dataclass, field, asdict
from typing import List, Dict, Any, Optional
from enum import Enum
import json
from datetime import datetime


class StatusEnum(str, Enum):
    """Response status enumeration"""
    SUCCESS = "success"
    PARTIAL = "partial"
    ERROR = "error"


class ErrorCodeEnum(str, Enum):
    """Error code enumeration"""
    INVALID_REQUEST = "INVALID_REQUEST"
    CITY_NOT_FOUND = "CITY_NOT_FOUND"
    RATE_LIMITED = "RATE_LIMITED"
    EXTERNAL_API_UNAVAILABLE = "EXTERNAL_API_UNAVAILABLE"
    TIMEOUT = "TIMEOUT"
    INTERNAL_ERROR = "INTERNAL_ERROR"
    CIRCUIT_BREAKER_OPEN = "CIRCUIT_BREAKER_OPEN"


@dataclass
class ForecastRequest:
    """Request schema with validation"""
    city: str
    days: int = 7
    request_id: Optional[str] = None
    user_id: Optional[str] = None
    cache_override: bool = False
    
    def __post_init__(self):
        """Validate fields after initialization"""
        if not self.city or len(self.city) > 100:
            raise ValueError(f"City must be 1-100 chars, got: {self.city}")
        if not 1 <= self.days <= 14:
            raise ValueError(f"Days must be 1-14, got: {self.days}")
        if self.request_id and len(self.request_id) > 128:
            raise ValueError(f"Request ID too long: {self.request_id}")


@dataclass
class DailyForecast:
    """Single day forecast with null safety"""
    date: str
    temperature_c: Optional[float] = None
    temperature_f: Optional[float] = None
    condition: str = "unknown"
    humidity: Optional[int] = None
    confidence: float = 1.0
    reason_unavailable: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dict, excluding None fields"""
        result = asdict(self)
        # Keep null fields for transparency, but mark confidence=0 for unavailable
        if self.temperature_c is None:
            result['confidence'] = 0
        return result


@dataclass
class ForecastMetadata:
    """Response metadata for observability"""
    days_requested: int
    days_returned: int
    quality_issues: List[str] = field(default_factory=list)
    retry_count: int = 0
    response_time_ms: int = 0
    cache_hit: bool = False
    api_latency_ms: int = 0
    timestamp_utc: str = field(default_factory=lambda: datetime.utcnow().isoformat() + "Z")
    
    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ForecastResponse:
    """Success response (200) or partial (206)"""
    request_id: str
    status: StatusEnum
    city: str
    forecast: List[DailyForecast]
    metadata: ForecastMetadata
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "request_id": self.request_id,
            "status": self.status.value,
            "city": self.city,
            "forecast": [f.to_dict() for f in self.forecast],
            "metadata": self.metadata.to_dict()
        }
    
    def to_json(self) -> str:
        return json.dumps(self.to_dict())


@dataclass
class ErrorDetail:
    """Error detail structure"""
    reason: str
    retry_count_attempted: int = 0
    retry_count_remaining: int = 0
    circuit_breaker_status: Optional[str] = None
    time_until_retry_ms: int = 0
    
    def to_dict(self) -> Dict[str, Any]:
        result = asdict(self)
        # Remove None values
        return {k: v for k, v in result.items() if v is not None}


@dataclass
class ErrorResponse:
    """Error response (4xx/5xx)"""
    request_id: str
    status: StatusEnum
    error: Dict[str, Any]  # {code, message, details}
    metadata: ForecastMetadata
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "request_id": self.request_id,
            "status": self.status.value,
            "error": self.error,
            "metadata": self.metadata.to_dict()
        }
    
    def to_json(self) -> str:
        return json.dumps(self.to_dict())
    
    @staticmethod
    def from_error_code(request_id: str, code: ErrorCodeEnum, message: str, 
                       retry_count: int = 0) -> "ErrorResponse":
        """Factory method to create error response"""
        metadata = ForecastMetadata(
            days_requested=0,
            days_returned=0,
            retry_count=retry_count
        )
        return ErrorResponse(
            request_id=request_id,
            status=StatusEnum.ERROR,
            error={
                "code": code.value,
                "message": message,
                "details": {}
            },
            metadata=metadata
        )
