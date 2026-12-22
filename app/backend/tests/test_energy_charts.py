from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

from stromnetz_live.sources import energy_charts as ec

FIXTURES = Path(__file__).parent / "fixtures"


def test_parse_public_power_structure_and_values(raw_power):
    n = len(raw_power["unix_seconds"])
    assert n == 70
    assert set(raw_power["mix_gw"]) == set(ec.RAW_MIX_KEYS)
    for key in ec.RAW_MIX_KEYS:
        assert len(raw_power["mix_gw"][key]) == n
    # Wind wird aus onshore + offshore gebildet; Gas aus Erdgas + Prozessgas
    assert raw_power["mix_gw"]["wind_onshore"][-1] == pytest.approx(4.839, abs=0.01)
    assert raw_power["mix_gw"]["wind_offshore"][-1] == pytest.approx(1.654, abs=0.01)
    assert raw_power["mix_gw"]["gas"][-1] == pytest.approx(15.831 + 0.418, abs=0.02)
    assert raw_power["mix_gw"]["wasser"][-1] == pytest.approx((1375.5 + 43.1) / 1000, abs=0.01)
    assert raw_power["load_gw"][-1] == pytest.approx(64.676, abs=0.01)
    assert raw_power["renewable_share_gen_pct"][-1] == pytest.approx(28.5, abs=0.1)
    assert raw_power["pump_consumption_gw"][-1] == pytest.approx(-0.355, abs=0.01)


def test_parse_price(raw_price):
    assert len(raw_price["points"]) == 96
    first = raw_price["points"][0]
    assert first["ts"] == 1797807600
    assert first["eur_mwh"] == pytest.approx(172.04)
    assert first["ct_kwh"] == pytest.approx(17.204)


def test_parse_price_skips_nulls():
    parsed = ec.parse_price(
        {"unix_seconds": [1, 2, 3], "price": [10.0, None, -5.0], "license_info": "x"}
    )
    assert [p["ts"] for p in parsed["points"]] == [1, 3]
    assert parsed["points"][1]["eur_mwh"] == -5.0


def test_parse_cbpf_sign_convention(raw_flows):
    assert raw_flows["timestamp_unix"] > 0
    assert raw_flows["neighbors"]["france"] > 0  # Import
    assert raw_flows["neighbors"]["poland"] < 0  # Export
    assert "positive = import" in raw_flows["sign_convention"]
    assert len(raw_flows["history"]) > 10


def test_parse_signal(raw_signal):
    assert raw_signal["series"]
    assert all("share_pct" in point and "signal" in point for point in raw_signal["series"])
    # Signal liegt in der Zukunft (bis morgen) vor
    assert len(raw_signal["series"]) > 100


def test_parse_frequency(raw_freq):
    points = raw_freq["points"]
    assert len(points) > 10
    assert 49.5 < points[-1]["hz"] < 50.5
    assert points[-1]["ts"] >= points[0]["ts"]


def test_parse_ren_share_forecast():
    data = json.loads((FIXTURES / "ec_ren_share_forecast.json").read_text())
    parsed = ec.parse_ren_share_forecast(data)
    assert len(parsed) == len(data["unix_seconds"])
    some = next(iter(parsed.values()))
    assert "ren_share_pct" in some


class _FakeResponse:
    def __init__(self, payload):
        self.status_code = 200
        self._payload = payload

    def json(self):
        return self._payload

    @property
    def text(self):
        return json.dumps(self._payload)


class _FakeClient:
    def __init__(self, mapping):
        self.mapping = mapping

    async def get(self, url, params=None, **kwargs):
        key = (url.rsplit("/", 1)[-1], tuple(sorted((params or {}).items())))
        if key in self.mapping:
            return _FakeResponse(self.mapping[key])
        # Produktionstyp-basierte Zuordnung
        pt = (params or {}).get("production_type")
        if pt and pt in self.mapping:
            return _FakeResponse(self.mapping[pt])
        raise AssertionError(f"Unerwarteter Request: {url} {params}")


def test_fetch_forecast_combines_sources(monkeypatch):
    monkeypatch.setattr(ec, "MIN_REQUEST_GAP", 0.0)
    mapping = {
        "solar": json.loads((FIXTURES / "ec_fc_solar.json").read_text()),
        "wind_onshore": json.loads((FIXTURES / "ec_fc_wind_onshore.json").read_text()),
        "wind_offshore": json.loads((FIXTURES / "ec_fc_wind_offshore.json").read_text()),
        ("ren_share_forecast", (("country", "de"),)): json.loads(
            (FIXTURES / "ec_ren_share_forecast.json").read_text()
        ),
    }
    client = _FakeClient(mapping)
    now = 1797890000.0
    result = asyncio.run(ec.fetch_forecast(client, now))
    assert result["series"]
    assert result["errors"] == []
    sample = next(p for p in result["series"] if p["wind_gw"] is not None)
    assert sample["wind_gw"] == pytest.approx(
        (sample["wind_onshore_gw"] or 0) + (sample["wind_offshore_gw"] or 0), abs=0.01
    )
    assert any(p["ren_share_pct"] is not None for p in result["series"])
