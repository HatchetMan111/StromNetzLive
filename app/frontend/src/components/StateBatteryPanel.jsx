import { useState } from 'react'
import { MapPin } from 'lucide-react'
import { fmt } from '../format.js'

const SEGMENTS = [
  { key: 'heim_gwh', label: 'Heimspeicher ≤ 30 kWh', color: '#3ddc97' },
  { key: 'gewerbe_gwh', label: 'Gewerbe bis 1 MWh', color: '#60a5fa' },
  { key: 'gross_gwh', label: 'Großspeicher > 1 MWh', color: '#c084fc' },
]

export default function StateBatteryPanel({ live, onLocateState }) {
  const [selected, setSelected] = useState(null)
  const stats = live?.storage_stats
  const bestand = stats?.bestand || {}
  const states = [...(stats?.bundeslaender || [])].sort((a, b) => b.total_gwh - a.total_gwh)
  if (!states.length) {
    return (
      <section className="panel">
        <div className="panel-head">
          <h2>Batteriespeicher je Bundesland</h2>
        </div>
        <div className="empty">Noch keine Bundesland-Daten geladen.</div>
      </section>
    )
  }
  const maxTotal = Math.max(...states.map((s) => Number(s.total_gwh) || 0), 1)
  const selectState = (state) => {
    setSelected(state.iso)
    onLocateState?.(state.iso, state.name)
  }
  return (
    <section className="panel state-battery-panel">
      <div className="panel-head">
        <h2>Batteriespeicher je Bundesland</h2>
        <span className="panel-meta">MaStR, Auswertung Fraunhofer ISE · Stand 13.10.2026</span>
      </div>
      <div className="state-summary">
        <div><span>Heimspeicher ≤ 30 kWh</span><b className="num">{fmt(bestand.heimspeicher_kap_pct, 0)} %</b><small>{fmt(bestand.heimspeicher_gwh, 1)} GWh · {fmt(bestand.heimspeicher_stueck_pct, 0)} % der Einheiten</small></div>
        <div><span>Gewerbe bis 1 MWh</span><b className="num">{fmt(bestand.gewerbespeicher_kap_pct, 0)} %</b><small>{fmt(bestand.gewerbespeicher_gwh, 2)} GWh</small></div>
        <div><span>Großspeicher &gt; 1 MWh</span><b className="num">{fmt(bestand.grossspeicher_kap_pct, 0)} %</b><small>{fmt(bestand.grossspeicher_gwh, 1)} GWh in {fmt(bestand.grossspeicher_anzahl, 0)} Anlagen</small></div>
        <div><span>Speicher je PV-Leistung (Bund)</span><b className="num">{fmt(bestand.bund_kwh_je_kw_pv, 2)}</b><small>kWh je kW PV</small></div>
      </div>

      <div className="state-layout">
        <div className="state-bars">
          {states.map((state, index) => {
            const active = selected === state.iso
            return (
              <button
                type="button"
                className={`state-bar-row ${active ? 'active' : ''}`}
                key={state.iso}
                onClick={() => selectState(state)}
                title={`${state.name}: ${fmt(state.total_gwh, 2)} GWh – auf Karte zeigen`}
              >
                <span className="state-rank num">{index + 1}</span>
                <span className="state-name">{state.name}</span>
                <span className="state-track">
                  <span
                    className="state-stack"
                    style={{ width: `${(state.total_gwh / maxTotal) * 100}%` }}
                  >
                    {SEGMENTS.map((segment) => {
                      const value = Number(state[segment.key]) || 0
                      if (value <= 0) return null
                      return (
                        <i
                          key={segment.key}
                          style={{
                            width: `${(value / state.total_gwh) * 100}%`,
                            background: segment.color,
                          }}
                          title={`${segment.label}: ${fmt(value, 2)} GWh`}
                        />
                      )
                    })}
                  </span>
                </span>
                <span className="state-value num">{fmt(state.total_gwh, 2)} GWh</span>
                <MapPin size={13} className="state-pin" />
              </button>
            )
          })}
          <div className="state-legend">
            {SEGMENTS.map((segment) => (
              <span key={segment.key}>
                <i className="legend-dot" style={{ background: segment.color }} /> {segment.label}
              </span>
            ))}
            <span className="legend-muted">Klick auf ein Bundesland zeigt es auf der Karte.</span>
          </div>
        </div>

        <div className="state-table-wrap">
          <table className="data-table state-table">
            <thead>
              <tr>
                <th>Bundesland</th>
                <th className="num">Gesamt</th>
                <th className="num">Heim</th>
                <th className="num">Gewerbe</th>
                <th className="num">Groß</th>
                <th className="num">kWh/kW PV</th>
              </tr>
            </thead>
            <tbody>
              {states.map((state) => (
                <tr
                  key={state.iso}
                  className={selected === state.iso ? 'active' : ''}
                  onClick={() => selectState(state)}
                >
                  <td><b>{state.name}</b></td>
                  <td className="num"><b>{fmt(state.total_gwh, 2)}</b></td>
                  <td className="num">{fmt(state.heim_gwh, 2)}</td>
                  <td className="num">{fmt(state.gewerbe_gwh, 2)}</td>
                  <td className="num">{fmt(state.gross_gwh, 2)}</td>
                  <td className="num">{fmt(state.kwh_je_kw_pv, 2)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
      <p className="hint">
        Nutzbare Speicherkapazität in Betrieb nach Bundesland (GWh), Klassen nach nutzbarer Kapazität der
        Anlage. Heimspeicher folgen der Dach-PV; Länder mit viel Freiflächen-PV liegen bei kWh je kW PV
        niedriger, Stadtstaaten höher. Quelle: BNetzA Marktstammdatenregister, Auswertung Fraunhofer ISE
        (Stand 13.10.2026), dl-de/by-2-0.
      </p>
    </section>
  )
}
