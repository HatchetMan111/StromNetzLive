"""Adapter für Fraunhofer ISE Energy-Charts (CC BY 4.0)."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

import httpx

from ..timeutil import iso_z, iso_seconds_z, parse_iso_unix

logger = logging.getLogger("stromnetz_live.energy_charts")

BASE = "https://api.energy-charts.info"
DWD_URL = "https://www.dwd.de/DWD/warnungen/warnapp/json/warnings.json"

# Mix-Schlüssel, die roh aus den Energy-Charts-Serien gebildet werden.
RAW_MIX_KEYS = [
    "wind_onshore",
    "wind_offshore",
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

# Energy-Charts-Produktionstyp -> (Mix-Schlüssel, Faktor)
TYPE_TO_MIX: dict[str, tuple[str, float]] = {
    "Wind onshore": ("wind_onshore", 0.001),
    "Wind offshore": ("wind_offshore", 0.001),
    "Solar": ("solar", 0.001),
    "Biomass": ("biomasse", 0.001),
    "Hydro Run-of-River": ("wasser", 0.001),
    "Hydro water reservoir": ("wasser", 0.001),
    "Hydro pumped storage": ("pumpspeicher", 0.001),
    "Fossil gas": ("gas", 0.001),
    "Fossil coal-derived gas": ("gas", 0.001),
    "Fossil brown coal / lignite": ("braunkohle", 0.001),
    "Fossil hard coal": ("steinkohle", 0.001),
    "Waste": ("muell", 0.001),
    "Fossil oil": ("oel", 0.001),
    "Others": ("sonstige", 0.001),
    "Geothermal": ("sonstige", 0.001),
}

class SourceHttpError(RuntimeError):
    """HTTP-Fehler einer Quelle, optional mit Retry-After (Sekunden)."""

    def __init__(self, message: str, status_code: int | None = None, retry_after: float | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.retry_after = retry_after


def _parse_retry_after(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return max(0.0, float(str(value).strip()))
    except (TypeError, ValueError):
        return None


NEIGHBOR_NAMES: dict[str, str] = {
    "austria": "Österreich",
    "belgium": "Belgien",
    "czech_republic": "Tschechien",
    "denmark": "Dänemark",
    "france": "Frankreich",
    "luxembourg": "Luxemburg",
    "netherlands": "Niederlande",
    "norway": "Norwegen",
    "poland": "Polen",
    "sweden": "Schweden",
    "switzerland": "Schweiz",
}


# Globaler Request-Pacer für Energy-Charts: schützt vor HTTP 429 bei Kaltstart
# und Parallellabrufen (Prognose holt mehrere Zeitreihen gleichzeitig).
MIN_REQUEST_GAP = 1.0
MAX_REQUEST_ATTEMPTS = 4
_EC_LOCK: asyncio.Lock | None = None
_EC_LAST_REQUEST = 0.0
_EC_COOLDOWN_UNTIL = 0.0


def _ec_lock() -> asyncio.Lock:
    global _EC_LOCK
    if _EC_LOCK is None:
        _EC_LOCK = asyncio.Lock()
    return _EC_LOCK


async def _get_json(
    client: httpx.AsyncClient, url: str, params: dict[str, Any] | None = None
) -> Any:
    global _EC_LAST_REQUEST, _EC_COOLDOWN_UNTIL
    for attempt in range(MAX_REQUEST_ATTEMPTS):
        try:
            async with _ec_lock():
                now = time.monotonic()
                wait_until = max(_EC_COOLDOWN_UNTIL, _EC_LAST_REQUEST + MIN_REQUEST_GAP)
                delay = wait_until - now
                if delay > 0:
                    await asyncio.sleep(delay)
                response = await client.get(url, params=params)
                _EC_LAST_REQUEST = time.monotonic()
        except httpx.TransportError as exc:
            # Verbindungsabbruch/Reset durch Upstream: kurz warten und erneut versuchen.
            if attempt + 1 < MAX_REQUEST_ATTEMPTS:
                backoff = min(1.5 * (attempt + 1), 5.0)
                logger.warning(
                    "Energy-Charts Transportfehler (%s) – Retry %d/%d in %.1f s (%s)",
                    type(exc).__name__,
                    attempt + 2,
                    MAX_REQUEST_ATTEMPTS,
                    backoff,
                    url,
                )
                await asyncio.sleep(backoff)
                continue
            raise

        if response.status_code == 429:
            retry_after = _parse_retry_after(response.headers.get("Retry-After"))
            cooldown = retry_after if retry_after is not None else 6.0 * (attempt + 1)
            cooldown = min(max(cooldown, 3.0), 30.0)
            _EC_COOLDOWN_UNTIL = max(_EC_COOLDOWN_UNTIL, time.monotonic() + cooldown)
            if attempt + 1 < MAX_REQUEST_ATTEMPTS:
                logger.warning(
                    "Energy-Charts HTTP 429 – warte %.0f s vor Retry %d/%d (%s)",
                    cooldown,
                    attempt + 2,
                    MAX_REQUEST_ATTEMPTS,
                    url,
                )
                await asyncio.sleep(cooldown)
                continue
            raise SourceHttpError(
                f"Energy-Charts {url} lieferte HTTP 429 (Rate-Limit)",
                status_code=429,
                retry_after=cooldown,
            )
        if response.status_code >= 500 and attempt + 1 < MAX_REQUEST_ATTEMPTS:
            backoff = min(1.5 * (attempt + 1), 5.0)
            logger.warning(
                "Energy-Charts HTTP %d – Retry %d/%d in %.1f s (%s)",
                response.status_code,
                attempt + 2,
                MAX_REQUEST_ATTEMPTS,
                backoff,
                url,
            )
            await asyncio.sleep(backoff)
            continue
        if response.status_code >= 400:
            raise SourceHttpError(
                f"Energy-Charts {url} lieferte HTTP {response.status_code}",
                status_code=response.status_code,
            )
        return response.json()
    raise SourceHttpError(f"Energy-Charts {url}: Retry-Limit erreicht", status_code=429)  # pragma: no cover


def _r(value: float | None, digits: int = 3) -> float | None:
    if value is None:
        return None
    try:
        return round(float(value), digits)
    except (TypeError, ValueError):
        return None


def _clean_series(values: list[Any], scale: float = 1.0, digits: int = 3) -> list[float | None]:
    return [None if v is None else _r(float(v) * scale, digits) for v in values]


def parse_public_power(payload: dict[str, Any]) -> dict[str, Any]:
    """Normalisiert die Energy-Charts-/public_power-Antwort auf 15-min-Serien in GW."""
    timestamps = [int(ts) for ts in (payload.get("unix_seconds") or [])]
    n = len(timestamps)
    types: dict[str, list[Any]] = {}
    for entry in payload.get("production_types") or []:
        if isinstance(entry, dict) and entry.get("name"):
            types[str(entry["name"])] = list(entry.get("data") or [])

    mix: dict[str, list[float | None]] = {key: [None] * n for key in RAW_MIX_KEYS}
    for type_name, (key, scale) in TYPE_TO_MIX.items():
        data = types.get(type_name)
        if not data:
            continue
        for i in range(min(n, len(data))):
            value = data[i]
            if value is None:
                continue
            current = mix[key][i]
            mix[key][i] = _r((current or 0.0) + float(value) * scale, 3)

    gas_detail = {
        "erdgas": _clean_series(types.get("Fossil gas") or [], 0.001),
        "prozessgas": _clean_series(types.get("Fossil coal-derived gas") or [], 0.001),
    }
    if len(gas_detail["erdgas"]) < n:
        gas_detail["erdgas"] += [None] * (n - len(gas_detail["erdgas"]))
    if len(gas_detail["prozessgas"]) < n:
        gas_detail["prozessgas"] += [None] * (n - len(gas_detail["prozessgas"]))

    def series(name: str, scale: float = 1.0, digits: int = 3) -> list[float | None]:
        out = _clean_series(types.get(name) or [], scale, digits)
        if len(out) < n:
            out += [None] * (n - len(out))
        return out[:n]

    return {
        "unix_seconds": timestamps,
        "mix_gw": mix,
        "gas_detail_gw": gas_detail,
        "load_gw": series("Load", 0.001),
        "residual_load_gw": series("Residual load", 0.001),
        "renewable_share_gen_pct": series("Renewable share of generation", 1.0, 2),
        "renewable_share_load_pct": series("Renewable share of load", 1.0, 2),
        "pump_consumption_gw": series("Hydro pumped storage consumption", 0.001),
        "cross_border_gw": series("Cross border electricity trading", 0.001),
        "source": "Fraunhofer ISE Energy-Charts (CC BY 4.0)",
    }


def parse_price(payload: dict[str, Any]) -> dict[str, Any]:
    timestamps = payload.get("unix_seconds") or []
    prices = payload.get("price") or []
    points: list[dict[str, float | int]] = []
    for ts, price in zip(timestamps, prices):
        if price is None:
            continue
        try:
            eur = float(price)
        except (TypeError, ValueError):
            continue
        points.append(
            {
                "ts": int(ts),
                "eur_mwh": round(eur, 2),
                "ct_kwh": round(eur / 10.0, 3),
            }
        )
    points.sort(key=lambda item: item["ts"])
    return {
        "points": points,
        "license": payload.get("license_info")
        or "CC BY 4.0, Bundesnetzagentur | SMARD.de / Energy-Charts",
    }


def parse_cbpf(payload: dict[str, Any]) -> dict[str, Any]:
    history: list[dict[str, Any]] = []
    for item in payload.get("data") or []:
        if not isinstance(item, dict):
            continue
        ts = parse_iso_unix(item.get("timestamp"))
        values = item.get("values") or {}
        if ts is None or not isinstance(values, dict):
            continue
        clean: dict[str, float] = {}
        for key, value in values.items():
            if value is None:
                continue
            try:
                clean[str(key)] = round(float(value), 3)
            except (TypeError, ValueError):
                continue
        history.append({"ts": int(ts), "values": clean})
    history.sort(key=lambda item: item["ts"])
    if not history:
        raise ValueError("Energy-Charts cbpf: keine Flussdaten")
    latest = history[-1]
    neighbors = {k: v for k, v in latest["values"].items() if k != "sum"}
    return {
        "timestamp_unix": latest["ts"],
        "neighbors": neighbors,
        "sum_gw": latest["values"].get("sum"),
        "history": history,
        "sign_convention": (payload.get("attributes") or {}).get("sign_convention")
        or "positive = import, negative = export",
        "source": payload.get("license") or "Energy-Charts cbpf (CC BY 4.0)",
    }


def parse_signal(payload: dict[str, Any]) -> dict[str, Any]:
    series: list[dict[str, Any]] = []
    for item in payload.get("data") or []:
        if not isinstance(item, dict):
            continue
        ts = parse_iso_unix(item.get("timestamp"))
        values = item.get("values") or {}
        if ts is None or not isinstance(values, dict):
            continue
        share = values.get("share")
        signal = values.get("signal")
        series.append(
            {
                "ts": int(ts),
                "share_pct": None if share is None else round(float(share), 2),
                "signal": None if signal is None else int(signal),
            }
        )
    series.sort(key=lambda item: item["ts"])
    if not series:
        raise ValueError("Energy-Charts signal: keine Signaldaten")
    return {
        "series": series,
        "source": "Fraunhofer ISE Energy-Charts Signal (CC BY 4.0)",
    }


def _forecast_map(payload: dict[str, Any], key: str) -> dict[int, float]:
    out: dict[int, float] = {}
    for item in payload.get("data") or []:
        if not isinstance(item, dict):
            continue
        ts = parse_iso_unix(item.get("timestamp"))
        values = item.get("values") or {}
        if ts is None or not isinstance(values, dict):
            continue
        value = values.get(key)
        if value is None:
            continue
        try:
            out[int(ts)] = round(float(value) * 0.001, 3)  # MW -> GW
        except (TypeError, ValueError):
            continue
    return out


def parse_ren_share_forecast(payload: dict[str, Any]) -> dict[int, dict[str, float | None]]:
    timestamps = payload.get("unix_seconds") or []

    def arr(name: str) -> list[Any]:
        return list(payload.get(name) or [])

    ren, solar, won, woff = (
        arr("ren_share"),
        arr("solar_share"),
        arr("wind_onshore_share"),
        arr("wind_offshore_share"),
    )
    out: dict[int, dict[str, float | None]] = {}
    for i, ts in enumerate(timestamps):
        def pick(values: list[Any]) -> float | None:
            if i >= len(values) or values[i] is None:
                return None
            return round(float(values[i]), 2)

        out[int(ts)] = {
            "ren_share_pct": pick(ren),
            "solar_share_pct": pick(solar),
            "wind_onshore_share_pct": pick(won),
            "wind_offshore_share_pct": pick(woff),
        }
    return out


async def fetch_power(client: httpx.AsyncClient, now: float) -> dict[str, Any]:
    payload = await _get_json(
        client,
        f"{BASE}/public_power",
        {"country": "de", "start": iso_z(now - 24 * 3600), "end": iso_z(now + 1800)},
    )
    parsed = parse_public_power(payload)
    if not parsed["unix_seconds"]:
        raise ValueError("Energy-Charts public_power: leere Antwort")
    return parsed


async def fetch_price(client: httpx.AsyncClient, now: float) -> dict[str, Any]:
    payload = await _get_json(
        client,
        f"{BASE}/price",
        {"bzn": "DE-LU", "start": iso_z(now - 24 * 3600), "end": iso_z(now + 48 * 3600)},
    )
    parsed = parse_price(payload)
    if not parsed["points"]:
        raise ValueError("Energy-Charts price: keine Preisdaten")
    return parsed


async def fetch_flows(client: httpx.AsyncClient, now: float) -> dict[str, Any]:
    payload = await _get_json(client, f"{BASE}/v2/cbpf", {"country": "de"})
    return parse_cbpf(payload)


async def fetch_signal(client: httpx.AsyncClient, now: float) -> dict[str, Any]:
    payload = await _get_json(client, f"{BASE}/v2/signal", {"country": "de"})
    return parse_signal(payload)


async def fetch_forecast(client: httpx.AsyncClient, now: float) -> dict[str, Any]:
    production_types = ("solar", "wind_onshore", "wind_offshore")
    tasks = [
        _get_json(
            client,
            f"{BASE}/v2/public_power_forecast",
            {"country": "de", "production_type": pt},
        )
        for pt in production_types
    ]
    tasks.append(_get_json(client, f"{BASE}/ren_share_forecast", {"country": "de"}))
    results = await asyncio.gather(*tasks, return_exceptions=True)

    maps: dict[str, dict[int, float]] = {}
    errors: list[str] = []
    for pt, result in zip(production_types, results[:3]):
        if isinstance(result, Exception):
            errors.append(f"{pt}: {type(result).__name__}: {result}")
            maps[pt] = {}
        else:
            try:
                maps[pt] = _forecast_map(result, pt)
            except Exception as exc:  # pragma: no cover - defensiv
                errors.append(f"{pt}: {exc}")
                maps[pt] = {}
    if not any(maps.values()):
        raise RuntimeError("Energy-Charts Prognose: alle Abrufe fehlgeschlagen – " + "; ".join(errors))

    shares: dict[int, dict[str, float | None]] = {}
    ren_result = results[3]
    if isinstance(ren_result, Exception):
        errors.append(f"ren_share: {type(ren_result).__name__}: {ren_result}")
    else:
        try:
            shares = parse_ren_share_forecast(ren_result)
        except Exception as exc:  # pragma: no cover
            errors.append(f"ren_share: {exc}")

    solar = maps.get("solar", {})
    onshore = maps.get("wind_onshore", {})
    offshore = maps.get("wind_offshore", {})
    timestamps = sorted(set(solar) | set(onshore) | set(offshore) | set(shares))

    series: list[dict[str, Any]] = []
    for ts in timestamps:
        if ts < now - 3600 or ts > now + 50 * 3600:
            continue
        s = solar.get(ts)
        on = onshore.get(ts)
        off = offshore.get(ts)
        wind = None if (on is None and off is None) else round((on or 0.0) + (off or 0.0), 3)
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
    return {
        "series": series,
        "errors": errors,
        "source": "Fraunhofer ISE Energy-Charts Prognose (CC BY 4.0)",
    }


def parse_frequency(payload: dict[str, Any]) -> dict[str, Any]:
    points: list[dict[str, Any]] = []
    for item in payload.get("data") or []:
        if not isinstance(item, dict):
            continue
        ts = parse_iso_unix(item.get("timestamp"))
        values = item.get("values") or {}
        if ts is None or not isinstance(values, dict):
            continue
        hz = values.get("frequency")
        if hz is None:
            continue
        try:
            points.append({"ts": int(round(ts)), "hz": round(float(hz), 4)})
        except (TypeError, ValueError):
            continue
    points.sort(key=lambda item: item["ts"])
    if not points:
        raise ValueError("Energy-Charts frequency: keine Frequenzdaten")
    return {"points": points}


async def fetch_freq(client: httpx.AsyncClient, now: float) -> dict[str, Any]:
    payload = await _get_json(
        client,
        f"{BASE}/v2/frequency",
        {
            "region": "DE-Freiburg",
            "start": iso_seconds_z(now - 35 * 60),
            "end": iso_seconds_z(now - 5),
        },
    )
    parsed = parse_frequency(payload)
    points = parsed["points"]
    # Für die 30-Minuten-Sparkline reicht 3-Sekunden-Auflösung; der letzte Wert bleibt exakt.
    sampled = [point for i, point in enumerate(points) if i % 3 == 0]
    if points and (not sampled or sampled[-1]["ts"] != points[-1]["ts"]):
        sampled.append(points[-1])
    return {
        "points": sampled,
        "latest": points[-1],
        "raw_points": len(points),
        "sampled_seconds": 3,
        "source": "Fraunhofer ISE Energy-Charts / Netzfrequenz (CC BY 4.0)",
    }
