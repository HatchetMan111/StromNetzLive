#!/usr/bin/env python3
"""Erzeugt die statischen Karten- und Anlagen-Assets für Stromnetz Live.

Quellen (alle offen, mit Attribution):
- Verwaltungsgrenzen: geoBoundaries / BKG (dl-de/by-2-0)
- Konventionelle Kraftwerke: Open Power System Data (CC BY 4.0)
- Wind-, Solar-, Speicher- und Wasserkraftanlagen: Wikidata (CC0)

Aufruf:
    python3 tools/build_assets.py --out app/backend/assets
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

USER_AGENT = "StromnetzLiveAssetBuilder/1.0 (+https://github.com/HatchetMan111/StromNetzLive)"

GEB_META_URL = "https://www.geoboundaries.org/api/current/gbOpen/DEU/ADM1/"
OPSD_CONV_URL = (
    "https://data.open-power-system-data.org/conventional_power_plants/latest/"
    "conventional_power_plants_DE.csv"
)
WIKIDATA_SPARQL = "https://query.wikidata.org/sparql"

WIKIDATA_CLASSES: dict[str, str] = {
    "Q159719": "power_station",
    "Q194356": "wind_onshore",
    "Q1357601": "wind_offshore",
    "Q1003207": "solar",
    "Q810924": "batterie",
    "Q339353": "pumpspeicher",
    "Q15911738": "wasser",
}

OPSD_TYPES: dict[str, str] = {
    "Lignite": "braunkohle",
    "Hard coal": "steinkohle",
    "Natural gas": "gas",
    "Oil": "oel",
    "Biomass and biogas": "biomasse",
    "Hydro": "wasser",
    "Waste": "muell",
    "Nuclear": "atom",
    "Other fuels": "sonstige",
    "Other fossil fuels": "sonstige",
    "Mixed fossil fuels": "sonstige",
}

# Grobe Zuordnung der Bundesländer zu den vier deutschen Übertragungsnetzbetreibern.
# Grenzregionen können auf mehrere Regelzonen verteilt sein; die Tabelle ist daher
# eine Orientierung und keine netztechnische Zuordnung.
STATE_TO_TSO: dict[str, str] = {
    "Schleswig-Holstein": "TenneT",
    "Hamburg": "50Hertz / TenneT",
    "Bremen": "TenneT",
    "Niedersachsen": "TenneT",
    "Mecklenburg-Vorpommern": "50Hertz",
    "Brandenburg": "50Hertz",
    "Berlin": "50Hertz",
    "Sachsen-Anhalt": "50Hertz",
    "Sachsen": "50Hertz",
    "Thüringen": "50Hertz",
    "Bayern": "TenneT",
    "Hessen": "TenneT / Amprion",
    "Nordrhein-Westfalen": "Amprion",
    "Rheinland-Pfalz": "Amprion",
    "Saarland": "Amprion",
    "Baden-Württemberg": "TransnetBW / Amprion",
}

TYPE_LAYER = {
    "wind_onshore": "wind",
    "wind_offshore": "wind",
    "solar": "solar",
    "pumpspeicher": "storage",
    "batterie": "storage",
}


def plant_layer(type_key: str) -> str:
    return TYPE_LAYER.get(type_key, "conventional")


def fetch_bytes(url: str, timeout: int = 60) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def fetch_json(url: str, timeout: int = 60) -> Any:
    return json.loads(fetch_bytes(url, timeout).decode("utf-8"))


# ── Karte ────────────────────────────────────────────────────────────────────
def _perpendicular_distance(point: list[float], start: list[float], end: list[float]) -> float:
    if start == end:
        return math.hypot(point[0] - start[0], point[1] - start[1])
    x0, y0 = point
    x1, y1 = start
    x2, y2 = end
    dx, dy = x2 - x1, y2 - y1
    t = ((x0 - x1) * dx + (y0 - y1) * dy) / (dx * dx + dy * dy)
    t = max(0.0, min(1.0, t))
    proj_x, proj_y = x1 + t * dx, y1 + t * dy
    return math.hypot(x0 - proj_x, y0 - proj_y)


def simplify_ring(ring: list[list[float]], tolerance: float) -> list[list[float]]:
    """Douglas-Peucker für einen geschlossenen Ring (lon, lat)."""
    if len(ring) <= 4:
        return ring
    points = ring[:-1] if ring[0] == ring[-1] else list(ring)

    def simplify(pts: list[list[float]]) -> list[list[float]]:
        if len(pts) <= 2:
            return pts
        start, end = pts[0], pts[-1]
        max_dist = -1.0
        index = 0
        for i in range(1, len(pts) - 1):
            dist = _perpendicular_distance(pts[i], start, end)
            if dist > max_dist:
                max_dist = dist
                index = i
        if max_dist > tolerance:
            left = simplify(pts[: index + 1])
            right = simplify(pts[index:])
            return left[:-1] + right
        return [start, end]

    # Ring in zwei Hälften teilen, damit Anfang != Ende die Vereinfachung nicht blockiert.
    mid = len(points) // 2
    first = simplify(points[: mid + 1])
    second = simplify(points[mid:] + [points[0]])
    result = first[:-1] + second
    if result and result[0] != result[-1]:
        result.append(result[0])
    return [[round(p[0], 4), round(p[1], 4)] for p in result]


def simplify_geometry(geometry: dict[str, Any], tolerance: float) -> dict[str, Any]:
    kind = geometry.get("type")
    coords = geometry.get("coordinates") or []

    def ring(r: list[list[float]]) -> list[list[float]]:
        out = simplify_ring(r, tolerance)
        return out if len(out) >= 4 else []

    def polygon(poly: list[list[list[float]]]) -> list[list[list[float]]]:
        simplified = []
        for r in poly:
            s = ring(r)
            if s:
                simplified.append(s)
        return simplified

    if kind == "Polygon":
        new_coords = polygon(coords)
        if not new_coords:
            new_coords = []
        return {"type": "Polygon", "coordinates": new_coords}
    if kind == "MultiPolygon":
        new_polys = [p for p in (polygon(poly) for poly in coords) if p]
        return {"type": "MultiPolygon", "coordinates": new_polys}
    return geometry


def _all_coords(geometry: dict[str, Any]) -> list[tuple[float, float]]:
    coords: list[tuple[float, float]] = []
    kind = geometry.get("type")
    if kind == "Polygon":
        for ring in geometry.get("coordinates") or []:
            coords.extend((p[0], p[1]) for p in ring)
    elif kind == "MultiPolygon":
        for poly in geometry.get("coordinates") or []:
            for ring in poly:
                coords.extend((p[0], p[1]) for p in ring)
    return coords


def _biggest_ring(geometry: dict[str, Any]) -> list[list[float]]:
    rings: list[list[list[float]]] = []
    if geometry.get("type") == "Polygon":
        rings = list(geometry.get("coordinates") or [])
    elif geometry.get("type") == "MultiPolygon":
        for poly in geometry.get("coordinates") or []:
            rings.extend(poly or [])
    return max(rings, key=len) if rings else []


def build_map(out_dir: Path, tolerance: float) -> dict[str, Any]:
    meta = fetch_json(GEB_META_URL)
    url = meta.get("simplifiedGeometryGeoJSON") or meta.get("gjDownloadURL")
    if not url:
        raise RuntimeError("geoBoundaries: keine Download-URL")
    raw = fetch_json(url)
    features: list[dict[str, Any]] = []
    centroids: list[dict[str, Any]] = []
    for feature in raw.get("features") or []:
        props = feature.get("properties") or {}
        geometry = feature.get("geometry") or {}
        simplified = simplify_geometry(geometry, tolerance)
        coords = _all_coords(simplified)
        if not coords:
            continue
        name = props.get("shapeName") or "Unbekannt"
        iso = props.get("shapeISO") or ""
        code = iso.replace("DE-", "").strip()
        features.append(
            {
                "type": "Feature",
                "properties": {"name": name, "code": code},
                "geometry": simplified,
            }
        )
        ring = _biggest_ring(geometry)
        if ring:
            # Flächenschwerpunkt des größten Rings (einfache Polygonformel)
            area = 0.0
            cx = cy = 0.0
            for i in range(len(ring) - 1):
                x0, y0 = ring[i]
                x1, y1 = ring[i + 1]
                cross = x0 * y1 - x1 * y0
                area += cross
                cx += (x0 + x1) * cross
                cy += (y0 + y1) * cross
            if abs(area) > 1e-9:
                cx /= 3 * area
                cy /= 3 * area
            else:
                cx = sum(p[0] for p in ring) / len(ring)
                cy = sum(p[1] for p in ring) / len(ring)
            centroids.append(
                {"code": code, "name": name, "lat": round(cy, 4), "lon": round(cx, 4)}
            )
    collection = {"type": "FeatureCollection", "features": features}
    (out_dir / "de_map.json").write_text(
        json.dumps(collection, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
    )
    (out_dir / "state_centroids.json").write_text(
        json.dumps({"attribution": "geoBoundaries / BKG (dl-de/by-2-0)", "states": centroids},
                   ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    return {
        "source": "geoBoundaries DEU ADM1 simplified (BKG, dl-de/by-2-0)",
        "states": len(features),
        "bytes": (out_dir / "de_map.json").stat().st_size,
    }


# ── Anlagen ──────────────────────────────────────────────────────────────────
def _parse_float(value: Any) -> float | None:
    if value is None:
        return None
    text = str(value).replace(",", ".").strip().split()[0] if str(value).strip() else ""
    try:
        number = float(text)
    except ValueError:
        return None
    if math.isnan(number) or math.isinf(number):
        return None
    return number


def _clean_name(value: str | None) -> str:
    return " ".join((value or "").split())[:120]


def load_opsd_plants(seen: set[tuple[int, int]]) -> list[dict[str, Any]]:
    text = fetch_bytes(OPSD_CONV_URL).decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    plants: list[dict[str, Any]] = []
    for row in reader:
        cap = _parse_float(row.get("capacity_net_bnetza")) or _parse_float(row.get("capacity_gross_uba"))
        if cap is None or cap < 10.0:
            continue
        lat = _parse_float(row.get("lat"))
        lon = _parse_float(row.get("lon"))
        if lat is None or lon is None:
            continue
        if not (47.0 <= lat <= 56.0 and 5.0 <= lon <= 16.0):
            continue  # OPSD enthält auch einige Anlagen außerhalb Deutschlands (AT/CH)
        status = (row.get("status") or "").strip().lower()
        if status in {"shutdown", "decommissioned"}:
            continue
        source = (row.get("energy_source") or "").strip()
        if source == "Nuclear":
            continue  # Kernkraftwerke in Deutschland sind seit 2023 stillgelegt
        tech = (row.get("technology") or "").strip().lower()
        type_key = OPSD_TYPES.get(source, "sonstige")
        if type_key == "wasser" and "pumped" in tech:
            type_key = "pumpspeicher"
        key = (round(lat, 2), round(lon, 2))
        seen.add((round(lat, 2), round(lon, 2)))
        name = _clean_name(row.get("name_bnetza") or row.get("name_uba") or "Kraftwerk")
        block = _clean_name(row.get("block_bnetza"))
        if block and block.lower() != name.lower():
            name = f"{name} – {block}"
        state = _clean_name(row.get("state"))
        plants.append(
            {
                "id": f"opsd-{row.get('id') or len(plants)}",
                "name": name,
                "type": type_key,
                "layer": plant_layer(type_key),
                "capacity_mw": round(cap, 1),
                "lat": round(lat, 5),
                "lon": round(lon, 5),
                "state": state,
                "city": _clean_name(row.get("city")),
                "plz": _clean_name(row.get("postcode")),
                "operator": _clean_name(row.get("company")),
                "tso": STATE_TO_TSO.get(state, ""),
                "source": "OPSD conventional_power_plants_DE (CC BY 4.0)",
            }
        )
    return plants


def _wikidata_query(class_id: str) -> list[dict[str, Any]]:
    query = f"""
    SELECT ?item ?itemLabel ?coord ?mw WHERE {{
      ?item wdt:P31 wd:{class_id} ; wdt:P17 wd:Q183 ; wdt:P625 ?coord .
      OPTIONAL {{ ?item wdt:P2109 ?mw . }}
      SERVICE wikibase:label {{ bd:serviceParam wikibase:language "de,en". }}
    }} LIMIT 1500
    """
    url = WIKIDATA_SPARQL + "?" + urllib.parse.urlencode({"format": "json", "query": query})
    payload = fetch_json(url, timeout=45)
    return payload.get("results", {}).get("bindings", [])


def _parse_point(wkt: str) -> tuple[float, float] | None:
    # Point(lon lat)
    if not wkt or "Point(" not in wkt:
        return None
    inner = wkt[wkt.find("Point(") + 6 : wkt.find(")")]
    parts = inner.replace(",", " ").split()
    if len(parts) < 2:
        return None
    try:
        lon, lat = float(parts[0]), float(parts[1])
    except ValueError:
        return None
    if not (5.0 <= lon <= 16.0 and 47.0 <= lat <= 56.0):
        return None
    return lat, lon


def load_wikidata_plants(seen: set[tuple[int, int]]) -> tuple[list[dict[str, Any]], list[str]]:
    plants: list[dict[str, Any]] = []
    errors: list[str] = []
    for qid, type_key in WIKIDATA_CLASSES.items():
        try:
            rows = _wikidata_query(qid)
        except Exception as exc:
            errors.append(f"{qid} ({type_key}): {exc}")
            continue
        for row in rows:
            coord = row.get("coord", {}).get("value", "")
            parsed = _parse_point(coord)
            if not parsed:
                continue
            lat, lon = parsed
            key = (round(lat, 2), round(lon, 2))
            if key in seen:
                continue
            seen.add(key)
            raw_mw = row.get("mw", {}).get("value")
            capacity = _parse_float(raw_mw)
            # Plausibilitätsfilter: manche Wikidata-Einträge sind in kW hinterlegt
            if capacity is not None and capacity <= 0:
                capacity = None
            if capacity is not None and type_key == "solar" and capacity > 1000:
                capacity = capacity / 1000.0
            if capacity is not None and type_key in {"wasser", "power_station"} and capacity > 100:
                capacity = capacity / 1000.0
            if type_key == "power_station":
                type_key_effective = "sonstige"
            else:
                type_key_effective = type_key
            if capacity is not None and capacity < 10:
                continue
            if capacity is not None and capacity > 20000:
                capacity = None
            name = _clean_name(row.get("itemLabel", {}).get("value")) or "Anlage"
            item_url = row.get("item", {}).get("value", "")
            item_id = item_url.rsplit("/", 1)[-1] if item_url else f"wd-{len(plants)}"
            plants.append(
                {
                    "id": f"wd-{item_id}",
                    "name": name,
                    "type": type_key_effective,
                    "layer": plant_layer(type_key_effective),
                    "capacity_mw": round(capacity, 1) if capacity is not None else None,
                    "lat": round(lat, 5),
                    "lon": round(lon, 5),
                    "state": "",
                    "city": "",
                    "plz": "",
                    "operator": "",
                    "tso": "",
                    "source": "Wikidata (CC0)",
                }
            )
    return plants, errors


def build_plants(out_dir: Path) -> dict[str, Any]:
    seen: set[tuple[int, int]] = set()
    plants = load_opsd_plants(seen)
    wiki_plants, errors = load_wikidata_plants(seen)
    plants.extend(wiki_plants)
    # Sortierung: große Anlagen zuerst, Anlagen ohne Leistung danach
    plants.sort(key=lambda p: (-(p.get("capacity_mw") or 0.0), p["name"]))
    payload = {
        "meta": {
            "generated_unix": int(time.time()),
            "count": len(plants),
            "sources": [
                "Open Power System Data conventional_power_plants_DE (CC BY 4.0)",
                "Wikidata (CC0)",
            ],
            "note": "Auswahl bekannter Anlagen; keine vollständige Anlagenliste. OPSD-Konventionelle Daten Stand 2020, Wikidata-Auszug. Leistung teils ohne Angabe (capacity_mw = null).",
            "errors": errors,
        },
        "plants": plants,
    }
    (out_dir / "plants.json").write_text(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
    )
    return {
        "plants": len(plants),
        "with_capacity": sum(1 for p in plants if p.get("capacity_mw")),
        "by_type": {t: sum(1 for p in plants if p["type"] == t) for t in sorted({p["type"] for p in plants})},
        "errors": errors,
        "bytes": (out_dir / "plants.json").stat().st_size,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="app/backend/assets")
    parser.add_argument("--tolerance", type=float, default=0.012)
    parser.add_argument("--skip-map", action="store_true")
    parser.add_argument("--skip-plants", action="store_true")
    args = parser.parse_args()
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    if not args.skip_map:
        print("Karte:", json.dumps(build_map(out_dir, args.tolerance), ensure_ascii=False))
    if not args.skip_plants:
        print("Anlagen:", json.dumps(build_plants(out_dir), ensure_ascii=False))


if __name__ == "__main__":
    main()
