"""FastAPI-Anwendung von Stromnetz Live."""

from __future__ import annotations

import logging
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .aggregation import build_freq_payload, build_live
from .config import CORE_SOURCES, SOURCE_SPECS, VERSION, Settings
from .scheduler import Fetcher, Scheduler
from .store import Store

logger = logging.getLogger("stromnetz_live")

CSP = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob: https://*.tile.openstreetmap.org https://tile.openstreetmap.org; "
    "connect-src 'self'; "
    "font-src 'self' data:; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "frame-ancestors 'self'"
)

ASSET_FILES = {
    "de_map.json": "application/json; charset=utf-8",
    "plants.json": "application/json; charset=utf-8",
    "state_centroids.json": "application/json; charset=utf-8",
    "storage_stats.json": "application/json; charset=utf-8",
    "fleet.json": "application/json; charset=utf-8",
}


def create_app(
    settings: Settings | None = None,
    fetchers: dict[str, Fetcher] | None = None,
) -> FastAPI:
    settings = settings or Settings.from_env()
    store = Store(settings.db_path)
    scheduler = Scheduler(settings, store, fetchers)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        store.init_schema()
        await scheduler.start()
        try:
            yield
        finally:
            await scheduler.stop()

    app = FastAPI(
        title="Stromnetz Live",
        version=VERSION,
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
    )
    app.state.settings = settings
    app.state.store = store
    app.state.scheduler = scheduler

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            origin = request.headers.get("origin")
            if origin:
                host = request.headers.get("host", "")
                allowed = {f"http://{host}", f"https://{host}"}
                if origin not in allowed:
                    return JSONResponse(
                        status_code=403,
                        content={"detail": "Cross-Origin-Anfrage blockiert."},
                        headers={
                            "X-Content-Type-Options": "nosniff",
                            "Content-Security-Policy": CSP,
                        },
                    )
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        # OSM-Kacheln benötigen bei striktem Referrer-Schutz einen Origin-Referer.
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault(
            "Permissions-Policy", "geolocation=(), microphone=(), camera=(), payment=()"
        )
        response.headers.setdefault("Content-Security-Policy", CSP)
        return response

    def _source_states(records: dict[str, dict[str, Any] | None], now: float) -> dict[str, str]:
        states: dict[str, str] = {}
        for source, spec in SOURCE_SPECS.items():
            record = records.get(source)
            if not record or record.get("payload") in (None, {}, []):
                states[source] = "pending"
                continue
            updated = record.get("updated_unix")
            age = max(0.0, now - float(updated)) if updated else None
            stale_after = settings.stale_after_seconds or int(spec["stale_after"])
            if age is not None and age > stale_after:
                states[source] = "stale"
            elif not record.get("ok"):
                states[source] = "stale"
            else:
                states[source] = "ok"
        return states

    @app.get("/health")
    @app.get("/api/health")
    def health() -> dict[str, Any]:
        now = time.time()
        try:
            records = store.get_all()
        except Exception:
            records = {}
        states = _source_states(records, now)
        counts = {"ok": 0, "stale": 0, "pending": 0}
        for state in states.values():
            counts[state] = counts.get(state, 0) + 1
        core_ready = all(states.get(source) == "ok" for source in CORE_SOURCES)
        return {
            "status": "ok",
            "version": VERSION,
            "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "core_ready": core_ready,
            "sources": {"total": len(SOURCE_SPECS), **counts},
        }

    @app.get("/api/live")
    def api_live(response: Response) -> dict[str, Any]:
        response.headers["Cache-Control"] = "no-store"
        now = time.time()
        records = store.get_all()
        return build_live(
            records,
            now,
            settings.stale_after_seconds,
            assets_dir=settings.assets_dir,
        )

    @app.get("/api/freq")
    def api_freq(response: Response) -> dict[str, Any]:
        response.headers["Cache-Control"] = "no-store"
        now = time.time()
        record = store.get("freq")
        return build_freq_payload(record, now, settings.stale_after_seconds)

    @app.get("/api/sources")
    def api_sources(response: Response) -> dict[str, Any]:
        response.headers["Cache-Control"] = "no-store"
        now = time.time()
        records = store.get_all()
        live = build_live(
            records,
            now,
            settings.stale_after_seconds,
            assets_dir=settings.assets_dir,
        )
        return {
            "generated_unix": int(now),
            "sources": live.get("sources"),
            "errors": live.get("errors"),
        }

    @app.get("/api/assets/{name}")
    def api_asset(name: str) -> FileResponse:
        if name not in ASSET_FILES:
            raise HTTPException(status_code=404, detail="Asset nicht gefunden")
        path = settings.assets_dir / name
        if not path.is_file():
            raise HTTPException(status_code=404, detail="Asset nicht vorhanden")
        return FileResponse(
            path,
            media_type=ASSET_FILES[name],
            headers={"Cache-Control": "public, max-age=3600"},
        )

    dist = settings.frontend_dist
    assets_dir = dist / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="frontend-assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa_fallback(full_path: str):
        if full_path.startswith("api/") or full_path.startswith("api") and full_path == "api":
            return JSONResponse(status_code=404, content={"detail": "Not Found"})
        if full_path in {"health"}:
            return JSONResponse(status_code=404, content={"detail": "Not Found"})
        if full_path:
            candidate = (dist / full_path).resolve()
            try:
                candidate.relative_to(dist.resolve())
            except ValueError:
                candidate = None
            if candidate is not None and candidate.is_file():
                return FileResponse(candidate)
        index = dist / "index.html"
        if index.is_file():
            return FileResponse(index)
        return JSONResponse(
            status_code=200,
            content={
                "name": "Stromnetz Live",
                "version": VERSION,
                "message": "Frontend ist noch nicht gebaut. Siehe README (npm ci && npm run build).",
                "api": ["/api/live", "/api/freq", "/health"],
            },
        )

    return app


app = create_app()
