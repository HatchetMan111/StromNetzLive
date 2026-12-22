from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from stromnetz_live.config import Settings
from stromnetz_live.main import create_app

ASSETS = Path(__file__).resolve().parent.parent / "assets"


def test_assets_exist_and_are_valid():
    assert (ASSETS / "de_map.json").is_file()
    assert (ASSETS / "plants.json").is_file()
    assert (ASSETS / "state_centroids.json").is_file()
    assert (ASSETS / "storage_stats.json").is_file()
    assert (ASSETS / "fleet.json").is_file()

    geo = json.loads((ASSETS / "de_map.json").read_text(encoding="utf-8"))
    assert geo["type"] == "FeatureCollection"
    assert len(geo["features"]) == 16
    codes = {f["properties"]["code"] for f in geo["features"]}
    assert "BW" in codes and "BY" in codes and "BE" in codes

    plants = json.loads((ASSETS / "plants.json").read_text(encoding="utf-8"))
    assert plants["meta"]["count"] == len(plants["plants"])
    assert len(plants["plants"]) > 500
    for plant in plants["plants"][:100]:
        assert 47.0 <= plant["lat"] <= 56.0
        assert 5.0 <= plant["lon"] <= 16.0
        assert plant["layer"] in {"wind", "solar", "storage", "conventional"}
        assert "city" in plant and "operator" in plant and "tso" in plant
        if plant["capacity_mw"] is not None:
            assert 0 < plant["capacity_mw"] < 20000

    centroids = json.loads((ASSETS / "state_centroids.json").read_text(encoding="utf-8"))
    assert len(centroids["states"]) == 16

    storage = json.loads((ASSETS / "storage_stats.json").read_text(encoding="utf-8"))
    assert storage["bestand"]["gesamt_gwh"] == 33.7
    assert len(storage["bundeslaender"]) == 16
    assert round(sum(row["total_gwh"] for row in storage["bundeslaender"]), 1) == 33.7
    assert storage["remod_bedarf"]["ziele"][0]["tech_gwh"] == 104

    fleet = json.loads((ASSETS / "fleet.json").read_text(encoding="utf-8"))
    assert fleet["installed_gw"]["wind_onshore"] > 50
    assert fleet["installed_gw"]["solar"] > 50
    assert fleet["battery_capacity_gwh"] > 20


def test_asset_endpoint(tmp_path):
    settings = Settings(
        data_dir=tmp_path,
        db_path=tmp_path / "state.db",
        frontend_dist=tmp_path / "dist",
        assets_dir=ASSETS,
        scheduler_enabled=False,
    )
    app = create_app(settings)
    with TestClient(app) as client:
        resp = client.get("/api/assets/de_map.json")
        assert resp.status_code == 200
        assert resp.json()["type"] == "FeatureCollection"
        assert resp.headers["cache-control"] == "public, max-age=3600"
        assert client.get("/api/assets/nope.json").status_code == 404
