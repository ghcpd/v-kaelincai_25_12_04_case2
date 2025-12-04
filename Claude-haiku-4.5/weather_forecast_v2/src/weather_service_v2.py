"""
Main Weather Service v2 - Greenfield Implementation
Implements state machine, validation, retry, and graceful degradation
"""
import uuid
import time
from typing import Dict, Any, List, Optional
from enum import Enum

from .schemas import (
    ForecastRequest, ForecastResponse, ForecastMetadata, 
    DailyForecast, ErrorResponse, StatusEnum, ErrorCodeEnum
)
from .logging_config import logger
from .resilience import ResilientWeatherClient


class ServiceState(Enum):
    """Service state machine states"""
    INITIALIZED = "initialized"
    FETCHING = "fetching"
    VALIDATING = "validating"
    TRANSFORMING = "transforming"
    RESPONDING = "responding"
    FAILED = "failed"


class ForecastOrchestrator:
    """Main orchestrator for forecast requests - implements state machine"""
    
    def __init__(self, api_client, logger_instance=None):
        self.api_client = api_client
        self.resilient_client = ResilientWeatherClient(api_client)
        self.logger = logger_instance or logger
    
    def get_forecast(self, request_dict: Dict[str, Any]) -> tuple:
        """
        Main entry point for forecast requests
        
        Args:
            request_dict: Request data {city, days, request_id, user_id, cache_override}
            
        Returns:
            Tuple of (response_dict, http_status_code)
        """
        start_time = time.perf_counter()
        state = ServiceState.INITIALIZED
        request_id = None
        
        try:
            # State: Validate request
            state = ServiceState.INITIALIZED
            request_id = request_dict.get('request_id') or str(uuid.uuid4())
            
            # Parse and validate request
            try:
                request = ForecastRequest(
                    city=request_dict['city'],
                    days=request_dict.get('days', 7),
                    request_id=request_id,
                    user_id=request_dict.get('user_id'),
                    cache_override=request_dict.get('cache_override', False)
                )
            except (KeyError, ValueError) as e:
                self.logger.log_event(request_id, "VALIDATION_FAILED", 
                                     level="WARN", error=str(e))
                return self._error_response(
                    request_id, ErrorCodeEnum.INVALID_REQUEST, str(e), 400
                )
            
            self.logger.log_request_received(
                request_id, request.city, request.days, request.user_id or "anonymous"
            )
            
            # State: Fetch from API
            state = ServiceState.FETCHING
            self.logger.log_api_call(request_id, 1, self.resilient_client.timeout_sec)
            
            try:
                raw_data, retry_count, api_latency_ms = \
                    self.resilient_client.fetch_weather(request.city)
                
                self.logger.log_api_success(
                    request_id, api_latency_ms, 
                    len(raw_data.get('daily_forecasts', []))
                )
            
            except Exception as e:
                # API call failed
                error_msg = str(e)
                self.logger.log_api_error(
                    request_id, 1, type(e).__name__, error_msg
                )
                
                if 'Circuit breaker' in error_msg:
                    return self._error_response(
                        request_id, ErrorCodeEnum.CIRCUIT_BREAKER_OPEN,
                        "Service temporarily unavailable. Retry in 30s.", 503
                    )
                else:
                    return self._error_response(
                        request_id, ErrorCodeEnum.EXTERNAL_API_UNAVAILABLE,
                        f"Failed to fetch weather: {error_msg}", 503
                    )
            
            # State: Validate data
            state = ServiceState.VALIDATING
            forecasts = raw_data.get('daily_forecasts', [])
            quality_issues = []
            
            # Check for data completeness
            if len(forecasts) < request.days:
                issue = f"only_{len(forecasts)}_of_{request.days}_days_available"
                quality_issues.append(issue)
                self.logger.log_validation_issue(request_id, issue)
            
            # Check for null temperatures
            for i, day in enumerate(forecasts[:request.days]):
                if day.get('temperature') is None:
                    issue = f"null_temperature_on_{day.get('date', 'unknown')}"
                    quality_issues.append(issue)
                    self.logger.log_validation_issue(request_id, issue)
            
            # State: Transform data
            state = ServiceState.TRANSFORMING
            processed_forecast = self._transform_forecast(
                forecasts, request.days, quality_issues, request_id
            )
            
            # State: Build response
            state = ServiceState.RESPONDING
            response_time_ms = max(1, int((time.perf_counter() - start_time) * 1000))
            
            # Determine status (success vs partial)
            if len(processed_forecast) == request.days and not quality_issues:
                status = StatusEnum.SUCCESS
                http_code = 200
            else:
                status = StatusEnum.PARTIAL
                http_code = 206
            
            metadata = ForecastMetadata(
                days_requested=request.days,
                days_returned=len(processed_forecast),
                quality_issues=quality_issues,
                retry_count=0,
                response_time_ms=response_time_ms,
                cache_hit=False,
                api_latency_ms=api_latency_ms
            )
            
            response = ForecastResponse(
                request_id=request_id,
                status=status,
                city=request.city,
                forecast=processed_forecast,
                metadata=metadata
            )
            
            self.logger.log_response_sent(
                request_id, http_code, response_time_ms, len(processed_forecast)
            )
            
            return response.to_dict(), http_code
        
        except Exception as e:
            # Unhandled error
            state = ServiceState.FAILED
            error_msg = str(e)
            safe_request_id = request_id or "unknown"
            self.logger.log_error(
                safe_request_id, "UNHANDLED_ERROR", error_msg,
                exception_type=type(e).__name__
            )
            
            return self._error_response(
                safe_request_id, ErrorCodeEnum.INTERNAL_ERROR,
                "Internal server error. Please contact support.", 500
            )
    
    def _transform_forecast(self, forecasts: List[Dict[str, Any]], 
                           days_requested: int,
                           quality_issues: List[str],
                           request_id: str) -> List[DailyForecast]:
        """Transform raw forecast data into DailyForecast objects"""
        processed = []
        
        # Safe iteration: loop only over available data
        for i in range(min(days_requested, len(forecasts))):
            day_data = forecasts[i]
            
            # Null-safe temperature handling
            temp_celsius = day_data.get('temperature')
            
            if temp_celsius is None:
                # Compensation: Mark as unavailable
                processed.append(DailyForecast(
                    date=day_data.get('date', 'unknown'),
                    temperature_c=None,
                    temperature_f=None,
                    condition=day_data.get('condition', 'unknown'),
                    humidity=day_data.get('humidity'),
                    confidence=0,
                    reason_unavailable="null_in_source_data"
                ))
            else:
                # Safe conversion
                try:
                    temp_fahrenheit = (temp_celsius * 9/5) + 32
                    processed.append(DailyForecast(
                        date=day_data.get('date', 'unknown'),
                        temperature_c=temp_celsius,
                        temperature_f=round(temp_fahrenheit, 1),
                        condition=day_data.get('condition', 'unknown'),
                        humidity=day_data.get('humidity', 0),
                        confidence=0.95
                    ))
                except (TypeError, ValueError) as e:
                    self.logger.log_validation_issue(
                        request_id, f"conversion_error_on_{day_data.get('date')}"
                    )
                    processed.append(DailyForecast(
                        date=day_data.get('date', 'unknown'),
                        temperature_c=None,
                        temperature_f=None,
                        condition='unknown',
                        confidence=0,
                        reason_unavailable="conversion_error"
                    ))
        
        return processed
    
    def _error_response(self, request_id: str, error_code: ErrorCodeEnum,
                       message: str, http_code: int) -> tuple:
        """Build error response"""
        metadata = ForecastMetadata(
            days_requested=0,
            days_returned=0,
            retry_count=0
        )
        
        response = ErrorResponse(
            request_id=request_id,
            status=StatusEnum.ERROR,
            error={
                "code": error_code.value,
                "message": message,
                "details": {}
            },
            metadata=metadata
        )
        
        return response.to_dict(), http_code
