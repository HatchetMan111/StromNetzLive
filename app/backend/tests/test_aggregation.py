from __future__ import annotations

from datetime import datetime, timezone

import pytest

from stromnetz_live import aggregation as agg
from stromnetz_live.timeutil import BERLIN


def test_build_power_from_fixture(raw_power):
    now = raw_power["unix_seconds"][-1] + 300
    section = agg.build_power(raw_power, now)
    assert section["load_gw"] == pytest.approx(64.68, abs=0.1)
    assert section["generation_gw"] > 40
    assert section["renewable_share_gen_pct"] == pytest.approx(28.5, abs=0.2)
    assert section["renewable_share_load_pct"] == pytest.approx(20.6, abs=0.2)
    assert 300 < section["co2_g_kwh"] < 700
    assert section["mix"][0]["key"] == "wind"
    assert section["mix"][0]["gw"] == pytest.approx(6.493, abs=0.02)
    assert len(section["series_24h"]["unix_seconds"]) > 20
    assert set(section["series_24h"]["mix_gw"]) == set(agg.MIX_ORDER)
    assert section["today_totals"]["energy_gwh"] > 0
    assert section["wind_detail_gw"]["onshore"] >= 0
    assert section["gas_detail_gw"]["erdgas"] >= 0
    # Massenbilanz der Shares
    total_share = sum(m["share_pct"] for m in section["mix"] if m["share_pct"] is not None)
    assert total_share == pytest.approx(100.0, abs=1.0)


def test_build_price_windows_synthetic():
    start = datetime(2026, 6, 15, 0, 0, tzinfo=BERLIN).timestamp()
    now = start + 39 * 900  # 09:45 Berlin
    points = []
    for i in range(192):
        ts = int(start + i * 900)
        price = 100.0
        if 40 <= i < 52:
            price = 10.0  # günstigstes 3h-Fenster 10:00–13:00
        if 60 <= i < 64:
            price = 300.0  # teuerste Stunde 15:00–16:00
        points.append({"ts": ts, "eur_mwh": price, "ct_kwh": price / 10})
    section = agg.build_price({"points": points}, now)
    best = section["best_window_3h"]
    assert best is not None
    assert best["start_unix"] == int(start + 40 * 900)
    assert best["end_unix"] == int(start + 52 * 900)
    assert best["avg_eur_mwh"] == pytest.approx(10.0)
    assert best["avg_ct_kwh"] == pytest.approx(1.0)
    assert best["day_label"] == "Heute"
    assert best["delta_vs_now_ct"] == pytest.approx(-9.0)
    peak = section["peak_window_1h"]
    assert peak is not None
    assert peak["start_unix"] == int(start + 60 * 900)
    assert peak["avg_eur_mwh"] == pytest.approx(300.0)
    assert peak["day_label"] == "Heute"
    assert section["min_eur_mwh"] == pytest.approx(10.0)
    assert section["max_eur_mwh"] == pytest.approx(300.0)
    assert len(section["series_48h"]) == 192
    assert section["current_eur_mwh"] == pytest.approx(100.0)
    assert section["current_ct_kwh"] == pytest.approx(10.0)
    today = section["today_stats"]
    assert today["daily_spread_ct"] == pytest.approx(29.0)
    assert today["min_ct_kwh"] == pytest.approx(1.0)
    assert today["max_ct_kwh"] == pytest.approx(30.0)
    assert today["min_hm"] == "10:00"
    assert today["max_hm"] == "15:00"
    econ = section["storage_economics"]
    assert econ["margin_ct_kwh"] == pytest.approx(28.86, abs=0.02)
    assert econ["economic"] is True
    assert section["tomorrow_available"] is True


def test_build_price_fixture(raw_price):
    now = raw_price["points"][-20]["ts"]
    section = agg.build_price(raw_price, now)
    assert section["current_eur_mwh"] == raw_price["points"][-20]["eur_mwh"]
    assert section["series"]
    assert section["series_48h"]
    assert section["best_window_3h"] is not None
    assert section["peak_window_1h"] is not None


def test_build_flows(raw_flows):
    section = agg.build_flows(raw_flows)
    assert section["import_gw"] > 0
    assert section["export_gw"] > 0
    assert section["net_gw"] == pytest.approx(section["import_gw"] - section["export_gw"], abs=0.02)
    assert section["neighbors"][0]["name"] in {"Frankreich", "Niederlande", "Dänemark", "Norwegen"}
    assert all("direction" in n for n in section["neighbors"])
    fr = next(n for n in section["neighbors"] if n["key"] == "france")
    assert fr["direction"] == "import"


def test_build_storage_and_grid_stress(raw_power):
    now = raw_power["unix_seconds"][-1] + 300
    storage = agg.build_storage(raw_power, now)
    assert storage["current_mode"] in {"bereit", "pumpen", "turbinen"}
    assert storage["current_pump_gw"] >= 0
    assert storage["current_turb_gw"] >= 0
    assert storage["series_24h"]
    assert storage["energy_pumped_24h_gwh"] >= 0
    assert storage["energy_turbined_24h_gwh"] >= 0
    assert storage["net_energy_24h_gwh"] == pytest.approx(
        storage["energy_pumped_24h_gwh"] - storage["energy_turbined_24h_gwh"], abs=0.02
    )
    power = agg.build_power(raw_power, now)
    stress = agg.build_grid_stress(
        power,
        {"net_gw": 5.44},
        {"hz": 50.009},
    )
    assert stress is not None
    assert 0 <= stress["score_pct"] <= 100
    assert stress["factors"]
    assert stress["level"] in {"niedrig", "normal", "erhöht", "hoch"}
    keys = {f["key"] for f in stress["factors"]}
    assert {"load", "wind_north_south", "frequency", "border_flow"} <= keys


def test_build_hourly_prices():
    start = datetime(2026, 6, 15, 0, 0, tzinfo=BERLIN).timestamp()
    prices = [
        {"ts": int(start + i * 900), "eur_mwh": 100.0 + i, "ct_kwh": (100.0 + i) / 10}
        for i in range(8)
    ]
    signals = [
        {"ts": int(start + i * 900), "signal": 2 if i < 4 else 0, "share_pct": 70.0 if i < 4 else 20.0}
        for i in range(8)
    ]
    hours = agg.build_hourly_prices(prices, signals, start + 3600)
    assert len(hours) == 2
    assert hours[0]["signal"] == 2 and hours[0]["signal_color"] == "grün"
    assert hours[1]["signal"] == 0 and hours[1]["signal_color"] == "rot"
    assert hours[0]["slots"] == 4


def test_build_signal_and_semantics(raw_signal):
    now = raw_signal["series"][0]["ts"] + 3600
    section = agg.build_signal(raw_signal, now)
    assert section["current_signal"] in {-1, 0, 1, 2}
    assert section["current_color"] in {"rot", "gelb", "grün", "grau"}
    assert section["current_share_pct"] is not None
    assert section["current_advice"]
    assert section["series_48h"]


def test_build_freq_and_stale(raw_freq):
    now = raw_freq["latest"]["ts"] + 2
    section = agg.build_freq(raw_freq, now)
    assert section["hz"] == raw_freq["latest"]["hz"]
    assert section["delta_mhz"] == pytest.approx((section["hz"] - 50) * 1000, abs=0.2)
    assert section["in_deadband"] == (abs(section["delta_mhz"]) <= 10.0)
    assert len(section["history"]) > 10
    record = {"payload": raw_freq, "updated_unix": now - 2, "ok": True, "error": None, "last_attempt_unix": now - 2}
    fresh = agg.build_freq_payload(record, now)
    assert fresh["ok"] is True and fresh["stale"] is False
    old = agg.build_freq_payload({**record, "updated_unix": now - 3600}, now)
    assert old["stale"] is True and old["ok"] is False


def test_build_forecast(raw_forecast):
    now = raw_forecast["series"][0]["ts"] + 3600
    section = agg.build_forecast(raw_forecast, now)
    assert section["series_48h"]
    assert any(p["solar_gw"] is not None for p in section["series_48h"])
    assert any(p["wind_gw"] is not None for p in section["series_48h"])


def test_build_live_combined_and_stale(payloads):
    now = max(payloads["power"]["unix_seconds"][-1], payloads["freq"]["latest"]["ts"]) + 300
    records = {}
    for source, payload in payloads.items():
        records[source] = {
            "source": source,
            "payload": payload,
            "updated_unix": now - 5,
            "last_attempt_unix": now - 5,
            "ok": True,
            "error": None,
        }
    live = agg.build_live(records, now)
    assert live["ready"] is True
    assert live["stale"] is False
    assert live["degraded"] is False
    assert live["power"]["load_gw"] > 0
    assert live["price"]["current_eur_mwh"] is not None
    assert live["flows"]["neighbors"]
    assert live["freq"]["hz"] > 0
    assert live["dwd"]["total_alerts"] > 0
    assert live["signal"]["current_signal"] is not None
    assert live["forecast"]["series_48h"]
    assert live["meta"]["version"] == "1.1.0"
    # Neue Panels / Kennzahlen
    assert live["weather"]["stations"]
    assert live["storage_soc"]["capacity_gwh"] == 40.0
    assert live["storage_soc"]["series_24h"]
    assert live["storage_soc"]["energy_turbined_24h_gwh"] >= 0
    assert live["battery_overview"]["total_germany"]["capacity_gwh"] == 33.7
    assert live["storage_stats"]["bundeslaender"]
    assert live["grid_stress"]["factors"]
    assert 0 <= live["grid_stress"]["score_pct"] <= 100
    assert live["fleet"]["factors_pct"]["gas"] is not None
    assert live["price"]["today_stats"]["available"] is True
    assert live["price"]["storage_economics"]["margin_ct_kwh"] is not None
    assert live["price"]["hourly_48h"]

    stale_records = {k: {**v, "updated_unix": now - 4000} for k, v in records.items()}
    stale = agg.build_live(stale_records, now)
    assert stale["stale"] is True
    assert stale["sources"]["power"]["stale"] is True

    # Fehlende Quelle darf die API nicht sprengen
    partial = {k: v for k, v in records.items() if k == "power"}
    live_partial = agg.build_live(partial, now)
    assert live_partial["ready"] is False
    assert live_partial["price"] is None
    assert live_partial["sources"]["price"]["stale"] is True


def test_build_live_transient_failure_keeps_fresh_data_live(payloads):
    now = max(payloads["power"]["unix_seconds"][-1], payloads["freq"]["latest"]["ts"]) + 60
    records = {
        source: {
            "source": source,
            "payload": payload,
            "updated_unix": now - 20,
            "last_attempt_unix": now - 5,
            "ok": True,
            "error": None,
        }
        for source, payload in payloads.items()
    }
    records["freq"] = {
        **records["freq"],
        "ok": False,
        "error": "HTTP 429",
        "updated_unix": now - 20,
    }
    live = agg.build_live(records, now)
    # Frischer letzter Stand trotz fehlgeschlagenem Versuch: nicht stale, aber degraded.
    assert live["ready"] is True
    assert live["stale"] is False
    assert live["degraded"] is True
    assert live["errors"]["freq"] == "HTTP 429"
    assert live["freq"]["hz"] > 0
