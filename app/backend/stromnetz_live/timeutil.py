"""Zeit- und Zeitzonen-Helfer (UTC intern, Europe/Berlin für Anzeige)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

try:
    from zoneinfo import ZoneInfo

    BERLIN = ZoneInfo("Europe/Berlin")
except Exception:  # pragma: no cover - Fallback falls tzdata fehlt
    BERLIN = timezone(timedelta(hours=1))


def now_unix() -> float:
    return datetime.now(timezone.utc).timestamp()


def to_iso(ts: float | int | None) -> str | None:
    if ts is None:
        return None
    return datetime.fromtimestamp(float(ts), tz=timezone.utc).isoformat(timespec="seconds")


def iso_z(ts: float | int) -> str:
    """Format wie von Energy-Charts erwartet: 2026-12-21T18:00Z."""
    return datetime.fromtimestamp(float(ts), tz=timezone.utc).strftime("%Y-%m-%dT%H:%MZ")


def iso_seconds_z(ts: float | int) -> str:
    return datetime.fromtimestamp(float(ts), tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso_unix(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    raw = str(value).strip()
    if not raw:
        return None
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(raw)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.timestamp()


def berlin_dt(ts: float | int) -> datetime:
    return datetime.fromtimestamp(float(ts), tz=BERLIN)


def berlin_day_bounds(now_ts: float | int) -> tuple[float, float, float]:
    """Liefert (Beginn heute, Beginn morgen, Beginn übermorgen) in Berliner Zeit."""
    local = berlin_dt(now_ts)
    start = datetime(local.year, local.month, local.day, tzinfo=BERLIN)
    tomorrow = start + timedelta(days=1)
    day_after = start + timedelta(days=2)
    return start.timestamp(), tomorrow.timestamp(), day_after.timestamp()


def format_hm(ts: float | int | None) -> str:
    if ts is None:
        return "--:--"
    return berlin_dt(ts).strftime("%H:%M")


def day_label(ts: float | int, now_ts: float | int) -> str:
    a = berlin_dt(ts).date()
    b = berlin_dt(now_ts).date()
    delta = (a - b).days
    if delta == 0:
        return "Heute"
    if delta == 1:
        return "Morgen"
    if delta == 2:
        return "Übermorgen"
    return berlin_dt(ts).strftime("%d.%m.")
