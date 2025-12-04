from flask import Flask, jsonify, request
from .fetcher import WeatherFetcher, TransientError, PermanentError
from .processor import process_forecast
from .store import InMemoryStore
import uuid
import time


def create_app(fetcher: WeatherFetcher = None, store: InMemoryStore = None):
    app = Flask(__name__)
    app.fetcher = fetcher or WeatherFetcher()
    app.store = store or InMemoryStore()

    @app.route('/v2/weather/<city>')
    def v2_weather(city: str):
        # validate input
        try:
            days = int(request.args.get('days', '7'))
        except ValueError:
            return jsonify({"error": "invalid_days"}), 400

        if days < 1 or days > 30:
            return jsonify({"error": "days_out_of_range"}), 400

        # idempotency
        idempotency_key = request.args.get('idempotency_key')
        request_id = request.headers.get('X-Request-ID', str(uuid.uuid4()))

        if idempotency_key:
            cached = app.store.get_idempotent(idempotency_key)
            if cached:
                # attach request_id to cached copy to show correlation
                cached = dict(cached)
                cached['request_id'] = request_id
                return jsonify(cached), 200

        # resilient fetch with retries + backoff
        max_retries = 3
        attempt = 0
        backoff = 0.1
        last_exc = None
        while attempt <= max_retries:
            try:
                raw = app.fetcher.fetch(city)
                break
            except TransientError as e:
                last_exc = e
                attempt += 1
                time.sleep(backoff * (2 ** (attempt - 1)))
                continue
            except PermanentError as e:
                last_exc = e
                # Open circuit / unrecoverable
                return jsonify({"status": "error", "error": "service_unavailable", "message": str(e)}), 503
        else:
            return jsonify({"status": "error", "error": "fetch_failed", "message": str(last_exc)}), 502

        # process safely
        processed = process_forecast(raw, days)

        response = {
            "request_id": request_id,
            "status": "success",
            **processed
        }

        # choose to store idempotent response if key present
        if idempotency_key:
            app.store.set_idempotent(idempotency_key, response)

        # audit
        app.store.audit({"request_id": request_id, "city": city, "ts": time.time(), "returned_days": processed.get('returned_days')})

        return jsonify(response), 200

    @app.route('/v2/health')
    def health():
        return jsonify({"status": "ok"}), 200

    return app


if __name__ == '__main__':
    app = create_app()
    app.run(port=5050, debug=True)
