"""Aggregation der Quellen-Rohdaten zu einer Live-Snapshot-Struktur."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Callable

from .config import CORE_SOURCES, SOURCE_SPECS, VERSION
from .sources.energy_charts import NEIGHBOR_NAMES, RAW_MIX_KEYS
from .timeutil import berlin_day_bounds, berlin_dt, day_label, format_hm, to_iso

ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"

# Anzeige-Reihenfolge und Labels für den Strommix
MIX_ORDER = [
    "wind",
    "solar",
    "biomasse",
    "wasser",
    "pumpspeicher",
    "gas",
    "braunkohle",
    "steinkohle",
    "muell",
    "oel",
    "sonstige",
]
MIX_LABELS = {
    "wind": "Wind",
    "solar": "Solar",
    "biomasse": "Biomasse",
    "wasser": "Wasserkraft",
    "pumpspeicher": "Pumpspeicher",
    "gas": "Erdgas",
    "braunkohle": "Braunkohle",
    "steinkohle": "Steinkohle",
    "muell": "Abfall",
    "oel": "Öl",
    "sonstige": "Sonstige",
}

# Lebenszyklus-CO₂eq-Faktoren in g/kWh (UBA/IPCC-Richtwerte, inkl. Vorkette)
CO2_FACTORS: dict[str, float] = {
    "wind": 11.0,
    "solar": 40.0,
    "biomasse": 230.0,
    "wasser": 10.0,
    "pumpspeicher": 10.0,
    "gas": 400.0,
    "braunkohle": 1075.0,
    "steinkohle": 830.0,
    "muell": 230.0,
    "oel": 700.0,
    "sonstige": 400.0,
}
RENEWABLE_KEYS = {"wind", "solar", "biomasse", "wasser"}
PLANT_UTILIZATION_KEYS = (
    "wind_onshore",
    "wind_offshore",
    "solar",
    "gas",
    "steinkohle",
    "braunkohle",
    "wasser",
    "pumpspeicher",
    "biomasse",
    "muell",
    "oel",
    "sonstige",
)
SIGNAL_META: dict[int, tuple[str, str]] = {
    -1: ("rot", "Netzengpass"),
    0: ("rot", "geringer Erneuerbaren-Anteil"),
    1: ("gelb", "durchschnittlicher Erneuerbaren-Anteil"),
    2: ("grün", "hoher Erneuerbaren-Anteil"),
}
SIGNAL_ADVICE: dict[str, str] = {
    "rot": "Wenig erneuerbarer Strom im Netz – flexible Verbraucher in günstigere Stunden verschieben.",
    "gelb": "Durchschnittlicher Erneuerbaren-Anteil – flexible Lasten bündeln und Preisfenster beachten.",
    "grün": "Viel erneuerbarer Strom im Netz – jetzt verbrauchen und Speicher füllen.",
    "grau": "Keine aktuellen Signaldaten verfügbar.",
}
SIGNAL_COLORS_FOR_BAR = {0: "rot", 1: "gelb", 2: "grün", -1: "rot"}


def _de(value: Any, digits: int = 1) -> str:
    number = _num(value)
    if number is None:
        return "–"
    return f"{number:,.{digits}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _load_asset_json(name: str, fallback_dir: Path | None = None) -> dict[str, Any] | None:
    for directory in (fallback_dir, ASSETS_DIR):
        if directory is None:
            continue
        path = Path(directory) / name
        if path.is_file():
            try:
                return json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
    return None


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


def _r(value: Any, digits: int = 2) -> float | None:
    number = _num(value)
    return None if number is None else round(number, digits)


def _at(values: Any, index: int) -> float | None:
    if not isinstance(values, (list, tuple)):
        return None
    if index < 0 or index >= len(values):
        return None
    return _num(values[index])


def _last_valid(values: Any) -> float | None:
    if not isinstance(values, (list, tuple)):
        return None
    for value in reversed(values):
        number = _num(value)
        if number is not None:
            return number
    return None


def _last_valid_up_to(values: Any, index: int) -> float | None:
    if not isinstance(values, (list, tuple)):
        return None
    upto = min(index, len(values) - 1)
    for i in range(upto, -1, -1):
        number = _num(values[i])
        if number is not None:
            return number
    return None


def _current_index(timestamps: list[int], now: float, step: int = 900) -> int:
    """Letzter Index, dessen Slot den aktuellen Zeitpunkt enthält (oder davor liegt)."""
    if not timestamps:
        return 0
    best = 0
    for i, ts in enumerate(timestamps):
        if ts <= now + 1:
            best = i
        else:
            break
    return best


def _compute_co2(mix_values: dict[str, float | None]) -> float | None:
    weighted = 0.0
    total = 0.0
    for key, factor in CO2_FACTORS.items():
        value = mix_values.get(key)
        if value is None or value <= 0:
            continue
        weighted += value * factor
        total += value
    if total <= 0:
        return None
    return weighted / total


def build_power(raw: dict[str, Any], now: float) -> dict[str, Any]:
    timestamps_raw = raw.get("unix_seconds") or []
    timestamps = [int(ts) for ts in timestamps_raw]
    n = len(timestamps)
    if n == 0:
        raise ValueError("Strommix: leere Zeitreihe")
    raw_mix = raw.get("mix_gw") or {}

    # Anzeige-Mix inkl. Summen-Serie Wind
    mix_series: dict[str, list[float | None]] = {}
    for key in MIX_ORDER:
        if key == "wind":
            onshore = raw_mix.get("wind_onshore") or []
            offshore = raw_mix.get("wind_offshore") or []
            row: list[float | None] = []
            for i in range(n):
                a = _at(onshore, i)
                b = _at(offshore, i)
                if a is None and b is None:
                    row.append(None)
                else:
                    row.append(round((a or 0.0) + (b or 0.0), 3))
            mix_series[key] = row
        else:
            source_key = key if key in RAW_MIX_KEYS else key
            source_values = raw_mix.get(source_key) or []
            mix_series[key] = [_at(source_values, i) for i in range(n)]

    generation: list[float | None] = []
    co2_series: list[float | None] = []
    computed_ren_share_gen: list[float | None] = []
    for i in range(n):
        values = {key: mix_series[key][i] for key in MIX_ORDER if mix_series[key][i] is not None}
        if not values:
            generation.append(None)
            co2_series.append(None)
            computed_ren_share_gen.append(None)
            continue
        gen = sum(v for v in values.values() if v is not None and v > 0)
        generation.append(round(gen, 3))
        co2_series.append(_r(_compute_co2(values), 1))
        ren = sum(v for k, v in values.items() if k in RENEWABLE_KEYS and v is not None and v > 0)
        computed_ren_share_gen.append(round(ren / gen * 100.0, 2) if gen > 0 else None)

    load_series = [_at(raw.get("load_gw"), i) for i in range(n)]
    residual_series = [_at(raw.get("residual_load_gw"), i) for i in range(n)]
    cross_border_series = [_at(raw.get("cross_border_gw"), i) for i in range(n)]
    pump_cons_series = [_at(raw.get("pump_consumption_gw"), i) for i in range(n)]
    raw_share_gen = raw.get("renewable_share_gen_pct") or []
    raw_share_load = raw.get("renewable_share_load_pct") or []
    share_gen_series = [
        (_at(raw_share_gen, i) if _at(raw_share_gen, i) is not None else computed_ren_share_gen[i])
        for i in range(n)
    ]
    share_load_series = [
        (
            _at(raw_share_load, i)
            if _at(raw_share_load, i) is not None
            else (
                round(computed_ren_share_gen[i] * load_series[i] / generation[i], 2)
                if (
                    computed_ren_share_gen[i] is not None
                    and load_series[i]
                    and generation[i]
                    and generation[i] > 0
                )
                else None
            )
        )
        for i in range(n)
    ]

    current_index = _current_index(timestamps, now)
    # Falls der letzte Slot keine Erzeugung hat, letzten gültigen Erzeugungs-Slot nehmen.
    if generation[current_index] is None:
        for i in range(current_index, -1, -1):
            if generation[i] is not None:
                current_index = i
                break

    current_mix: dict[str, float | None] = {}
    for key in MIX_ORDER:
        value = _last_valid_up_to(mix_series[key], current_index)
        current_mix[key] = _r(value, 3)

    current_generation = _last_valid_up_to(generation, current_index)
    if current_generation is None:
        present = [v for v in current_mix.values() if v is not None]
        current_generation = round(sum(present), 3) if present else None
    current_load = _last_valid_up_to(load_series, current_index)
    current_share_gen = _last_valid_up_to(share_gen_series, current_index)
    current_share_load = _last_valid_up_to(share_load_series, current_index)
    current_co2 = _last_valid_up_to(co2_series, current_index)
    current_ts = timestamps[current_index]

    mix_list = []
    for key in MIX_ORDER:
        gw = current_mix.get(key)
        share = round(gw / current_generation * 100.0, 1) if (gw is not None and current_generation) else None
        mix_list.append(
            {
                "key": key,
                "label": MIX_LABELS[key],
                "gw": gw,
                "share_pct": share,
            }
        )

    # 24-h-Verlauf (inkl. leichtem Vorlauf für den aktuellen Slot)
    cutoff = now - 24 * 3600 - 900
    idx_24h = [i for i, ts in enumerate(timestamps) if cutoff <= ts <= now + 1800]
    series_24h = {
        "unix_seconds": [timestamps[i] for i in idx_24h],
        "load_gw": [_r(load_series[i], 3) for i in idx_24h],
        "generation_gw": [_r(generation[i], 3) for i in idx_24h],
        "renewable_share_gen_pct": [_r(share_gen_series[i], 2) for i in idx_24h],
        "renewable_share_load_pct": [_r(share_load_series[i], 2) for i in idx_24h],
        "co2_g_kwh": [_r(co2_series[i], 1) for i in idx_24h],
        "mix_gw": {key: [_r(mix_series[key][i], 3) for i in idx_24h] for key in MIX_ORDER},
    }

    # Tagessummen seit Mitternacht (Berlin)
    today_start, _tomorrow_start, _day_after = berlin_day_bounds(now)
    today_indices = [i for i, ts in enumerate(timestamps) if today_start <= ts <= now + 900]
    energy_gwh = 0.0
    co2_weighted = 0.0
    ren_weighted = 0.0
    measured_hours = 0.0
    last_measured_ts = None
    for i in today_indices:
        gen = generation[i]
        if gen is None:
            continue
        hours = 0.25
        energy_gwh += gen * hours
        measured_hours += hours
        last_measured_ts = timestamps[i]
        if co2_series[i] is not None:
            co2_weighted += co2_series[i] * gen * hours
        if share_gen_series[i] is not None:
            ren_weighted += share_gen_series[i] * gen * hours
    today_totals = {
        "energy_gwh": round(energy_gwh, 1),
        "co2_tonnes": round(co2_weighted, 0),
        "ren_avg_pct": round(ren_weighted / energy_gwh, 1) if energy_gwh > 0 else None,
        "co2_avg_g_kwh": round(co2_weighted / energy_gwh, 1) if energy_gwh > 0 else None,
        "measured_hours": round(measured_hours, 2),
        "measured_until_unix": last_measured_ts,
    }

    return {
        "timestamp_unix": current_ts,
        "load_gw": _r(current_load, 2),
        "generation_gw": _r(current_generation, 2),
        "residual_load_gw": _r(_last_valid_up_to(residual_series, current_index), 2),
        "cross_border_gw": _r(_last_valid_up_to(cross_border_series, current_index), 2),
        "pump_consumption_gw": _r(_last_valid_up_to(pump_cons_series, current_index), 3),
        "renewable_share_gen_pct": _r(current_share_gen, 1),
        "renewable_share_load_pct": _r(current_share_load, 1),
        "co2_g_kwh": _r(current_co2, 0),
        "mix_gw": current_mix,
        "wind_detail_gw": {
            "onshore": _r(_last_valid(raw_mix.get("wind_onshore")), 3),
            "offshore": _r(_last_valid(raw_mix.get("wind_offshore")), 3),
        },
        "gas_detail_gw": {
            "erdgas": _r(_last_valid((raw.get("gas_detail_gw") or {}).get("erdgas")), 3),
            "prozessgas": _r(_last_valid((raw.get("gas_detail_gw") or {}).get("prozessgas")), 3),
        },
        "mix": mix_list,
        "series_24h": series_24h,
        "today_totals": today_totals,
        "stand_unix": current_ts,
        "source": "Fraunhofer ISE Energy-Charts / BNetzA SMARD (CC BY 4.0)",
    }


def _contiguous_runs(points: list[dict[str, Any]], step: int = 900) -> list[list[dict[str, Any]]]:
    runs: list[list[dict[str, Any]]] = []
    current: list[dict[str, Any]] = []
    for point in points:
        if not current or int(point["ts"]) - int(current[-1]["ts"]) == step:
            current.append(point)
        else:
            if current:
                runs.append(current)
            current = [point]
    if current:
        runs.append(current)
    return runs


def _window_stats(
    points: list[dict[str, Any]],
    length: int,
    now: float,
    choose_min: bool,
) -> dict[str, Any] | None:
    candidates: list[dict[str, Any]] = []
    for run in _contiguous_runs(points):
        if len(run) < length:
            continue
        for start in range(0, len(run) - length + 1):
            window = run[start : start + length]
            start_ts = int(window[0]["ts"])
            end_ts = int(window[-1]["ts"]) + 900
            if end_ts <= now - 900:
                continue
            values = [float(p["eur_mwh"]) for p in window]
            avg = sum(values) / len(values)
            candidates.append(
                {
                    "start_unix": start_ts,
                    "end_unix": end_ts,
                    "start_hm": format_hm(start_ts),
                    "end_hm": format_hm(end_ts),
                    "day_label": day_label(start_ts, now),
                    "avg_eur_mwh": round(avg, 2),
                    "avg_ct_kwh": round(avg / 10.0, 2),
                    "min_eur_mwh": round(min(values), 2),
                    "max_eur_mwh": round(max(values), 2),
                    "is_past": end_ts <= now,
                }
            )
    if not candidates:
        return None
    if choose_min:
        return min(candidates, key=lambda c: (c["avg_eur_mwh"], c["start_unix"]))
    return max(candidates, key=lambda c: (c["avg_eur_mwh"], -c["start_unix"]))


def build_price(raw: dict[str, Any], now: float) -> dict[str, Any]:
    points = [p for p in (raw.get("points") or []) if _num(p.get("ts")) is not None and _num(p.get("eur_mwh")) is not None]
    points.sort(key=lambda p: int(p["ts"]))
    if not points:
        raise ValueError("Börsenpreis: keine gültigen Punkte")
    clean = [
        {
            "ts": int(p["ts"]),
            "eur_mwh": round(float(p["eur_mwh"]), 2),
            "ct_kwh": round(float(p.get("ct_kwh", float(p["eur_mwh"]) / 10.0)), 3),
        }
        for p in points
    ]

    today_start, _tomorrow_start, day_after = berlin_day_bounds(now)
    series_48h = [p for p in clean if today_start <= p["ts"] < day_after]
    if not series_48h:
        series_48h = [p for p in clean if now - 24 * 3600 <= p["ts"] <= now + 48 * 3600]
    series_24h = [p for p in clean if now - 24 * 3600 <= p["ts"] <= now + 900]

    current = None
    for p in clean:
        if p["ts"] <= now < p["ts"] + 900:
            current = p
            break
    if current is None:
        past = [p for p in clean if p["ts"] <= now]
        current = past[-1] if past else clean[0]

    prices = [p["eur_mwh"] for p in series_48h]
    best_3h = _window_stats(series_48h, 12, now, choose_min=True)
    peak_1h = _window_stats(series_48h, 4, now, choose_min=False)
    current_ct = round(current["ct_kwh"], 2)
    if best_3h is not None:
        best_3h["delta_vs_now_ct"] = round(float(best_3h["avg_ct_kwh"]) - current_ct, 2)

    # Tageskennzahlen (heutige Day-Ahead-Preise in Berliner Zeit)
    today_start, tomorrow_start, _day_after = berlin_day_bounds(now)
    today_points = [p for p in clean if today_start <= p["ts"] < tomorrow_start]
    today_stats: dict[str, Any] = {
        "available": bool(today_points),
        "avg_ct_kwh": None,
        "min_ct_kwh": None,
        "max_ct_kwh": None,
        "min_eur_mwh": None,
        "max_eur_mwh": None,
        "min_ts": None,
        "max_ts": None,
        "min_hm": None,
        "max_hm": None,
        "daily_spread_ct": None,
        "evening_avg_ct": None,
        "midday_avg_ct": None,
        "evening_midday_spread_ct": None,
    }
    if today_points:
        min_p = min(today_points, key=lambda p: (p["eur_mwh"], p["ts"]))
        max_p = max(today_points, key=lambda p: (p["eur_mwh"], -p["ts"]))
        avg_ct = sum(p["eur_mwh"] for p in today_points) / len(today_points) / 10.0
        evening = [p["eur_mwh"] for p in today_points if 18 <= berlin_dt(p["ts"]).hour < 20]
        midday = [p["eur_mwh"] for p in today_points if 12 <= berlin_dt(p["ts"]).hour < 14]
        evening_avg = (sum(evening) / len(evening) / 10.0) if evening else None
        midday_avg = (sum(midday) / len(midday) / 10.0) if midday else None
        today_stats = {
            "available": True,
            "avg_ct_kwh": round(avg_ct, 2),
            "avg_eur_mwh": round(avg_ct * 10.0, 2),
            "min_ct_kwh": round(min_p["ct_kwh"], 2),
            "max_ct_kwh": round(max_p["ct_kwh"], 2),
            "min_eur_mwh": round(min_p["eur_mwh"], 2),
            "max_eur_mwh": round(max_p["eur_mwh"], 2),
            "min_ts": int(min_p["ts"]),
            "max_ts": int(max_p["ts"]),
            "min_hm": format_hm(min_p["ts"]),
            "max_hm": format_hm(max_p["ts"]),
            "daily_spread_ct": round(max_p["ct_kwh"] - min_p["ct_kwh"], 2),
            "evening_avg_ct": round(evening_avg, 2) if evening_avg is not None else None,
            "midday_avg_ct": round(midday_avg, 2) if midday_avg is not None else None,
            "evening_midday_spread_ct": (
                round(evening_avg - midday_avg, 2)
                if evening_avg is not None and midday_avg is not None
                else None
            ),
        }

    # Speicher-Wirtschaftlichkeit: günstigste Stunde laden, teuerste Stunde entladen.
    eta_roundtrip = 0.88
    economics = {
        "eta_roundtrip": eta_roundtrip,
        "eta_roundtrip_pct": round(eta_roundtrip * 100, 0),
        "efficiency_buffer_ct": 2.0,
        "economic_from_ct": 4.0,
        "margin_ct_kwh": None,
        "economic": False,
        "label": "keine Tagesdaten",
        "note": (
            "Rechengröße: günstigste Stunde laden, teuerste Stunde entladen, "
            "Round-Trip-Wirkungsgrad 88 %; ohne Zyklus-, Netz- und Regelungskosten."
        ),
    }
    if today_stats.get("min_ct_kwh") is not None and today_stats.get("max_ct_kwh") is not None:
        min_ct = float(today_stats["min_ct_kwh"])
        max_ct = float(today_stats["max_ct_kwh"])
        # Ladekosten je nutzbarer kWh = min_ct / eta; Marge = Verkaufspreis - Ladekosten
        margin = max_ct - (min_ct / eta_roundtrip)
        economics["margin_ct_kwh"] = round(margin, 2)
        economics["economic"] = margin >= economics["economic_from_ct"]
        economics["label"] = (
            "wirtschaftlich interessant (vor Zykluskosten)"
            if economics["economic"]
            else ("knapp" if margin > 0 else "nicht wirtschaftlich")
        )

    tomorrow_available = any(p["ts"] >= tomorrow_start for p in clean)

    return {
        "current_eur_mwh": current["eur_mwh"],
        "current_ct_kwh": current_ct,
        "current_ts": current["ts"],
        "min_eur_mwh": round(min(prices), 2) if prices else None,
        "max_eur_mwh": round(max(prices), 2) if prices else None,
        "avg_eur_mwh": round(sum(prices) / len(prices), 2) if prices else None,
        "best_window_3h": best_3h,
        "peak_window_1h": peak_1h,
        "today_stats": today_stats,
        "storage_economics": economics,
        "tomorrow_available": tomorrow_available,
        "series": series_24h,
        "series_48h": series_48h,
        "stand_unix": max(p["ts"] for p in clean if p["ts"] <= now + 900) if clean else now,
        "source": "Bundesnetzagentur | SMARD.de / Energy-Charts (CC BY 4.0)",
    }


def build_flows(raw: dict[str, Any]) -> dict[str, Any]:
    values = raw.get("neighbors") or {}
    import_gw = 0.0
    export_gw = 0.0
    neighbors: list[dict[str, Any]] = []
    for key, value in values.items():
        number = _num(value)
        if number is None:
            continue
        if number > 0:
            import_gw += number
            direction = "import"
        elif number < 0:
            export_gw += -number
            direction = "export"
        else:
            direction = "neutral"
        neighbors.append(
            {
                "key": key,
                "name": NEIGHBOR_NAMES.get(key, key.replace("_", " ").title()),
                "gw": round(number, 2),
                "direction": direction,
            }
        )
    neighbors.sort(key=lambda item: abs(item["gw"]), reverse=True)
    return {
        "timestamp_unix": raw.get("timestamp_unix"),
        "import_gw": round(import_gw, 2),
        "export_gw": round(export_gw, 2),
        "net_gw": round(import_gw - export_gw, 2),
        "neighbors": neighbors,
        "stand_unix": raw.get("timestamp_unix"),
        "source": "Energy-Charts cbpf (CC BY 4.0)",
        "sign_convention": raw.get("sign_convention"),
    }


def build_forecast(raw: dict[str, Any], now: float) -> dict[str, Any]:
    series = []
    for item in raw.get("series") or []:
        ts = _num(item.get("ts"))
        if ts is None:
            continue
        if ts < now - 1800 or ts > now + 48 * 3600 + 900:
            continue
        series.append(
            {
                "ts": int(ts),
                "solar_gw": _r(item.get("solar_gw"), 3),
                "wind_gw": _r(item.get("wind_gw"), 3),
                "wind_onshore_gw": _r(item.get("wind_onshore_gw"), 3),
                "wind_offshore_gw": _r(item.get("wind_offshore_gw"), 3),
                "ren_share_pct": _r(item.get("ren_share_pct"), 1),
            }
        )
    series.sort(key=lambda item: item["ts"])
    if not series:
        raise ValueError("Prognose: leere Zeitreihe")
    stand = max((p["ts"] for p in series if p["ts"] <= now + 900), default=series[0]["ts"])
    return {
        "series_48h": series,
        "stand_unix": stand,
        "source": raw.get("source") or "Energy-Charts Prognose (CC BY 4.0)",
        "errors": raw.get("errors") or [],
    }


def build_signal(raw: dict[str, Any], now: float) -> dict[str, Any]:
    series = sorted(
        [p for p in (raw.get("series") or []) if _num(p.get("ts")) is not None],
        key=lambda p: int(p["ts"]),
    )
    if not series:
        raise ValueError("Stromampel: keine Signaldaten")
    current = None
    for p in series:
        if int(p["ts"]) <= now < int(p["ts"]) + 900:
            current = p
            break
    if current is None:
        past = [p for p in series if int(p["ts"]) <= now]
        current = past[-1] if past else series[0]
    code = int(current.get("signal")) if current.get("signal") is not None else None
    color, reason = SIGNAL_META.get(code, ("grau", "unbekannt"))
    label = f"{color} ({reason})" if code is not None else "unbekannt"
    subset = [
        {
            "ts": int(p["ts"]),
            "share_pct": _r(p.get("share_pct"), 1),
            "signal": p.get("signal"),
        }
        for p in series
        if now - 3600 <= int(p["ts"]) <= now + 48 * 3600 + 900
    ]
    return {
        "current_signal": code,
        "current_label": label,
        "current_color": color,
        "current_reason": reason,
        "current_advice": SIGNAL_ADVICE.get(color, SIGNAL_ADVICE["grau"]),
        "current_share_pct": _r(current.get("share_pct"), 1),
        "current_ts": int(current["ts"]),
        "series_48h": subset,
        "stand_unix": int(current["ts"]),
        "source": "Energie-Charts Signal (CC BY 4.0)",
    }


def build_freq(raw: dict[str, Any], now: float) -> dict[str, Any]:
    latest = raw.get("latest") or {}
    points = raw.get("points") or []
    hz = _num(latest.get("hz"))
    ts = _num(latest.get("ts"))
    if hz is None and points:
        last = points[-1]
        hz = _num(last.get("hz"))
        ts = _num(last.get("ts"))
    if hz is None:
        raise ValueError("Netzfrequenz: kein aktueller Wert")
    cutoff = now - 30 * 60 - 30
    history = [
        {"ts": int(p["ts"]), "hz": round(float(p["hz"]), 4)}
        for p in points
        if _num(p.get("ts")) is not None and _num(p.get("hz")) is not None and int(p["ts"]) >= cutoff
    ]
    delta_mhz = (hz - 50.0) * 1000.0
    return {
        "hz": round(hz, 4),
        "ts": int(ts) if ts is not None else None,
        "delta_mhz": round(delta_mhz, 1),
        "in_deadband": abs(delta_mhz) <= 10.0,
        "status": "normal" if abs(delta_mhz) <= 10.0 else ("hoch" if delta_mhz > 0 else "niedrig"),
        "history": history,
        "stand_unix": int(ts) if ts is not None else None,
        "source": raw.get("source") or "Energy-Charts / Netzfrequenz (CC BY 4.0)",
    }


def build_dwd(raw: dict[str, Any], now: float) -> dict[str, Any]:
    if not isinstance(raw, dict) or "alerts" not in raw:
        raise ValueError("DWD-Warnungen: unerwartetes Format")
    return {
        "stand_unix": raw.get("stand_unix"),
        "copyright": raw.get("copyright"),
        "total_regions": raw.get("total_regions", 0),
        "total_alerts": raw.get("total_alerts", len(raw.get("alerts") or [])),
        "warning_count": raw.get("warning_count", 0),
        "severe_count": raw.get("severe_count", 0),
        "max_level": raw.get("max_level", 0),
        "by_state": raw.get("by_state") or [],
        "alerts": raw.get("alerts") or [],
        "source": raw.get("source") or "DWD WarnWetter",
    }


def build_weather(raw: dict[str, Any], now: float) -> dict[str, Any]:
    stations = raw.get("stations") or []
    if not stations:
        raise ValueError("Windfeld: keine Stationsdaten")
    return {
        "stations": stations,
        "observed": raw.get("observed"),
        "stand_unix": int(now),
        "source": raw.get("source") or "Open-Meteo / DWD ICON (CC BY 4.0)",
    }


def _hour_start(ts: int) -> int:
    return int(berlin_dt(ts).replace(minute=0, second=0, microsecond=0).timestamp())


def build_hourly_prices(
    price_series: list[dict[str, Any]],
    signal_series: list[dict[str, Any]],
    now: float,
) -> list[dict[str, Any]]:
    """Aggregiert 15-Minuten-Preise und Signale zu Stundenbalken inkl. Ampelstatus."""
    buckets: dict[int, list[dict[str, Any]]] = {}
    for point in price_series or []:
        ts = _num(point.get("ts"))
        if ts is None or _num(point.get("eur_mwh")) is None:
            continue
        buckets.setdefault(_hour_start(int(ts)), []).append(point)
    signal_buckets: dict[int, list[dict[str, Any]]] = {}
    for point in signal_series or []:
        ts = _num(point.get("ts"))
        if ts is None:
            continue
        signal_buckets.setdefault(_hour_start(int(ts)), []).append(point)

    hours: list[dict[str, Any]] = []
    for hour_ts in sorted(buckets):
        points = buckets[hour_ts]
        avg_eur = sum(float(p["eur_mwh"]) for p in points) / len(points)
        signals = [p for p in signal_buckets.get(hour_ts, []) if p.get("signal") is not None]
        code = None
        share = None
        if signals:
            codes = [int(p["signal"]) for p in signals]
            code = max(set(codes), key=codes.count)
            shares = [float(p["share_pct"]) for p in signals if _num(p.get("share_pct")) is not None]
            if shares:
                share = round(sum(shares) / len(shares), 1)
        color = SIGNAL_META.get(code, ("grau", ""))[0] if code is not None else None
        dt = berlin_dt(hour_ts)
        hours.append(
            {
                "ts": hour_ts,
                "hour": dt.hour,
                "label": dt.strftime("%H:%M"),
                "day_label": day_label(hour_ts, now),
                "eur_mwh": round(avg_eur, 2),
                "ct_kwh": round(avg_eur / 10.0, 2),
                "signal": code,
                "signal_color": color,
                "share_pct": share,
                "slots": len(points),
            }
        )
    return hours


def build_storage(raw: dict[str, Any], now: float) -> dict[str, Any]:
    """Pumpspeicher-Bilanz aus der bereits geladenen Energy-Charts-Erzeugungsreihe."""
    timestamps = [int(ts) for ts in (raw.get("unix_seconds") or [])]
    mix = raw.get("mix_gw") or {}
    pump_arr = raw.get("pump_consumption_gw") or []
    turb_arr = mix.get("pumpspeicher") or []
    items: list[tuple[int, float, float]] = []
    for i, ts in enumerate(timestamps):
        if ts > now + 1800:
            continue
        pump_val = _at(pump_arr, i)
        turb_val = _at(turb_arr, i)
        if pump_val is None and turb_val is None:
            continue
        pump = abs(pump_val) if pump_val is not None else 0.0
        turb = max(0.0, turb_val) if turb_val is not None else 0.0
        items.append((ts, round(pump, 3), round(turb, 3)))
    if not items:
        raise ValueError("Pumpspeicher: keine Leistungsdaten")
    latest_ts, current_pump, current_turb = items[-1]
    cutoff = latest_ts - 24 * 3600
    window = [item for item in items if item[0] > cutoff]
    series = [
        {
            "t": ts,
            "pump_gw": pump,
            "turb_gw": turb,
            "net_gw": round(turb - pump, 3),
        }
        for ts, pump, turb in window
    ]
    pumped_gwh = round(sum(item[1] for item in window) * 0.25, 2)
    turbined_gwh = round(sum(item[2] for item in window) * 0.25, 2)
    net_energy = round(pumped_gwh - turbined_gwh, 2)
    current_net = round(current_turb - current_pump, 3)
    if current_pump > current_turb + 0.08:
        mode, mode_label = "pumpen", "Pumpen"
    elif current_turb > current_pump + 0.08:
        mode, mode_label = "turbinen", "Turbinen"
    else:
        mode, mode_label = "bereit", "Bereit"
    summary = (
        f"Pumpspeicher DE: {mode_label} (P {_de(current_pump, 2)} / T {_de(current_turb, 2)} GW), "
        f"24 h {_de(pumped_gwh, 1)} GWh gepumpt / {_de(turbined_gwh, 1)} GWh turbiniert "
        f"(Netto {_de(net_energy, 1)} GWh)."
    )
    return {
        "is_estimate": False,
        "soc_available": False,
        "display_mode": "power_energy_only",
        "status": "live",
        "soc_pct": None,
        "soc_gwh": None,
        "capacity_gwh": 40.0,
        "installed_gw": 9.9,
        "current_mode": mode,
        "current_mode_label": mode_label,
        "current_pump_gw": current_pump,
        "current_turb_gw": current_turb,
        "current_net_gw": current_net,
        "delta_24h_pct": None,
        "delta_24h_gwh": None,
        "energy_pumped_24h_gwh": pumped_gwh,
        "energy_turbined_24h_gwh": turbined_gwh,
        "net_energy_24h_gwh": net_energy,
        "series_24h": series,
        "timestamp_unix": latest_ts,
        "stand_hm": format_hm(latest_ts),
        "points_used": len(window),
        "eta_pump": 0.88,
        "eta_turb": 0.88,
        "eta_roundtrip_pct": 77,
        "source": "Fraunhofer ISE Energy-Charts /public_power (BNetzA SMARD, CC BY 4.0)",
        "disclaimer": (
            "Gemessene Pump- und Turbinenleistung sowie 24-h-Energiebilanz aus der "
            "Energy-Charts-Erzeugungsreihe. Kein öffentlicher Füllstand (SoC) – "
            "natürliche Zuflüsse erlauben kein belastbares absolutes Speichermodell. "
            "Kapazität ~40 GWh ist ein Näherungswert."
        ),
        "soc_summary_de": summary,
    }


def build_fleet(power: dict[str, Any] | None, fleet_asset: dict[str, Any] | None) -> dict[str, Any] | None:
    """Flottenschätzung: aktuelle Erzeugung je Technologie / installierte Leistung."""
    if not isinstance(power, dict) or not isinstance(fleet_asset, dict):
        return None
    installed = fleet_asset.get("installed_gw") or {}
    mix = power.get("mix_gw") or {}
    wind_detail = power.get("wind_detail_gw") or {}
    generation = {
        "wind_onshore": wind_detail.get("onshore"),
        "wind_offshore": wind_detail.get("offshore"),
        "solar": mix.get("solar"),
        "gas": mix.get("gas"),
        "steinkohle": mix.get("steinkohle"),
        "braunkohle": mix.get("braunkohle"),
        "wasser": mix.get("wasser"),
        "pumpspeicher": mix.get("pumpspeicher"),
        "biomasse": mix.get("biomasse"),
        "muell": mix.get("muell"),
        "oel": mix.get("oel"),
        "sonstige": mix.get("sonstige"),
    }
    factors: dict[str, float | None] = {}
    for key in PLANT_UTILIZATION_KEYS:
        installed_gw = _num(installed.get(key))
        gen_gw = _num(generation.get(key))
        if installed_gw is None or installed_gw <= 0 or gen_gw is None:
            factors[key] = None
        else:
            factors[key] = round(_clamp(gen_gw / installed_gw * 100.0, 0.0, 100.0), 1)
    return {
        "meta": fleet_asset.get("meta") or {},
        "installed_gw": installed,
        "generation_gw": {k: _r(v, 3) for k, v in generation.items()},
        "factors_pct": factors,
        "battery_capacity_gwh": fleet_asset.get("battery_capacity_gwh"),
    }


def build_grid_stress(
    power: dict[str, Any] | None,
    flows: dict[str, Any] | None,
    freq: dict[str, Any] | None,
) -> dict[str, Any] | None:
    """Transparenter Live-Belastungsindex (0–100 %) aus vier Messgrößen."""
    if not isinstance(power, dict) and not isinstance(freq, dict) and not isinstance(flows, dict):
        return None
    factors: list[dict[str, Any]] = []
    load_gw = _num(power.get("load_gw")) if isinstance(power, dict) else None
    mix = (power.get("mix_gw") or {}) if isinstance(power, dict) else {}
    wind_gw = _num(mix.get("wind"))
    if load_gw is not None and load_gw > 0:
        pct = _clamp(load_gw / 75.0 * 100.0, 0.0, 100.0)
        factors.append(
            {
                "key": "load",
                "name_de": "Last-Auslastung",
                "value": round(load_gw, 2),
                "unit": "GW",
                "value_de": f"{_de(load_gw, 1)} GW",
                "weight_pct": 30,
                "load_pct": round(pct, 1),
                "contribution_pct": round(30 * pct / 100.0, 1),
                "available": True,
                "reason_de": (
                    f"{_de(load_gw, 1)} GW Netzlast "
                    f"({_de(load_gw / 75.0 * 100.0, 0)} % der 75-GW-Winterreferenz)"
                ),
            }
        )
        if wind_gw is not None:
            wind_share = wind_gw / load_gw * 100.0
            wind_pct = _clamp(wind_gw / (load_gw * 2.0 / 3.0) * 100.0, 0.0, 100.0)
            factors.append(
                {
                    "key": "wind_north_south",
                    "name_de": "Nord-Süd-Winddruck",
                    "value": round(wind_gw, 2),
                    "unit": "GW",
                    "value_de": f"{_de(wind_gw, 1)} GW",
                    "wind_share_load_pct": round(wind_share, 1),
                    "weight_pct": 30,
                    "load_pct": round(wind_pct, 1),
                    "contribution_pct": round(30 * wind_pct / 100.0, 1),
                    "available": True,
                    "reason_de": (
                        f"{_de(wind_gw, 1)} GW Wind ({_de(wind_share, 0)} % der Last – "
                        "Nord-Süd-Transport)"
                    ),
                }
            )
    if isinstance(freq, dict) and _num(freq.get("hz")) is not None:
        hz = float(freq["hz"])
        signed_mhz = round((hz - 50.0) * 1000.0, 1)
        pct = _clamp(abs(signed_mhz) / 50.0 * 100.0, 0.0, 100.0)
        factors.append(
            {
                "key": "frequency",
                "name_de": "Netzfrequenz-Abweichung",
                "value": round(abs(signed_mhz), 1),
                "freq_hz": round(hz, 3),
                "signed_mhz": signed_mhz,
                "unit": "mHz",
                "value_de": (
                    f"{_de(hz, 3)} Hz ({'+' if signed_mhz >= 0 else '−'}{_de(abs(signed_mhz), 0)} mHz)"
                ),
                "weight_pct": 20,
                "load_pct": round(pct, 1),
                "contribution_pct": round(20 * pct / 100.0, 1),
                "available": True,
                "reason_de": (
                    f"{_de(hz, 3)} Hz ({'+' if signed_mhz >= 0 else '−'}{_de(abs(signed_mhz), 0)} mHz "
                    "gegen 50-mHz-Regelband)"
                ),
            }
        )
    if isinstance(flows, dict) and _num(flows.get("net_gw")) is not None:
        net_gw = float(flows["net_gw"])
        direction = "Import" if net_gw > 0 else ("Export" if net_gw < 0 else "neutral")
        pct = _clamp(abs(net_gw) / 15.0 * 100.0, 0.0, 100.0)
        factors.append(
            {
                "key": "border_flow",
                "name_de": "Grenzfluss-Belastung",
                "value": round(abs(net_gw), 2),
                "net_gw": round(net_gw, 2),
                "direction": direction,
                "unit": "GW",
                "value_de": f"{direction} {_de(abs(net_gw), 1)} GW",
                "weight_pct": 20,
                "load_pct": round(pct, 1),
                "contribution_pct": round(20 * pct / 100.0, 1),
                "available": True,
                "reason_de": (
                    f"Netto-{direction} {_de(abs(net_gw), 1)} GW "
                    f"({_de(abs(net_gw) / 15.0 * 100.0, 0)} % der 15-GW-Referenz)"
                ),
            }
        )
    if not factors:
        return None
    available_weight = sum(int(f["weight_pct"]) for f in factors)
    raw_score = sum(float(f["contribution_pct"]) for f in factors)
    score = raw_score / available_weight * 100.0 if available_weight else 0.0
    if score < 25:
        level, label = "niedrig", "Niedrig"
    elif score < 55:
        level, label = "normal", "Normal"
    elif score < 75:
        level, label = "erhöht", "Erhöht"
    else:
        level, label = "hoch", "Hoch"
    dominant = max(factors, key=lambda f: f["contribution_pct"])["key"]
    by_key = {f["key"]: f for f in factors}
    parts = [f"Last {_de(load_gw, 1)} GW"] if load_gw is not None else []
    if "wind_north_south" in by_key:
        wf = by_key["wind_north_south"]
        parts.append(f"Wind {_de(wf['value'], 1)} GW ({_de(wf['wind_share_load_pct'], 0)} %)")
    if "frequency" in by_key:
        parts.append(f"Freq {_de(by_key['frequency']['freq_hz'], 3)} Hz")
    if "border_flow" in by_key:
        bf = by_key["border_flow"]
        parts.append(f"{bf['direction']} {_de(bf['value'], 1)} GW")
    summary = (
        f"Netzbelastung DE: {_de(score, 0)} % ({label}) – " + ", ".join(parts) + ". "
        "Live-Index aus Messwerten."
    )
    return {
        "status": "live",
        "score_pct": round(score, 1),
        "level": level,
        "label_de": label,
        "available_weight_pct": available_weight,
        "dominant_factor": dominant,
        "factors": factors,
        "summary_de": summary,
        "disclaimer": (
            "Berechneter Live-Index (0–100 %) aus gemessener Last, Wind-Anteil, "
            "Netzfrequenz und Grenzfluss – keine amtliche Netzampel der ÜNB. "
            "Gewichte: Last 30 %, Wind 30 %, Frequenz 20 %, Grenzfluss 20 %."
        ),
    }


def build_battery_overview(
    storage_stats: dict[str, Any] | None,
    price: dict[str, Any] | None,
    fleet_asset: dict[str, Any] | None,
) -> dict[str, Any] | None:
    if not isinstance(storage_stats, dict):
        return None
    bestand = storage_stats.get("bestand") or {}
    pipeline = storage_stats.get("pipeline_2030") or {}
    meta = storage_stats.get("meta") or {}
    fleet = (fleet_asset or {}).get("installed_gw") or {}
    today = (price or {}).get("today_stats") or {}
    current_eur = _num((price or {}).get("current_eur_mwh"))
    avg_eur = _num(today.get("avg_eur_mwh"))
    indicator: dict[str, Any] = {
        "code": "bereit",
        "label_de": "Regelleistung / Bereit",
        "current_eur_mwh": _r(current_eur, 2),
        "current_ct_kwh": _r(current_eur / 10.0 if current_eur is not None else None, 2),
        "avg_eur_mwh": _r(avg_eur, 2),
        "avg_ct_kwh": _r(avg_eur / 10.0 if avg_eur is not None else None, 2),
        "ratio_to_avg_pct": None,
        "reason_de": "Keine Preisvergleichsdaten verfügbar.",
    }
    if current_eur is not None and avg_eur and avg_eur > 0:
        ratio = current_eur / avg_eur
        if ratio >= 1.15:
            code, label = "entladen", "Hoher Preis / Entladen"
            reason = "Börsenpreis deutlich über Tagesschnitt – Batterien speisen ein."
        elif ratio <= 0.85:
            code, label = "laden", "Niedriger Preis / Laden"
            reason = "Börsenpreis deutlich unter Tagesschnitt – Batterien laden günstig."
        else:
            code, label = "bereit", "Regelleistung / Bereit"
            reason = "Börsenpreis nahe Tagesschnitt – Fokus auf Regelleistung / Bereitschaft."
        indicator.update(
            {
                "code": code,
                "label_de": label,
                "ratio_to_avg_pct": round(ratio * 100.0, 1),
                "reason_de": (
                    f"Börsenpreis {_de(current_eur / 10.0, 2)} ct/kWh "
                    f"({_de(ratio * 100.0, 0)} % des Tagesschnitts {_de(avg_eur / 10.0, 2)} ct/kWh) – "
                    + reason
                ),
            }
        )
    total = {
        "power_gw": bestand.get("gesamt_gw"),
        "capacity_gwh": bestand.get("gesamt_gwh"),
        "as_of": meta.get("stand_mastr"),
        "includes_home_storage": True,
        "source": "BNetzA MaStR, Auswertung Fraunhofer ISE (Stand 13.10.2026)",
        "ise_installed_gw": fleet.get("batterie"),
        "ise_installed_gwh": (fleet_asset or {}).get("battery_capacity_gwh"),
    }
    large_scale = {
        "threshold_mwh": 1.0,
        "count": bestand.get("grossspeicher_anzahl"),
        "total_gw": bestand.get("grossspeicher_gw"),
        "total_gwh": bestand.get("grossspeicher_gwh"),
        "share_of_total_capacity_pct": bestand.get("grossspeicher_kap_pct"),
        "pipeline_gw": pipeline.get("gross_geplant_gw"),
        "pipeline_gwh": pipeline.get("gross_geplant_gwh"),
    }
    summary = (
        f"Batteriespeicher DE: {bestand.get('gesamt_gw', '–')} GW / "
        f"{bestand.get('gesamt_gwh', '–')} GWh in Betrieb (inkl. Heimspeicher, MaStR 13.10.2026); "
        f"davon {bestand.get('grossspeicher_anzahl', '–')} Großspeicher >1 MWh mit "
        f"{bestand.get('grossspeicher_gw', '–')} GW / {bestand.get('grossspeicher_gwh', '–')} GWh. "
        f"Markt-Indikator: {indicator['label_de']}."
    )
    return {
        "is_estimate": True,
        "has_live_telemetry": False,
        "status": "snapshot",
        "large_scale": large_scale,
        "total_germany": total,
        "market_indicator": indicator,
        "summary_de": summary,
        "disclaimer": (
            "Bestand aus dem Marktstammdatenregister (Snapshot 13.10.2026). Für Batteriespeicher "
            "gibt es keine öffentliche Live-Füllstands-Telemetrie; der Markt-Indikator vergleicht "
            "nur den aktuellen Börsenpreis mit dem Tagesschnitt."
        ),
    }


def _enrich_today_totals(power: dict[str, Any], price_raw: dict[str, Any] | None, now: float) -> None:
    totals = power.get("today_totals") if isinstance(power, dict) else None
    if not isinstance(totals, dict):
        return
    energy_gwh = _num(totals.get("energy_gwh")) or 0.0
    points = (price_raw or {}).get("points") or []
    today_start, _tomorrow, _after = berlin_day_bounds(now)
    today_prices = [
        float(p["eur_mwh"])
        for p in points
        if _num(p.get("ts")) is not None
        and _num(p.get("eur_mwh")) is not None
        and today_start <= int(p["ts"]) <= now + 900
    ]
    if today_prices:
        avg_price = sum(today_prices) / len(today_prices)
        totals["avg_price_eur_mwh"] = round(avg_price, 1)
        totals["cost_eur_mio"] = round(energy_gwh * avg_price / 1000.0, 1)
    else:
        totals["avg_price_eur_mwh"] = None
        totals["cost_eur_mio"] = None
    totals["hours_elapsed"] = round(max(0.0, (now - today_start) / 3600.0), 1)


def _meta_for(
    source: str,
    record: dict[str, Any] | None,
    now: float,
    stale_override: int = 0,
) -> dict[str, Any]:
    spec = SOURCE_SPECS[source]
    updated = _num(record.get("updated_unix")) if record else None
    last_attempt = _num(record.get("last_attempt_unix")) if record else None
    age = max(0.0, now - updated) if updated is not None else None
    stale_after = stale_override or int(spec["stale_after"])
    has_data = bool(record and record.get("payload") not in (None, {}, []))
    stale = (not has_data) or (age is not None and age > stale_after)
    return {
        "label": spec["label"],
        "interval_s": int(spec["interval"]),
        "stale_after_s": stale_after,
        "has_data": has_data,
        "ok": bool(record and record.get("ok")),
        "updated_unix": int(updated) if updated is not None else None,
        "updated_iso": to_iso(updated),
        "last_attempt_unix": int(last_attempt) if last_attempt is not None else None,
        "age_s": round(age, 1) if age is not None else None,
        "stale": stale,
        "error": record.get("error") if record else "noch nicht geladen",
    }


_BUILDERS: dict[str, Callable[[dict[str, Any], float], dict[str, Any]]] = {
    "power": build_power,
    "price": build_price,
    "signal": build_signal,
    "forecast": build_forecast,
    "freq": build_freq,
    "dwd": build_dwd,
    "weather": build_weather,
}

OPTIONAL_SOURCES = {"weather"}


def build_live(
    records: dict[str, dict[str, Any] | None],
    now: float,
    stale_override: int = 0,
    storage_stats: dict[str, Any] | None = None,
    fleet_asset: dict[str, Any] | None = None,
    assets_dir: Path | None = None,
) -> dict[str, Any]:
    """Erzeugt die komplette /api/live-Antwort aus den gespeicherten Quellständen."""
    if storage_stats is None:
        storage_stats = _load_asset_json("storage_stats.json", assets_dir)
    if fleet_asset is None:
        fleet_asset = _load_asset_json("fleet.json", assets_dir)
    sources_meta = {
        source: _meta_for(source, records.get(source), now, stale_override)
        for source in SOURCE_SPECS
    }
    sections: dict[str, Any] = {}
    errors: dict[str, str] = {}
    # Flows haben eine eigene Builder-Signatur ohne now
    for source in ("power", "price", "signal", "forecast", "freq", "dwd", "weather"):
        meta = sources_meta[source]
        record = records.get(source)
        if not meta["has_data"] or not record:
            continue
        try:
            sections[source] = _BUILDERS[source](record.get("payload") or {}, now)
        except Exception as exc:  # defekter Cache soll die API nicht lahmlegen
            errors[source] = f"{type(exc).__name__}: {exc}"
    if sources_meta["flows"]["has_data"] and records.get("flows"):
        try:
            sections["flows"] = build_flows(records["flows"].get("payload") or {})
        except Exception as exc:
            errors["flows"] = f"{type(exc).__name__}: {exc}"

    for source, message in list(errors.items()):
        if source in sources_meta:
            sources_meta[source]["error"] = sources_meta[source]["error"] or message
            sources_meta[source]["stale"] = True

    power_section = sections.get("power")
    price_section = sections.get("price")
    power_payload = (records.get("power") or {}).get("payload")
    if isinstance(power_section, dict):
        price_payload = (records.get("price") or {}).get("payload")
        _enrich_today_totals(power_section, price_payload, now)
    if isinstance(price_section, dict):
        try:
            price_section["hourly_48h"] = build_hourly_prices(
                price_section.get("series_48h") or [],
                (sections.get("signal") or {}).get("series_48h") or [],
                now,
            )
        except Exception as exc:
            errors["price_hourly"] = f"{type(exc).__name__}: {exc}"

    storage_section = None
    if isinstance(power_payload, dict):
        try:
            storage_section = build_storage(power_payload, now)
        except Exception as exc:
            errors["storage"] = f"{type(exc).__name__}: {exc}"

    fleet_section = build_fleet(power_section, fleet_asset)
    grid_stress = None
    try:
        grid_stress = build_grid_stress(power_section, sections.get("flows"), sections.get("freq"))
    except Exception as exc:
        errors["grid_stress"] = f"{type(exc).__name__}: {exc}"
    battery_overview = None
    try:
        battery_overview = build_battery_overview(storage_stats, price_section, fleet_asset)
    except Exception as exc:
        errors["battery_overview"] = f"{type(exc).__name__}: {exc}"

    ready = bool(power_section and price_section)
    core_stale = any(sources_meta[s]["stale"] for s in CORE_SOURCES)
    degraded = any(
        m["stale"] or m["error"]
        for source, m in sources_meta.items()
        if source not in OPTIONAL_SOURCES
    )
    updated_candidates = [
        sources_meta[s]["updated_unix"] for s in CORE_SOURCES if sources_meta[s]["updated_unix"]
    ]
    updated_unix = max(updated_candidates) if updated_candidates else None

    payload: dict[str, Any] = {
        "ready": ready,
        "updated_unix": updated_unix,
        "updated_iso": to_iso(updated_unix),
        "stale": bool(core_stale),
        "degraded": degraded,
        "sources": sources_meta,
        "errors": {**{s: meta["error"] for s, meta in sources_meta.items() if meta["error"]}, **errors},
        "power": power_section,
        "price": price_section,
        "flows": sections.get("flows"),
        "forecast": sections.get("forecast"),
        "signal": sections.get("signal"),
        "freq": sections.get("freq"),
        "dwd": sections.get("dwd"),
        "weather": sections.get("weather"),
        "storage_soc": storage_section,
        "battery_overview": battery_overview,
        "storage_stats": storage_stats,
        "grid_stress": grid_stress,
        "fleet": fleet_section,
        "mix_order": MIX_ORDER,
        "mix_labels": MIX_LABELS,
        "co2_factors": CO2_FACTORS,
        "meta": {
            "application": "Stromnetz Live",
            "version": VERSION,
            "license_note": (
                "Datenquellen: Fraunhofer ISE Energy-Charts / BNetzA SMARD (CC BY 4.0), "
                "DWD WarnWetter (CC BY 4.0 / GeoNutzV), Open-Meteo (CC BY 4.0), "
                "BNetzA MaStR (dl-de/by-2-0), OSM (ODbL)"
            ),
        },
    }
    return payload


def build_freq_payload(
    record: dict[str, Any] | None,
    now: float,
    stale_override: int = 0,
) -> dict[str, Any]:
    meta = _meta_for("freq", record, now, stale_override)
    freq = None
    error = meta.get("error")
    if meta["has_data"] and record:
        try:
            freq = build_freq(record.get("payload") or {}, now)
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"
            meta["stale"] = True
    if freq is not None:
        freq["age_s"] = round(max(0.0, now - (freq.get("ts") or now)), 1)
        freq["stale"] = bool(meta["stale"])
    return {
        "ok": bool(freq is not None and not meta["stale"]),
        "updated_unix": meta["updated_unix"],
        "updated_iso": meta["updated_iso"],
        "stale": meta["stale"],
        "error": error,
        "freq": freq,
        "source_meta": meta,
    }
