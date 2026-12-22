import { ExternalLink } from 'lucide-react'
import { timeSecondsBerlin } from '../format.js'

const SOURCES = [
  {
    name: 'Fraunhofer ISE Energy-Charts',
    url: 'https://www.energy-charts.info',
    note: 'Strommix, Preis, Grenzflüsse, Prognose, Frequenz, Pumpspeicher, installierte Leistung · CC BY 4.0',
  },
  {
    name: 'BNetzA SMARD',
    url: 'https://www.smard.de',
    note: 'Day-Ahead-Preise und Erzeugungsdaten · CC BY 4.0',
  },
  {
    name: 'DWD WarnWetter',
    url: 'https://www.dwd.de/warnungen',
    note: 'Amtliche Wetter- und Unwetterwarnungen · CC BY 4.0 / GeoNutzV',
  },
  {
    name: 'OpenStreetMap',
    url: 'https://www.openstreetmap.org/copyright',
    note: 'Kartenkacheln · ODbL',
  },
  {
    name: 'BKG / geoBoundaries',
    url: 'https://www.bkg.bund.de',
    note: 'Verwaltungsgrenzen · dl-de/by-2-0',
  },
  {
    name: 'Open Power System Data & Wikidata',
    url: 'https://open-power-system-data.org',
    note: 'Anlagenstandorte (Auswahl) · CC BY 4.0 / CC0',
  },
  {
    name: 'BNetzA Marktstammdatenregister',
    url: 'https://www.marktstammdatenregister.de',
    note: 'Speicherbestand je Bundesland & Klassen (Snapshot 13.10.2026) · dl-de/by-2-0',
  },
  {
    name: 'Fraunhofer ISE Energy-Charts Speicherstudie',
    url: 'https://energy-charts.info/presentations/2026-10-20_Speicher_Bestand_Bedarf_SolarClusterBW.pdf',
    note: 'Speicher-Bestand, Bedarf, Pipeline, Marktwirkung (20.10.2026)',
  },
  {
    name: 'Open-Meteo (DWD ICON)',
    url: 'https://open-meteo.com',
    note: 'Windfeld für die Kartenanimation · CC BY 4.0',
  },
]

export default function Footer({ live }) {
  const sources = live?.sources || {}
  return (
    <footer className="footer">
      <div className="footer-grid">
        <div>
          <h3>Stromnetz Live</h3>
          <p>
            Lokales Live-Dashboard für das deutsche Stromnetz. Unabhängiges Informationsprojekt, kein
            Netzbetreiber-Portal. Keine Gewähr für Richtigkeit oder Vollständigkeit; bei Stromausfall
            hilft der örtliche Netzbetreiber, bei Gefahr der Notruf 112.
          </p>
          <p className="footer-api">
            Offene JSON-Endpunkte dieser Instanz: <code>/api/live</code>, <code>/api/freq</code>,{' '}
            <code>/health</code>
          </p>
        </div>
        <div>
          <h3>Datenquellen &amp; Lizenzen</h3>
          <ul className="source-list">
            {SOURCES.map((source) => (
              <li key={source.name}>
                <a href={source.url} target="_blank" rel="noreferrer">
                  {source.name} <ExternalLink size={11} />
                </a>
                <span>{source.note}</span>
              </li>
            ))}
          </ul>
        </div>
        <div>
          <h3>Quellenstatus</h3>
          <div className="source-status">
            {Object.entries(sources).map(([key, meta]) => (
              <div className="status-row" key={key}>
                <span className={`status-dot ${meta.ok && !meta.stale ? 'ok' : meta.stale ? 'stale' : 'error'}`} />
                <span className="status-label">{meta.label}</span>
                <span className="status-time num">
                  {meta.updated_unix ? timeSecondsBerlin(meta.updated_unix) : '–'}
                </span>
              </div>
            ))}
          </div>
          {live?.degraded && (
            <p className="footer-warn">
              Mindestens eine Quelle ist veraltet oder gestört; die Anzeige bleibt mit dem letzten
              guten Stand nutzbar.
            </p>
          )}
          <p className="footer-version">
            Version {live?.meta?.version || '1.1.0'} · UI-Polling 60 s · Frequenz 60 s
          </p>
        </div>
      </div>
    </footer>
  )
}
