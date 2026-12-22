"""Konfiguration und Quellen-Takte für Stromnetz Live."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

VERSION = "1.1.0"

# Quelle -> Label, Poll-Intervall (s), Stale-Grenze (s)
SOURCE_SPECS: dict[str, dict[str, Any]] = {
    # Energy-Charts liefert die meisten Zeitreihen in 15-Minuten-Auflösung.
    # Die Takte sind bewusst konservativ, damit Rate-Limits (HTTP 429) nicht greifen.
    "power": {"label": "Strommix", "interval": 180, "stale_after": 900},
    "price": {"label": "Börsenpreis", "interval": 300, "stale_after": 1200},
    "flows": {"label": "Nachbarländer", "interval": 300, "stale_after": 1200},
    "forecast": {"label": "Prognose", "interval": 900, "stale_after": 2400},
    "signal": {"label": "Stromampel", "interval": 600, "stale_after": 1800},
    "freq": {"label": "Netzfrequenz", "interval": 60, "stale_after": 300},
    "dwd": {"label": "DWD-Warnungen", "interval": 180, "stale_after": 900},
    "weather": {"label": "Windfeld", "interval": 600, "stale_after": 2400},
}

CORE_SOURCES = ("power", "price", "flows", "freq")


def _bool_env(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _int_env(name: str, default: int, minimum: int | None = None, maximum: int | None = None) -> int:
    try:
        value = int(os.environ.get(name, str(default)))
    except (TypeError, ValueError):
        value = default
    if minimum is not None:
        value = max(minimum, value)
    if maximum is not None:
        value = min(maximum, value)
    return value


def _float_env(name: str, default: float, minimum: float | None = None) -> float:
    try:
        value = float(os.environ.get(name, str(default)))
    except (TypeError, ValueError):
        value = default
    if minimum is not None:
        value = max(minimum, value)
    return value


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    db_path: Path
    frontend_dist: Path
    assets_dir: Path
    port: int = 8796
    http_timeout: float = 20.0
    user_agent: str = (
        f"StromnetzLive/{VERSION} (+https://github.com/HatchetMan111/StromNetzLive)"
    )
    scheduler_enabled: bool = True
    stale_after_seconds: int = 0  # 0 = Quellen-Standard

    @classmethod
    def from_env(cls) -> "Settings":
        backend_dir = Path(__file__).resolve().parent.parent
        data_dir = Path(os.environ.get("SL_DATA_DIR", "/var/lib/stromnetz-live"))
        db_path = Path(os.environ.get("SL_DB_PATH", str(data_dir / "state.db")))
        frontend_dist = Path(
            os.environ.get("SL_FRONTEND_DIST", str(backend_dir.parent / "frontend" / "dist"))
        )
        assets_dir = Path(os.environ.get("SL_ASSETS_DIR", str(backend_dir / "assets")))
        return cls(
            data_dir=data_dir,
            db_path=db_path,
            frontend_dist=frontend_dist,
            assets_dir=assets_dir,
            port=_int_env("SL_PORT", 8796, 1, 65535),
            http_timeout=_float_env("SL_HTTP_TIMEOUT", 20.0, 3.0),
            user_agent=os.environ.get(
                "SL_USER_AGENT",
                f"StromnetzLive/{VERSION} (+https://github.com/HatchetMan111/StromNetzLive)",
            ),
            scheduler_enabled=_bool_env("SL_SCHEDULER_ENABLED", True),
            stale_after_seconds=_int_env("SL_STALE_AFTER_SECONDS", 0, 0, 7 * 86400),
        )
