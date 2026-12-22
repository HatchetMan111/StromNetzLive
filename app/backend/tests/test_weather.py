from __future__ import annotations

from stromnetz_live.sources import weather


def test_parse_weather_multipoint():
    stations = [
        {"name": "Helgoland", "lat": 54.175, "lon": 7.892},
        {"name": "München", "lat": 48.14, "lon": 11.58},
    ]
    payload = [
        {"latitude": 54.175, "longitude": 7.892, "current": {"wind_speed_10m": 22.5, "wind_direction_10m": 240, "time": "2026-12-22T10:00"}},
        {"latitude": 48.14, "longitude": 11.58, "current": {"wind_speed_10m": 8.0, "wind_direction_10m": 90, "time": "2026-12-22T10:00"}},
    ]
    parsed = weather.parse_weather(payload, stations)
    assert len(parsed["stations"]) == 2
    first = parsed["stations"][0]
    assert first["name"] == "Helgoland"
    assert first["wind_kmh"] == 22.5
    assert first["wind_dir"] == 240.0
    assert parsed["observed"] == "2026-12-22T10:00"
    assert "Open-Meteo" in parsed["source"]


def test_parse_weather_rejects_empty():
    try:
        weather.parse_weather([], [{"name": "X", "lat": 50.0, "lon": 10.0}])
    except ValueError:
        pass
    else:  # pragma: no cover
        raise AssertionError("leere Wetterantwort muss fehlschlagen")
