"""Aggregation der Quellen-Rohdaten zu einer Live-Snapshot-Struktur."""

from __future__ import annotations

import math
from typing import Any, Callable

from .config import CORE_SOURCES, SOURCE_SPECS
from .sources.energy_charts import NEIGHBOR_NAMES, RAW_MIX_KEYS
from .timeutil import berlin_day_bounds, day_label, format_hm, to_iso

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

SIGNAL_META: dict[int, tuple[str, str]] = {
    -1: ("rot", "Netzengpass"),
    0: ("rot", "geringer Erneuerbaren-Anteil"),
    1: ("gelb", "durchschnittlicher Erneuerbaren-Anteil"),
    2: ("grün", "hoher Erneuerbaren-Anteil"),
}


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

    return {
        "current_eur_mwh": current["eur_mwh"],
        "current_ct_kwh": round(current["ct_kwh"], 2),
        "current_ts": current["ts"],
        "min_eur_mwh": round(min(prices), 2) if prices else None,
        "max_eur_mwh": round(max(prices), 2) if prices else None,
        "avg_eur_mwh": round(sum(prices) / len(prices), 2) if prices else None,
        "best_window_3h": best_3h,
        "peak_window_1h": peak_1h,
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
}


def build_live(
    records: dict[str, dict[str, Any] | None],
    now: float,
    stale_override: int = 0,
) -> dict[str, Any]:
    """Erzeugt die komplette /api/live-Antwort aus den gespeicherten Quellständen."""
    sources_meta = {
        source: _meta_for(source, records.get(source), now, stale_override)
        for source in SOURCE_SPECS
    }
    sections: dict[str, Any] = {}
    errors: dict[str, str] = {}
    # Flows haben eine eigene Builder-Signatur ohne now
    for source in ("power", "price", "signal", "forecast", "freq", "dwd"):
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
    if isinstance(power_section, dict):
        price_payload = (records.get("price") or {}).get("payload")
        _enrich_today_totals(power_section, price_payload, now)

    ready = bool(power_section and price_section)
    core_stale = any(sources_meta[s]["stale"] for s in CORE_SOURCES)
    degraded = any(m["stale"] or m["error"] for m in sources_meta.values())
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
        "mix_order": MIX_ORDER,
        "mix_labels": MIX_LABELS,
        "co2_factors": CO2_FACTORS,
        "meta": {
            "application": "Stromnetz Live",
            "version": "1.0.0",
            "license_note": "Datenquellen: Fraunhofer ISE Energy-Charts / BNetzA SMARD (CC BY 4.0), DWD WarnWetter (CC BY 4.0 / GeoNutzV)",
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
