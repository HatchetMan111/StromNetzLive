from __future__ import annotations

import json
from pathlib import Path

import pytest

from stromnetz_live.sources import dwd, energy_charts as ec, weather

FIXTURES = Path(__file__).parent / "fixtures"


def _load(name: str):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def raw_power():
    return ec.parse_public_power(_load("ec_public_power.json"))


@pytest.fixture(scope="session")
def raw_price():
    return ec.parse_price(_load("ec_price.json"))


@pytest.fixture(scope="session")
def raw_flows():
    return ec.parse_cbpf(_load("ec_cbpf.json"))


@pytest.fixture(scope="session")
def raw_signal():
    return ec.parse_signal(_load("ec_signal.json"))


@pytest.fixture(scope="session")
def raw_freq():
    points = ec.parse_frequency(_load("ec_frequency.json"))["points"]
    return {"points": points, "latest": points[-1]}


@pytest.fixture(scope="session")
def raw_dwd():
    return dwd.parse_warnings_text((FIXTURES / "dwd_warnings.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def raw_forecast():
    solar = ec._forecast_map(_load("ec_fc_solar.json"), "solar")
    onshore = ec._forecast_map(_load("ec_fc_wind_onshore.json"), "wind_onshore")
    offshore = ec._forecast_map(_load("ec_fc_wind_offshore.json"), "wind_offshore")
    shares = ec.parse_ren_share_forecast(_load("ec_ren_share_forecast.json"))
    series = []
    for ts in sorted(set(solar) | set(onshore) | set(offshore) | set(shares)):
        s, on, off = solar.get(ts), onshore.get(ts), offshore.get(ts)
        wind = None if (on is None and off is None) else round((on or 0) + (off or 0), 3)
        share = shares.get(ts, {})
        series.append(
            {
                "ts": ts,
                "solar_gw": s,
                "wind_onshore_gw": on,
                "wind_offshore_gw": off,
                "wind_gw": wind,
                "ren_share_pct": share.get("ren_share_pct"),
                "solar_share_pct": share.get("solar_share_pct"),
                "wind_onshore_share_pct": share.get("wind_onshore_share_pct"),
                "wind_offshore_share_pct": share.get("wind_offshore_share_pct"),
            }
        )
    return {"series": series, "errors": [], "source": "fixture"}


@pytest.fixture(scope="session")
def raw_weather():
    stations = [
        {"name": "Helgoland", "lat": 54.175, "lon": 7.892},
        {"name": "München", "lat": 48.14, "lon": 11.58},
    ]
    payload = [
        {"latitude": 54.175, "longitude": 7.892, "current": {"wind_speed_10m": 22.5, "wind_direction_10m": 240, "time": "2026-12-22T10:00"}},
        {"latitude": 48.14, "longitude": 11.58, "current": {"wind_speed_10m": 8.0, "wind_direction_10m": 90, "time": "2026-12-22T10:00"}},
    ]
    return weather.parse_weather(payload, stations)


@pytest.fixture()
def payloads(raw_power, raw_price, raw_flows, raw_signal, raw_freq, raw_dwd, raw_forecast, raw_weather):
    return {
        "power": raw_power,
        "price": raw_price,
        "flows": raw_flows,
        "signal": raw_signal,
        "freq": raw_freq,
        "dwd": raw_dwd,
        "forecast": raw_forecast,
        "weather": raw_weather,
    }
