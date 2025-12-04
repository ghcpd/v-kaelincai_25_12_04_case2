from typing import Dict, Any, List


def celsius_to_fahrenheit(celsius: float | None) -> float | None:
    if celsius is None:
        return None
    return (celsius * 9.0 / 5.0) + 32.0


def process_forecast(raw: Dict[str, Any], days: int) -> Dict[str, Any]:
    forecasts = raw.get("daily_forecasts", []) or []
    processed: List[Dict[str, Any]] = []

    for day in forecasts[:days]:
        temp_c = day.get("temperature")
        temp_f = celsius_to_fahrenheit(temp_c)
        status = "ok" if temp_c is not None else "missing"

        processed.append({
            "date": day.get("date", "unknown"),
            "temperature_c": temp_c,
            "temperature_f": temp_f,
            "condition": day.get("condition", "unknown"),
            "humidity": day.get("humidity", 0),
            "status": status,
        })

    return {
        "city": raw.get("city", ""),
        "requested_days": days,
        "returned_days": len(processed),
        "forecast": processed,
    }
