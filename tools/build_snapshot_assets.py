#!/usr/bin/env python3
"""Erzeugt die Snapshot-Assets für Speicherstatistik und installierte Leistung.

Quellen:
- Speicherbestand/Zubau/Bedarf/Marktwirkung: Fraunhofer ISE / Energy-Charts,
  Vortrag „Wie viel Speicher haben wir schon im Netz…“, Solar Cluster BW,
  20.10.2026 (Daten: BNetzA MaStR-Gesamtdatenexport 13.10.2026, REMod 2024).
  https://energy-charts.info/presentations/2026-10-20_Speicher_Bestand_Bedarf_SolarClusterBW.pdf
- Bundesland-Aufteilung: BNetzA MaStR, Auswertung Fraunhofer ISE (Stand 13.10.2026).
- Installierte Leistung: Fraunhofer ISE Energy-Charts /v2/installed_power
  (CC BY 4.0), Jahresstand 2026.

Aufruf:
    python3 tools/build_snapshot_assets.py --out app/backend/assets
"""

from __future__ import annotations

import argparse
import json
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

USER_AGENT = "StromnetzLiveAssetBuilder/1.0 (+https://github.com/HatchetMan111/StromNetzLive)"

STORAGE_STATS: dict[str, Any] = {
    "meta": {
        "stand_mastr": "2026-10-13",
        "vortrag_datum": "2026-10-20",
        "autor": "Leonhard Gandhi (Fraunhofer ISE / Energy-Charts)",
        "quelle": (
            "Fraunhofer ISE / Energy-Charts (Solar Cluster BW, 20.10.2026); "
            "BNetzA MaStR-Gesamtdatenexport (13.10.2026); REMod-Studie (2024); "
            "EPEX-Strompreissimulator (2025)"
        ),
        "url": "https://energy-charts.info/presentations/2026-10-20_Speicher_Bestand_Bedarf_SolarClusterBW.pdf",
        "lizenz": "Studien-/Registerdaten mit Quellenangabe; MaStR dl-de/by-2-0",
    },
    "bestand": {
        "gesamt_gwh": 33.7,
        "gesamt_gw": 21.5,
        "speicherdauer_h": 1.6,
        "einheiten_mio": 2.8,
        "heimspeicher_stueck_pct": 99,
        "heimspeicher_kap_pct": 72,
        "heimspeicher_gwh": 24.13,
        "gewerbespeicher_kap_pct": 5,
        "gewerbespeicher_gwh": 1.69,
        "grossspeicher_gwh": 7.9,
        "grossspeicher_gw": 4.5,
        "grossspeicher_kap_pct": 23,
        "grossspeicher_anzahl": 654,
        "pumpspeicher_gwh": 37.0,
        "bund_kwh_je_kw_pv": 0.26,
    },
    "zubau": {
        "jahr_2025_gwh": 6.8,
        "jahr_2025_gw": 4.2,
        "jahr_2026_bis_09_gwh": 8.2,
        "jahr_2026_hochgerechnet_gwh": 11.0,
        "gross_2026_bis_09_gwh": 3.8,
        "gross_2026_bis_09_gw": 1.8,
        "heim_2026_bis_09_gwh": 4.0,
        "noetig_bis_2030_gwh_jahr": 17.0,
        "historie": [
            {"jahr": "2016", "gw": 0.3, "gwh": 0.3},
            {"jahr": "2017", "gw": 0.4, "gwh": 0.6},
            {"jahr": "2018", "gw": 0.7, "gwh": 1.0},
            {"jahr": "2019", "gw": 1.0, "gwh": 1.4},
            {"jahr": "2020", "gw": 1.6, "gwh": 2.3},
            {"jahr": "2021", "gw": 2.4, "gwh": 3.7},
            {"jahr": "2022", "gw": 4.2, "gwh": 6.3},
            {"jahr": "2023", "gw": 8.4, "gwh": 12.5},
            {"jahr": "2024", "gw": 12.7, "gwh": 18.7},
            {"jahr": "2025", "gw": 16.9, "gwh": 25.5},
            {"jahr": "2026*", "gw": 21.5, "gwh": 33.7},
        ],
    },
    "pipeline_2030": {
        "gross_geplant_gw": 12.0,
        "gross_geplant_gwh": 37.0,
        "bestand_plus_pipeline_2030_gwh": 71.0,
        "nach_jahr_gwh": [
            {"jahr": "2026", "gwh": 6.0},
            {"jahr": "2027", "gwh": 13.8},
            {"jahr": "2028", "gwh": 15.6},
            {"jahr": "2029", "gwh": 1.2},
            {"jahr": "2030", "gwh": 0.0},
        ],
        "anschlussbegehren_gw": 400,
        "anschluss_zugesagt_gw": 25,
    },
    "remod_bedarf": {
        "ziele": [
            {"jahr": 2030, "min_gwh": 66, "tech_gwh": 104, "max_gwh": 169},
            {"jahr": 2035, "min_gwh": 160, "tech_gwh": 269, "max_gwh": 450},
            {"jahr": 2045, "min_gwh": 315, "tech_gwh": 397, "max_gwh": 602},
        ],
        "pumpspeicher_2045_gwh": 44,
        "h2_kraftwerke_2045_gw": 96,
        "h2_speicher_2045_twh": 130,
    },
    "marktwirkung_2025": {
        "flotte_gw": 20,
        "speicherdauer_h": 2,
        "mittag_vorher_eur": 48,
        "mittag_nachher_eur": 70,
        "abend_vorher_eur": 130,
        "abend_nachher_eur": 108,
        "spread_vorher_eur": 130,
        "spread_nachher_eur": 53,
        "spread_senkung_pct": 60,
        "spread_5gw_eur": 78,
        "neg_stunden_vorher": 575,
        "neg_stunden_nachher": 271,
        "gt200_stunden_vorher": 169,
        "gt200_stunden_nachher": 20,
        "marktwert_solar_vorher_eur": 45.08,
        "marktwert_solar_nachher_eur": 61.02,
        "marktwert_solar_plus_pct": 35,
        "erloes_2gw_eur_kw": 35,
        "erloes_20gw_eur_kw": 11,
    },
    "bundeslaender": [
        {"iso": "BY", "land_id": "09", "name": "Bayern", "total_gwh": 7.24, "heim_gwh": 5.02, "gewerbe_gwh": 0.47, "gross_gwh": 1.75, "kwh_je_kw_pv": 0.21},
        {"iso": "NW", "land_id": "05", "name": "Nordrhein-Westfalen", "total_gwh": 5.99, "heim_gwh": 4.75, "gewerbe_gwh": 0.33, "gross_gwh": 0.92, "kwh_je_kw_pv": 0.38},
        {"iso": "BW", "land_id": "08", "name": "Baden-Württemberg", "total_gwh": 4.52, "heim_gwh": 3.91, "gewerbe_gwh": 0.27, "gross_gwh": 0.34, "kwh_je_kw_pv": 0.28},
        {"iso": "NI", "land_id": "03", "name": "Niedersachsen", "total_gwh": 3.98, "heim_gwh": 2.87, "gewerbe_gwh": 0.19, "gross_gwh": 0.92, "kwh_je_kw_pv": 0.35},
        {"iso": "HE", "land_id": "06", "name": "Hessen", "total_gwh": 1.91, "heim_gwh": 1.61, "gewerbe_gwh": 0.09, "gross_gwh": 0.21, "kwh_je_kw_pv": 0.32},
        {"iso": "RP", "land_id": "07", "name": "Rheinland-Pfalz", "total_gwh": 1.75, "heim_gwh": 1.44, "gewerbe_gwh": 0.07, "gross_gwh": 0.25, "kwh_je_kw_pv": 0.27},
        {"iso": "ST", "land_id": "15", "name": "Sachsen-Anhalt", "total_gwh": 1.66, "heim_gwh": 0.53, "gewerbe_gwh": 0.03, "gross_gwh": 1.09, "kwh_je_kw_pv": 0.27},
        {"iso": "SN", "land_id": "14", "name": "Sachsen", "total_gwh": 1.6, "heim_gwh": 0.83, "gewerbe_gwh": 0.07, "gross_gwh": 0.71, "kwh_je_kw_pv": 0.27},
        {"iso": "BB", "land_id": "12", "name": "Brandenburg", "total_gwh": 1.43, "heim_gwh": 0.77, "gewerbe_gwh": 0.04, "gross_gwh": 0.62, "kwh_je_kw_pv": 0.14},
        {"iso": "SH", "land_id": "01", "name": "Schleswig-Holstein", "total_gwh": 1.42, "heim_gwh": 0.8, "gewerbe_gwh": 0.04, "gross_gwh": 0.58, "kwh_je_kw_pv": 0.27},
        {"iso": "TH", "land_id": "16", "name": "Thüringen", "total_gwh": 0.78, "heim_gwh": 0.53, "gewerbe_gwh": 0.04, "gross_gwh": 0.21, "kwh_je_kw_pv": 0.22},
        {"iso": "MV", "land_id": "13", "name": "Mecklenburg-Vorpommern", "total_gwh": 0.56, "heim_gwh": 0.34, "gewerbe_gwh": 0.03, "gross_gwh": 0.2, "kwh_je_kw_pv": 0.1},
        {"iso": "SL", "land_id": "10", "name": "Saarland", "total_gwh": 0.36, "heim_gwh": 0.28, "gewerbe_gwh": 0.01, "gross_gwh": 0.08, "kwh_je_kw_pv": 0.28},
        {"iso": "BE", "land_id": "11", "name": "Berlin", "total_gwh": 0.27, "heim_gwh": 0.25, "gewerbe_gwh": 0.02, "gross_gwh": 0.0, "kwh_je_kw_pv": 0.48},
        {"iso": "HH", "land_id": "02", "name": "Hamburg", "total_gwh": 0.16, "heim_gwh": 0.14, "gewerbe_gwh": 0.01, "gross_gwh": 0.01, "kwh_je_kw_pv": 0.54},
        {"iso": "HB", "land_id": "04", "name": "Bremen", "total_gwh": 0.09, "heim_gwh": 0.07, "gewerbe_gwh": 0.0, "gross_gwh": 0.02, "kwh_je_kw_pv": 0.41},
    ],
}


def fetch_installed_power() -> dict[str, Any]:
    url = "https://api.energy-charts.info/v2/installed_power?" + urllib.parse.urlencode(
        {"country": "de", "time_step": "yearly"}
    )
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=40) as response:
        payload = json.loads(response.read().decode("utf-8"))
    rows = [row for row in payload.get("data") or [] if row.get("values")]
    latest = None
    for row in rows:
        values = row.get("values") or {}
        # Installierte Leistung (nicht nur Planungsziele) bevorzugen.
        if values.get("wind_onshore") is not None or values.get("solar_ac") is not None:
            latest = row
    if latest is None:
        raise RuntimeError("Energy-Charts installed_power: keine aktuellen Werte")
    v = latest["values"]
    installed = {
        "wind_onshore": v.get("wind_onshore"),
        "wind_offshore": v.get("wind_offshore"),
        "solar": v.get("solar_ac") or v.get("solar_dc"),
        "gas": v.get("fossil_gas"),
        "steinkohle": v.get("fossil_hard_coal"),
        "braunkohle": v.get("fossil_brown_coal_lignite"),
        "wasser": v.get("hydro"),
        "pumpspeicher": v.get("hydro_pumped_storage"),
        "biomasse": v.get("biomass"),
        "muell": v.get("other_non_renewable"),
        "oel": v.get("fossil_oil"),
        "sonstige": v.get("other_non_renewable"),
        "batterie": v.get("battery_storage_power"),
    }
    return {
        "meta": {
            "stand": latest.get("timestamp", "")[:10],
            "source": "Fraunhofer ISE Energy-Charts /v2/installed_power (CC BY 4.0)",
            "note": "Installierte Leistung in GW; Solar als Solar-AC, Müll/Sonstige als sonstige nicht-erneuerbare Leistung.",
        },
        "installed_gw": {k: round(float(val), 3) for k, val in installed.items() if val is not None},
        "battery_capacity_gwh": round(float(v.get("battery_storage_capacity") or 0), 3) or None,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="app/backend/assets")
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    storage = {**STORAGE_STATS, "generated_unix": int(time.time())}
    (out / "storage_stats.json").write_text(
        json.dumps(storage, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    print(f"storage_stats.json: {len(storage['bundeslaender'])} Bundesländer")

    fleet = fetch_installed_power()
    fleet["generated_unix"] = int(time.time())
    (out / "fleet.json").write_text(json.dumps(fleet, ensure_ascii=False, indent=1), encoding="utf-8")
    print("fleet.json:", fleet["meta"]["stand"], list(fleet["installed_gw"])[:5], "…")


if __name__ == "__main__":
    main()
