"""Windfeld für die Kartenanimation via Open-Meteo (ICON/DWD, CC BY 4.0)."""

from __future__ import annotations

import math
from typing import Any

import httpx

WEATHER_URL = "https://api.open-meteo.com/v1/forecast"

# 16 Stützpunkte über Deutschland für das interaktive Windfeld.
STATIONS: list[dict[str, Any]] = [
    {"name": "Helgoland", "lat": 54.175, "lon": 7.892},
    {"name": "Kiel", "lat": 54.32, "lon": 10.14},
    {"name": "Rostock", "lat": 54.09, "lon": 12.14},
    {"name": "Hamburg", "lat": 53.55, "lon": 9.99},
    {"name": "Bremen", "lat": 53.08, "lon": 8.80},
    {"name": "Hannover", "lat": 52.37, "lon": 9.74},
    {"name": "Berlin", "lat": 52.52, "lon": 13.41},
    {"name": "Magdeburg", "lat": 52.13, "lon": 11.63},
    {"name": "Essen", "lat": 51.45, "lon": 7.01},
    {"name": "Leipzig", "lat": 51.34, "lon": 12.37},
    {"name": "Frankfurt", "lat": 50.11, "lon": 8.68},
    {"name": "Nürnberg", "lat": 49.45, "lon": 11.08},
    {"name": "Stuttgart", "lat": 48.78, "lon": 9.18},
    {"name": "Freiburg", "lat": 47.99, "lon": 7.85},
    {"name": "München", "lat": 48.14, "lon": 11.58},
    {"name": "Erfurt", "lat": 50.98, "lon": 11.03},
]


def _num(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if math.isnan(number) or math.isinf(number):
        return None
    return number


def parse_weather(payload: Any, stations: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Normalisiert die Open-Meteo-Mehrpunkt-Antwort auf Stationswerte."""
    stations = stations or STATIONS
    entries = payload if isinstance(payload, list) else [payload] if isinstance(payload, dict) else []
    by_index = {i: entry for i, entry in enumerate(entries) if isinstance(entry, dict)}
    # Open-Meteo liefert bei mehreren Koordinaten eine Liste in derselben Reihenfolge.
    result: list[dict[str, Any]] = []
    if len(by_index) == len(stations):
        pairs = [(station, by_index[i]) for i, station in enumerate(stations)]
    else:
        # Fallback: über Koordinaten zuordnen (falls Antwort sortiert/gefiltert wurde).
        pairs = []
        for station in stations:
            best = None
            best_dist = 1e9
            for entry in entries:
                if not isinstance(entry, dict):
                    continue
                lat = _num(entry.get("latitude"))
                lon = _num(entry.get("longitude"))
                if lat is None or lon is None:
                    continue
                dist = (lat - station["lat"]) ** 2 + (lon - station["lon"]) ** 2
                if dist < best_dist:
                    best_dist = dist
                    best = entry
            if best is not None and best_dist < 0.04:
                pairs.append((station, best))
    for station, entry in pairs:
        current = entry.get("current") if isinstance(entry.get("current"), dict) else {}
        wind = _num(current.get("wind_speed_10m"))
        direction = _num(current.get("wind_direction_10m"))
        if wind is None or direction is None:
            continue
        result.append(
            {
                "name": station["name"],
                "lat": station["lat"],
                "lon": station["lon"],
                "wind_kmh": round(wind, 1),
                "wind_dir": round(direction % 360, 1),
                "observed": current.get("time"),
            }
        )
    if not result:
        raise ValueError("Open-Meteo: keine Winddaten")
    observed = next((entry.get("observed") for entry in result if entry.get("observed")), None)
    return {
        "stations": result,
        "observed": observed,
        "source": "Open-Meteo / DWD ICON (CC BY 4.0)",
    }


async def fetch_weather(client: httpx.AsyncClient, now: float) -> dict[str, Any]:
    params = {
        "latitude": ",".join(f"{s['lat']:.3f}" for s in STATIONS),
        "longitude": ",".join(f"{s['lon']:.3f}" for s in STATIONS),
        "current": "wind_speed_10m,wind_direction_10m",
        "wind_speed_unit": "kmh",
        "timezone": "Europe/Berlin",
    }
    response = await client.get(WEATHER_URL, params=params)
    if response.status_code >= 400:
        raise RuntimeError(f"Open-Meteo HTTP {response.status_code}")
    return parse_weather(response.json())
