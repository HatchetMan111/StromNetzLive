# Stromnetz Live – Proxmox-LXC

Repo: <https://github.com/HatchetMan111/StromNetzLive>

> **English:** Self-hosted live dashboard for the German power grid — energy mix, exchange prices with 48-hour planner, grid frequency, cross-border flows and an animated Germany map. One command installs it as a Debian 13 LXC on Proxmox VE.

<p align="center">
  <img src="docs/media/preview.png" alt="StromNetzLive preview: live German power grid dashboard" width="860">
</p>

Selbst gehostetes Live-Dashboard für das deutsche Stromnetz: Strommix, Börsenpreis mit 48-Stunden-Planer, Netzfrequenz, Nachbarländer-Flüsse, DWD-Warnungen sowie eine animierte Deutschlandkarte mit Stromfluss- und Windfeld-Animation, Großanlagen und DWD-Warnungen. Dazu kommen Speicher-/Batterie-Panels, ein transparenter Netzbelastungsindex, ein Ausbau-Tachometer und die Batteriespeicher-Verteilung je Bundesland. Ein One-Liner erstellt einen schlanken Debian-13-LXC und startet die App als systemd-Service.

Die App ist eine eigenständige Neuimplementierung nach dem Vorbild von `stromnetz-live.de` – ohne Übernahme von Original-Code, CSS oder Datendateien. Alle Daten kommen aus offenen, schlüssellosen Quellen mit Attribution.

## Installation

Auf dem Proxmox-VE-Host als `root`:

```bash
bash -c "$(wget -qLO - https://raw.githubusercontent.com/HatchetMan111/StromNetzLive/main/install/stromnetz-live.sh)"
```

Mit Optionen direkt hinter dem schließenden Anführungszeichen:

```bash
bash -c "$(wget -qLO - https://raw.githubusercontent.com/HatchetMan111/StromNetzLive/main/install/stromnetz-live.sh)" -- --id 230 --port 8796 --ip 192.168.1.50/24 --gateway 192.168.1.1
```

Der Installer legt einen unprivilegierten Container mit eigenem Hostnamen `stromnetz-live` an, wählt automatisch ein passendes Storage und ein Debian-13/12-Template für die Host-Architektur, installiert die App in eine Python-venv, aktiviert den systemd-Service und prüft die Web-UI vom Host aus.

### Optionen

| Option | Bedeutung | Default |
|---|---|---|
| `--id ID` | Container-ID | nächste freie ID ab 200 |
| `--hostname NAME` | CT-Hostname | `stromnetz-live` |
| `--port PORT` | Web-UI/API-Port | `8796` |
| `--storage NAME` | Storage für das rootfs | automatisch (Thin-Pool bevorzugt) |
| `--rootfs GB` | Disk-Größe | `8` |
| `--cores N` | vCPUs | `1` |
| `--memory MB` | RAM | `1024` |
| `--swap MB` | Swap | `512` |
| `--bridge BR` | Netzwerk-Bridge | `vmbr0` |
| `--ip CIDR` / `--gateway GW` | statische IP statt DHCP | DHCP |
| `--password PW` | Root-Passwort des CTs | automatisch generiert |
| `--sshkey PFAD\|URL` | SSH-Public-Key für `root` im CT | – |
| `--unprivileged` / `--privileged` | Container-Modus | unprivileged |
| `--tz ZONE` | Zeitzone | `Europe/Berlin` |
| `--force` | vorhandenen CT gleichen Hostnamens neu anlegen | – |
| `--update` | Code aktualisieren, Daten und Konfiguration behalten | – |
| `--status` | Container-, Service- und Web-Status anzeigen | – |
| `--uninstall` | Container stoppen und löschen | – |
| `--yes`, `--non-interactive` | ohne Rückfragen | – |
| `--debug` | `bash -x`-Trace | – |

Nicht-interaktiv per Umgebungsvariablen: `CTID`, `CPU`, `RAM`, `DISK`, `SWAP`, `UNPRIV`, `BRIDGE`, `STATIC_IP`, `GATEWAY`, `STORAGE`, `CT_PASSWORD`, `SSHKEY`, `PORT`, `TZ_NAME`, `SOURCE_TARBALL_URL`.

### Update, Status, Deinstall

```bash
bash -c "$(wget -qLO - https://raw.githubusercontent.com/HatchetMan111/StromNetzLive/main/install/stromnetz-live.sh)" -- --update
bash -c "$(wget -qLO - https://raw.githubusercontent.com/HatchetMan111/StromNetzLive/main/install/stromnetz-live.sh)" -- --status
bash -c "$(wget -qLO - https://raw.githubusercontent.com/HatchetMan111/StromNetzLive/main/install/stromnetz-live.sh)" -- --uninstall
```

Das Update ersetzt Backend, Frontend und Assets, behält aber `/var/lib/stromnetz-live` (SQLite-Letztstand) und eigene Variablen in `/opt/stromnetz-live/.env.runtime`.

## Funktionen

- **KPI-Leiste:** Verbrauch, Erzeugung, Erneuerbaren-Anteil (Erzeugung und Verbrauch), Börsenpreis, Netzfrequenz, Nachbarländer netto, CO₂ g/kWh aus dem Mix.
- **Animierte Deutschlandkarte:** Leaflet mit OpenStreetMap-Kacheln und lokalem Umriss-Fallback; Layer für Wind, Solar, Speicher, Kraftwerke und DWD-Warnungen; Symbolgröße ∝ √Leistung; Tooltips mit Name, Typ, Leistung und Ort.
  - **Stromfluss-Animation:** geschwungene Grenzrouten mit bewegten Leuchtpunkten; Richtung und Geschwindigkeit folgen Vorzeichen und Stärke des Austauschs (grün = Import, rot = Export), inklusive GW-Beschriftung an der Grenze.
  - **Windfeld-Animation:** Windstreifen über Deutschland aus 16 aktuellen Windmesspunkten (Open-Meteo/DWD ICON) sowie rotierende Windrotoren an Windparks, Tempo aus Windgeschwindigkeit und Einspeisefaktor.
  - **Fokus:** Klick auf ein Bundesland oder eine Anlage in den Tabellen fliegt die Karte an und setzt einen pulsierenden Fokusring. Animationen lassen sich per Toolbar ab-/zuschalten und respektieren `prefers-reduced-motion`.
- **Strommix:** gestapelter Balken und Liste aller Erzeugerarten mit GW und Anteil.
- **Netzfrequenz:** aktueller Wert, Abweichung in mHz, Totband-Status, 30-Minuten-Verlauf und optionaler WebAudio-Ton.
- **Stromampel & 48-Stunden-Planer:** Signal der Energy-Charts mit Handlungsempfehlung; günstigste 3 Stunden inkl. Abstand zu jetzt, teuerste Stunde; Stundenbalken mit Signalstreifen (grün/gelb/rot), Tages-Spread, Abend-minus-Mittag, Speicher-Wirtschaftlichkeit (η = 88 %, Puffer, Marge), Heute-seit-Mitternacht-Bilanz, Gerätekostentabelle und Fraunhofer-ISE-Einordnung.
- **Netzbelastung Deutschland:** transparenter Live-Index (0–100 %) aus Last, Windanteil, Frequenzabweichung und Grenzfluss mit Gewichten und Einzelbeiträgen.
- **Pumpspeicher & Batterien:** aktuelle Pump-/Turbinenleistung, 24-h-Energiebilanz und 24-h-Verlauf aus Energy-Charts; Batteriebestand, Großspeicher, Pipeline und Markt-Indikator aus MaStR/ISE-Snapshot.
- **Ausbau-Tachometer:** Bestand 33,7 GWh, Pipeline +37 GWh, Zielkorridor 2030 (66–169 GWh, Technologieoffen 104 GWh), Zubau-Tempo vs. nötige 17 GWh/Jahr, Langfristziele 2035/2045 und H₂-Bedarf.
- **Batteriespeicher je Bundesland:** 16 Bundesländer als gestapelte Balken und Tabelle (Heim, Gewerbe, Groß, kWh/kW PV), klickbar für Kartenfokus.
- **Großanlagen in Deutschland:** durchsuchbare, sortier- und filterbare Tabelle (≥ 100 MW, 10–100 MW, < 10 MW; Typfilter), Flottenschätzung für Auslastung und MW jetzt, Regelzone/Bundesland, „50 weitere/Alle laden“ und Klick für Kartenfokus.
- **Nachbarländer:** Import/Export/Netto und Tabelle aller 11 Nachbarn mit Richtung.
- **DWD-Warnungen:** Filter (Alle / Stufe 2+ / Unwetter), Bundesland-Chips, Liste mit Stufe, Region, Beschreibung und Gültigkeit.
- **Diagramme:** Strommix 24 h, Kohle/Gas/Last 24 h, Börsenpreis 48 h, Wind/Solar-Prognose 48 h (mit Wertetabelle), EE-Anteil am Verbrauch (Ist + Prognose), Nachbarländer-Flüsse und 30-min-Frequenz.
- **Design:** dunkles Theme als Standard, Hell/Dunkel-Umschalter, `?theme=hz` als Dunkel-Alias, responsive ab 320 px.
- **Betrieb:** Poll-Scheduler mit Fehlerisolation, Backoff, Retry-After-Unterstützung, SQLite-Letztstand, Stale-Anzeige statt Datenverlust.

## Datenquellen und Lizenzen

| Bereich | Quelle | Lizenz |
|---|---|---|
| Strommix, Erzeugung, Erneuerbare, Pumpspeicher-Fahrweise | Fraunhofer ISE Energy-Charts (`/public_power`), BNetzA SMARD | CC BY 4.0 |
| Börsenpreis DE-LU | Energy-Charts `/price` (BNetzA SMARD) | CC BY 4.0 |
| Nachbarländer-Flüsse | Energy-Charts `/v2/cbpf` | CC BY 4.0 |
| Prognose (Solar, Wind, EE-Anteil) | Energy-Charts `/v2/public_power_forecast`, `/ren_share_forecast` | CC BY 4.0 |
| Stromampel | Energy-Charts `/v2/signal` | CC BY 4.0 |
| Netzfrequenz | Energy-Charts `/v2/frequency` (1-s-Auflösung) | CC BY 4.0 |
| Installierte Leistung (Flottenschätzung) | Energy-Charts `/v2/installed_power` | CC BY 4.0 |
| Windfeld (Kartenanimation) | Open-Meteo (DWD ICON) | CC BY 4.0 |
| Unwetterwarnungen | DWD WarnWetter `warnings.json` | CC BY 4.0 / GeoNutzV |
| Kartenkacheln | OpenStreetMap | ODbL |
| Verwaltungsgrenzen | geoBoundaries / BKG | dl-de/by-2-0 |
| Anlagenstandorte (Auswahl) | Open Power System Data, Wikidata | CC BY 4.0 / CC0 |
| Speicherbestand, Pipeline, Bedarf, Marktwirkung | Fraunhofer ISE / Energy-Charts, Solar Cluster BW (20.10.2026); REMod (2024) | Quellenangabe |
| Speicher je Bundesland | BNetzA Marktstammdatenregister, Auswertung Fraunhofer ISE (Stand 13.10.2026) | dl-de/by-2-0 |

Hinweise:

- Die Netzfrequenz wird alle 60 Sekunden von Energy-Charts abgerufen; der Wert bleibt eine echte 1-Sekunden-Messung. Die übrigen Energy-Charts-Quellen werden konservativ gepollt (Strommix alle 3 min, Börsenpreis und Nachbarländer alle 5 min, Prognose alle 15 min, Stromampel alle 10 min, Windfeld alle 10 min), weil die Daten ohnehin in 15-Minuten-Auflösung vorliegen. Ein interner Request-Pacer mit 429-Cooldown und Retries verhindert Rate-Limit-Fehler; die UI fragt `/api/live` alle 60 s ab.
- Die Karte zeigt eine **Auswahl** bekannter Anlagen (ca. 1.100 Standorte). Auslastungen je Einzelanlage sind nicht öffentlich; die Tabelle zeigt eine **Flottenschätzung** (aktuelle Erzeugung je Technologie / installierte Leistung) und keine erfundenen Einzelanlagen-Messwerte.
- Speicherbestand, Bundesland-Verteilung, Ausbauziele und Pipeline sind ein **Snapshot** (MaStR/ISE, Stand 13.10.2026). Pumpspeicher-Leistung und 24-h-Energiebilanz sind live; ein öffentlicher Füllstand (SoC) existiert nicht.
- Der Netzbelastungsindex ist ein eigener, transparent berechneter Indikator aus Messwerten – keine amtliche Netzampel der ÜNB.
- Börsenpreise sind Großhandelspreise ohne Steuern, Abgaben, Netzentgelte und Lieferantenmarge.
- Kein Netzbetreiber-Portal; keine Gewähr für Richtigkeit oder Vollständigkeit. Bei Stromausfall hilft der örtliche Netzbetreiber, bei Gefahr der Notruf 112.

## Architektur

```
StromnetzLive-Proxmox/
├── install/stromnetz-live.sh          # Proxmox-One-Liner-Installer
├── deploy/stromnetz-live.service      # gehärtete systemd-Unit
├── app/backend/
│   ├── requirements.txt / requirements-dev.txt / pytest.ini
│   ├── assets/                        # de_map.json, plants.json, state_centroids.json,
│   │                                  # storage_stats.json, fleet.json
│   ├── stromnetz_live/
│   │   ├── main.py                    # FastAPI, /health, /api/live, /api/freq, Assets, SPA
│   │   ├── config.py                  # Settings + Quellen-Takte
│   │   ├── store.py                   # SQLite-Letztstand je Quelle
│   │   ├── scheduler.py               # asynchroner Poll-Scheduler + Backoff
│   │   ├── aggregation.py             # Mix, CO₂, Preisfenster, Speicher, Netzlast, Flüsse
│   │   ├── timeutil.py                # UTC / Europe-Berlin-Helfer
│   │   └── sources/
│   │       ├── energy_charts.py       # Energy-Charts-Adapter + Parser
│   │       ├── dwd.py                 # DWD-WarnWetter-Parser
│   │       └── weather.py             # Open-Meteo-Windfeld
│   └── tests/                         # pytest mit Fixtures
├── app/frontend/                      # React 18 + Vite + Leaflet, eigenes Design
│   └── src/mapAnimation.js            # Canvas-Animation: Flüsse, Windfeld, Rotoren
├── tools/build_assets.py              # erzeugt Karten-/Anlagen-Assets neu
├── tools/build_snapshot_assets.py     # erzeugt Speicher-Snapshot + installierte Leistung
├── harness/run.sh                     # Mock-Proxmox-Harness für den Installer
└── README.md / LICENSE
```

### API-Endpunkte

| Endpunkt | Inhalt |
|---|---|
| `GET /health` | Status, Version, Quellenzähler |
| `GET /api/live` | aggregierter Live-Snapshot (Strommix, Preis inkl. Stunden/Tages-Spread, Flüsse, Prognose, Signal, Frequenz, DWD, Windfeld, Pumpspeicher, Batterie-Übersicht, Ausbau-Snapshot, Netzbelastung, Flottenfaktoren, Quellen-Metadaten) |
| `GET /api/freq` | leichter Frequenz-Endpunkt für schnelles UI-Polling |
| `GET /api/sources` | Quellenstatus und Fehler |
| `GET /api/assets/{name}` | `de_map.json`, `plants.json`, `state_centroids.json`, `storage_stats.json`, `fleet.json` |

Alle Antworten sind JSON und ohne API-Key abrufbar; `/api/live` und `/api/freq` liefern `stale`-Flags und den letzten guten Stand.

## Lokale Entwicklung

```bash
cd app/backend
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
SL_DATA_DIR=/tmp/stromnetz-live-dev SL_PORT=8797 .venv/bin/uvicorn stromnetz_live.main:app --host 127.0.0.1 --port 8797
```

Frontend bauen bzw. entwickeln:

```bash
cd app/frontend
npm ci
npm run build        # erzeugt dist/ für das Backend
# oder: npm run dev  (Vite-Proxy erwartet Backend auf 127.0.0.1:8796)
```

Assets neu erzeugen (lädt geoBoundaries, OPSD und Wikidata; ca. 30–60 s):

```bash
python3 tools/build_assets.py --out app/backend/assets
```

Snapshots neu erzeugen (installierte Leistung von Energy-Charts; Speicher-Snapshot aus den dokumentierten ISE/MaStR-Werten):

```bash
python3 tools/build_snapshot_assets.py --out app/backend/assets
```

## Tests und Verifikation

```bash
# Backend-Tests (33 Tests, ohne Netz)
cd app/backend && PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -m pytest -q

# Installer-Mock-Harness (180 Assertions, braucht keine echte Proxmox-Umgebung)
bash harness/run.sh

# Frontend-Build
cd app/frontend && npm run build
```

Die Tests decken Parser (Energy-Charts, DWD, Open-Meteo), Aggregation (CO₂, Preisfenster, Tages-Spread, Speicher-Wirtschaftlichkeit, Pumpspeicher, Netzlast, Flüsse, Stale-Logik), SQLite-Store, Assets und FastAPI-Endpunkte inklusive Security-Header ab. Die Harness prüft Installation, Update, Status, Deinstall, Fehlerketten und Repo-Dateien gegen eine gemockte Proxmox-Umgebung.

**Real auf Proxmox VE 9.1.1 getestet:** One-Liner-Installation, `--status`, `--update`, Kaltstart und Reboot – Service startet automatisch, alle Quellen liefern frische Daten, SQLite-Letztstand bleibt erhalten. Version 1.1.0 ergänzt Kartenanimation, Planer-Details, Speicher-/Netzlast-/Ausbau-Panels, Bundesland-Speicherstatistik, Großanlagen-Tabelle und erweiterte Diagramme.

## Bewusst nicht enthalten / Grenzen

- Keine vollständige MaStR-Anlagenliste (die Tabelle ist eine Auswahl aus OPSD/Wikidata, ca. 1.100 Anlagen); kein Einzelanlagen-Live-Messwert.
- Keine amtliche Netzampel, kein Redispatch/Regelzonen-Monitoring, keine Ladepreise (Mobilithek), kein Gas-/Wasserstoff-Live-Tracking, keine AT/CH-Ansichten und kein Home-Assistant-PLZ-Endpunkt.
- Speicher-Bestand/Bundesländer/Ausbau sind statische Snapshot-Daten (Stand 13.10.2026) und aktualisieren sich nicht automatisch; Pumpspeicher-Leistung und 24-h-Bilanz sind live, ein SoC-Füllstand ist nicht öffentlich verfügbar.
- Die Anlagen-Auslastung ist eine Technologie-Flottenschätzung, keine Messung je Kraftwerk.

## Attribution

Daten: Fraunhofer ISE Energy-Charts / BNetzA SMARD (CC BY 4.0), DWD WarnWetter (CC BY 4.0 / GeoNutzV), Open-Meteo (CC BY 4.0), OpenStreetMap-Mitwirkende (ODbL), BKG/geoBoundaries (dl-de/by-2-0), Open Power System Data (CC BY 4.0), Wikidata (CC0), BNetzA Marktstammdatenregister (dl-de/by-2-0), Fraunhofer ISE / Solar Cluster BW Speicherstudie (20.10.2026).

---

**Weitere Projekte:** [Self-Hosted on Proxmox – Index](https://github.com/HatchetMan111/selfhosted-on-proxmox)
