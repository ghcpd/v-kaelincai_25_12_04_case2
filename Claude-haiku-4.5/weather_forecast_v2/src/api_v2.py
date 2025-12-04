"""
Flask API Endpoint - v2
Greenfield replacement with improved error handling
"""
from flask import Flask, jsonify, request
from .weather_service_v2 import ForecastOrchestrator
from .logging_config import logger
import json


def create_app(api_client):
    """Factory function to create Flask app"""
    app = Flask(__name__)
    orchestrator = ForecastOrchestrator(api_client, logger)
    
    @app.route('/v2/forecast', methods=['POST'])
    def get_forecast():
        """
        Get weather forecast (v2 - improved)
        
        Request:
            POST /v2/forecast
            Content-Type: application/json
            {
              "city": "Springfield",
              "days": 7,
              "request_id": "optional-uuid"
            }
        
        Response:
            200/206 Success/Partial
            or 4xx/5xx errors
        """
        try:
            # Parse request
            if not request.is_json:
                return jsonify({
                    "request_id": request.headers.get('X-Request-ID', 'unknown'),
                    "status": "error",
                    "error": {
                        "code": "INVALID_REQUEST",
                        "message": "Content-Type must be application/json"
                    }
                }), 400
            
            request_data = request.get_json()
            
            # Extract request ID from header or body
            request_id = request.headers.get('X-Request-ID') or \
                        request_data.get('request_id')
            
            if request_id:
                request_data['request_id'] = request_id
            
            # Call orchestrator
            response_dict, status_code = orchestrator.get_forecast(request_data)
            
            return jsonify(response_dict), status_code
        
        except Exception as e:
            # Fallback error handler
            request_id = request.headers.get('X-Request-ID', 'unknown')
            logger.log_error(
                request_id, "REQUEST_HANDLER_ERROR", str(e),
                exception_type=type(e).__name__
            )
            return jsonify({
                "request_id": request_id,
                "status": "error",
                "error": {
                    "code": "INTERNAL_ERROR",
                    "message": "Internal server error"
                }
            }), 500
    
    @app.route('/v2/health', methods=['GET'])
    def health_check():
        """Health check endpoint"""
        return jsonify({"status": "healthy"}), 200
    
    @app.route('/metrics', methods=['GET'])
    def get_metrics():
        """Get service metrics"""
        circuit_status = orchestrator.resilient_client.get_circuit_breaker_status()
        return jsonify({
            "status": "ok",
            "circuit_breaker": circuit_status
        }), 200
    
    return app
