from __future__ import annotations

import time
from pathlib import Path

from fastapi.testclient import TestClient

from stromnetz_live.config import Settings
from stromnetz_live.main import create_app


def _settings(tmp_path: Path) -> Settings:
    return Settings(
        data_dir=tmp_path,
        db_path=tmp_path / "state.db",
        frontend_dist=tmp_path / "dist",
        assets_dir=Path(__file__).resolve().parent.parent / "assets",
        scheduler_enabled=False,
    )


def _seed(app, payloads, now=None):
    now = now or time.time()
    store = app.state.store
    store.init_schema()
    for source, payload in payloads.items():
        if source == "freq" and payload.get("latest"):
            delta = now - float(payload["latest"]["ts"])
            payload = {
                **payload,
                "points": [{**p, "ts": p["ts"] + delta} for p in payload["points"]],
                "latest": {**payload["latest"], "ts": payload["latest"]["ts"] + delta},
            }
        store.save_success(source, payload, now)
    return now


def test_health_live_and_headers(tmp_path, payloads):
    app = create_app(_settings(tmp_path))
    _seed(app, payloads)
    with TestClient(app) as client:
        health = client.get("/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"
        assert health.json()["sources"]["total"] == 8
        assert health.headers["x-content-type-options"] == "nosniff"
        assert "tile.openstreetmap.org" in health.headers["content-security-policy"]

        live_resp = client.get("/api/live")
        assert live_resp.status_code == 200
        assert live_resp.headers["cache-control"] == "no-store"
        assert live_resp.headers["content-security-policy"].startswith("default-src 'self'")
        data = live_resp.json()
        assert data["ready"] is True
        assert data["power"]["load_gw"] > 0
        assert data["price"]["current_eur_mwh"] is not None
        assert data["flows"]["neighbors"]
        assert data["freq"]["hz"] > 0
        assert data["dwd"]["alerts"]
        assert data["weather"]["stations"]
        assert data["storage_soc"]["current_mode"] in {"bereit", "pumpen", "turbinen"}
        assert data["grid_stress"]["score_pct"] >= 0
        assert data["battery_overview"]["total_germany"]["capacity_gwh"] == 33.7
        assert data["storage_stats"]["bundeslaender"]
        assert data["price"]["hourly_48h"]
        assert "power" in data["sources"]

        freq_resp = client.get("/api/freq")
        assert freq_resp.status_code == 200
        freq = freq_resp.json()
        assert freq["freq"]["hz"] > 0
        assert freq["freq"]["history"]

        sources_resp = client.get("/api/sources")
        assert sources_resp.status_code == 200
        assert sources_resp.json()["sources"]["power"]["ok"] is True


def test_api_stale_and_missing_data(tmp_path):
    app = create_app(_settings(tmp_path))
    app.state.store.init_schema()
    with TestClient(app) as client:
        live = client.get("/api/live").json()
        assert live["ready"] is False
        assert live["power"] is None
        assert live["stale"] is True
        assert live["errors"]["power"]

        freq = client.get("/api/freq").json()
        assert freq["ok"] is False
        assert freq["freq"] is None

        health = client.get("/health").json()
        assert health["status"] == "ok"
        assert health["sources"]["pending"] == 8


def test_api_freq_stale(tmp_path, raw_freq):
    app = create_app(_settings(tmp_path))
    app.state.store.init_schema()
    old = time.time() - 3600
    app.state.store.save_success("freq", raw_freq, old)
    with TestClient(app) as client:
        freq = client.get("/api/freq").json()
        assert freq["stale"] is True
        assert freq["ok"] is False
        assert freq["freq"]["stale"] is True


def test_api_assets_and_spa_fallback(tmp_path):
    app = create_app(_settings(tmp_path))
    with TestClient(app) as client:
        assert client.get("/api/assets/unbekannt.json").status_code == 404
        assert client.get("/api/unknown").status_code == 404
        root = client.get("/")
        assert root.status_code == 200
        assert "Stromnetz Live" in root.json()["name"] or "<!doctype html>" in root.text.lower()

        dist = tmp_path / "dist"
        dist.mkdir()
        (dist / "index.html").write_text("<!doctype html><title>Test</title>")
        app2 = create_app(_settings(tmp_path))
        with TestClient(app2) as client2:
            page = client2.get("/dashboard?theme=hz")
            assert page.status_code == 200
            assert "Test" in page.text
