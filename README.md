# Stromnetz Live – Proxmox-LXC

Repo: <https://github.com/HatchetMan111/StromNetzLive>

Selbst gehostetes Live-Dashboard für das deutsche Stromnetz: Strommix, Börsenpreis mit 48-Stunden-Planer, Netzfrequenz, Nachbarländer-Flüsse, DWD-Warnungen und eine interaktive Deutschlandkarte mit Großanlagen. Ein One-Liner erstellt einen schlanken Debian-13-LXC und startet die App als systemd-Service.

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
- **Interaktive Deutschlandkarte:** Leaflet mit OpenStreetMap-Kacheln und lokalem Umriss-Fallback; Layer für Wind, Solar, Speicher, Kraftwerke und DWD-Warnungen; Symbolgröße ∝ √Leistung; Tooltips mit Name, Typ und Leistung.
- **Strommix:** gestapelter Balken und Liste aller Erzeugerarten mit GW und Anteil.
- **Netzfrequenz:** aktueller Wert, Abweichung in mHz, Totband-Status, 30-Minuten-Verlauf und optionaler WebAudio-Ton.
- **Stromampel & 48-Stunden-Planer:** Signal der Energy-Charts, Preisfenster (günstigste 3 Stunden, teuerste Stunde), Preischart mit Hervorhebung, Tageswerte und Geräte-Hinweistabelle.
- **Nachbarländer:** Import/Export/Netto und Tabelle aller 11 Nachbarn mit Richtung.
- **DWD-Warnungen:** Filter (Alle / Stufe 2+ / Unwetter), Bundesland-Chips, Liste mit Stufe, Region, Beschreibung und Gültigkeit.
- **Diagramme:** 24-h-Strommix, 24-h-Börsenpreis, 48-h-Prognose (Wind/Solar) und 30-min-Frequenz.
- **Design:** dunkles Theme als Standard, Hell/Dunkel-Umschalter, `?theme=hz` als Dunkel-Alias, responsive ab 320 px.
- **Betrieb:** Poll-Scheduler mit Fehlerisolation, Backoff, Retry-After-Unterstützung, SQLite-Letztstand, Stale-Anzeige statt Datenverlust.

## Datenquellen und Lizenzen

| Bereich | Quelle | Lizenz |
|---|---|---|
| Strommix, Erzeugung, Erneuerbare | Fraunhofer ISE Energy-Charts (`/public_power`), BNetzA SMARD | CC BY 4.0 |
| Börsenpreis DE-LU | Energy-Charts `/price` (BNetzA SMARD) | CC BY 4.0 |
| Nachbarländer-Flüsse | Energy-Charts `/v2/cbpf` | CC BY 4.0 |
| Prognose (Solar, Wind, EE-Anteil) | Energy-Charts `/v2/public_power_forecast`, `/ren_share_forecast` | CC BY 4.0 |
| Stromampel | Energy-Charts `/v2/signal` | CC BY 4.0 |
| Netzfrequenz | Energy-Charts `/v2/frequency` (1-s-Auflösung, Abruf alle 30 s) | CC BY 4.0 |
| Unwetterwarnungen | DWD WarnWetter `warnings.json` | CC BY 4.0 / GeoNutzV |
| Kartenkacheln | OpenStreetMap | ODbL |
| Verwaltungsgrenzen | geoBoundaries / BKG | dl-de/by-2-0 |
| Anlagenstandorte (Auswahl) | Open Power System Data, Wikidata | CC BY 4.0 / CC0 |

Hinweise:

- Die Netzfrequenz wird alle 60 Sekunden von Energy-Charts abgerufen; der Wert bleibt eine echte 1-Sekunden-Messung. Die übrigen Energy-Charts-Quellen werden konservativ gepollt (Strommix alle 3 min, Börsenpreis und Nachbarländer alle 5 min, Prognose alle 15 min, Stromampel alle 10 min), weil die Daten ohnehin in 15-Minuten-Auflösung vorliegen. Ein interner Request-Pacer mit 429-Cooldown und Retries verhindert Rate-Limit-Fehler; die UI fragt `/api/live` alle 60 s ab.
- Die Karte zeigt eine **Auswahl** bekannter Anlagen (ca. 1.100 Standorte). Auslastungen je Einzelanlage sind nicht öffentlich und werden bewusst nicht erfunden.
- Börsenpreise sind Großhandelspreise ohne Steuern, Abgaben, Netzentgelte und Lieferantenmarge.
- Kein Netzbetreiber-Portal; keine Gewähr für Richtigkeit oder Vollständigkeit. Bei Stromausfall hilft der örtliche Netzbetreiber, bei Gefahr der Notruf 112.

## Architektur

```
StromnetzLive-Proxmox/
├── install/stromnetz-live.sh          # Proxmox-One-Liner-Installer
├── deploy/stromnetz-live.service      # gehärtete systemd-Unit
├── app/backend/
│   ├── requirements.txt / requirements-dev.txt / pytest.ini
│   ├── assets/                        # de_map.json, plants.json, state_centroids.json
│   ├── stromnetz_live/
│   │   ├── main.py                    # FastAPI, /health, /api/live, /api/freq, Assets, SPA
│   │   ├── config.py                  # Settings + Quellen-Takte
│   │   ├── store.py                   # SQLite-Letztstand je Quelle
│   │   ├── scheduler.py               # asynchroner Poll-Scheduler + Backoff
│   │   ├── aggregation.py             # Mix, CO₂, Preisfenster, Flüsse, Stale-Logik
│   │   ├── timeutil.py                # UTC / Europe-Berlin-Helfer
│   │   └── sources/
│   │       ├── energy_charts.py       # Energy-Charts-Adapter + Parser
│   │       └── dwd.py                 # DWD-WarnWetter-Parser
│   └── tests/                         # pytest mit Fixtures
├── app/frontend/                      # React 18 + Vite + Leaflet, eigenes Design
├── tools/build_assets.py              # erzeugt Karten-/Anlagen-Assets neu
├── harness/run.sh                     # Mock-Proxmox-Harness für den Installer
└── README.md / LICENSE
```

### API-Endpunkte

| Endpunkt | Inhalt |
|---|---|
| `GET /health` | Status, Version, Quellenzähler |
| `GET /api/live` | aggregierter Live-Snapshot (Strommix, Preis, Flüsse, Prognose, Signal, Frequenz, DWD, Quellen-Metadaten) |
| `GET /api/freq` | leichter Frequenz-Endpunkt für schnelles UI-Polling |
| `GET /api/sources` | Quellenstatus und Fehler |
| `GET /api/assets/{name}` | `de_map.json`, `plants.json`, `state_centroids.json` |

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

## Tests und Verifikation

```bash
# Backend-Tests (29 Tests, ohne Netz)
cd app/backend && PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -m pytest -q

# Installer-Mock-Harness (180 Assertions, braucht keine echte Proxmox-Umgebung)
bash harness/run.sh

# Frontend-Build
cd app/frontend && npm run build
```

Die Tests decken Parser (Energy-Charts, DWD), Aggregation (CO₂, Preisfenster, Flüsse, Stale-Logik), SQLite-Store und FastAPI-Endpunkte inklusive Security-Header ab. Die Harness prüft Installation, Update, Status, Deinstall, Fehlerketten und Repo-Dateien gegen eine gemockte Proxmox-Umgebung.

**Real auf Proxmox VE 9.1.1 getestet:** One-Liner-Installation, `--status`, `--update`, Kaltstart und Reboot – Service startet automatisch, alle sieben Quellen liefern frische Daten, SQLite-Letztstand bleibt erhalten.

## Bewusst nicht in v1

Speicher-/Ausbau-Tracker, Bundesländer-Speicherstatistik, Ladepreise, Wetter-Anreicherung, Gasthemen, Regelzonen/Redispatch, Rückblick/Jahresvergleich, AT/CH-Ansichten und der Home-Assistant-PLZ-Endpunkt. Dafür wären weitere Quellen und teils API-Keys nötig.

## Attribution

Daten: Fraunhofer ISE Energy-Charts / BNetzA SMARD (CC BY 4.0), DWD WarnWetter (CC BY 4.0 / GeoNutzV), OpenStreetMap-Mitwirkende (ODbL), BKG/geoBoundaries (dl-de/by-2-0), Open Power System Data (CC BY 4.0), Wikidata (CC0).
