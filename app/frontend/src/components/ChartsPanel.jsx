import { useState } from 'react'
import { LineChart, StackedAreaChart } from './Charts.jsx'
import { fmt, MIX_COLORS } from '../format.js'

const TABS = [
  { id: 'mix', label: 'Strommix 24 h' },
  { id: 'fossil', label: 'Kohle/Gas/Last' },
  { id: 'price', label: 'Börsenpreis 48 h' },
  { id: 'forecast', label: 'Wind/Solar 48 h' },
  { id: 'share', label: 'EE-Anteil am Verbrauch' },
  { id: 'flows', label: 'Nachbarländer' },
  { id: 'freq', label: 'Frequenz 30 min' },
]

export default function ChartsPanel({ live, freqData }) {
  const [tab, setTab] = useState('mix')
  const power = live?.power
  const price = live?.price
  const forecast = live?.forecast
  const flows = live?.flows
  const freq = freqData?.freq || live?.freq

  return (
    <section className="panel charts-panel">
      <div className="panel-head">
        <h2>Diagramme</h2>
        <div className="segmented" role="tablist" aria-label="Diagramm wechseln">
          {TABS.map((entry) => (
            <button
              key={entry.id}
              type="button"
              role="tab"
              aria-selected={tab === entry.id}
              className={tab === entry.id ? 'active' : ''}
              onClick={() => setTab(entry.id)}
            >
              {entry.label}
            </button>
          ))}
        </div>
      </div>

      {tab === 'mix' && <MixChart power={power} mixOrder={live?.mix_order} mixLabels={live?.mix_labels} />}
      {tab === 'fossil' && <FossilChart power={power} />}
      {tab === 'price' && <PriceChart price={price} />}
      {tab === 'forecast' && <ForecastChart forecast={forecast} />}
      {tab === 'share' && <ShareChart power={power} forecast={forecast} />}
      {tab === 'flows' && <FlowsChart flows={flows} />}
      {tab === 'freq' && <FreqChart freq={freq} />}
    </section>
  )
}

function MixChart({ power, mixOrder, mixLabels }) {
  const series24 = power?.series_24h
  if (!series24?.unix_seconds?.length) return <div className="chart-empty">Keine Verlaufsdaten verfügbar.</div>
  const order = mixOrder || Object.keys(series24.mix_gw || {})
  const series = order
    .filter((key) => series24.mix_gw?.[key])
    .map((key) => ({
      key,
      label: mixLabels?.[key] || key,
      values: series24.mix_gw[key],
    }))
  return (
    <div className="chart-block">
      <div className="chart-legend">
        {series.map((entry) => (
          <span key={entry.key}>
            <i className="legend-dot" style={{ background: MIX_COLORS[entry.key] || '#94a3b8' }} />
            {entry.label}
          </span>
        ))}
      </div>
      <StackedAreaChart
        timestamps={series24.unix_seconds}
        series={series}
        colors={MIX_COLORS}
        height={250}
        unit="Erzeugung in GW"
      />
      <div className="chart-foot">
        <span>24-Stunden-Verlauf der inländischen Erzeugung nach Energieträgern.</span>
        <span className="legend-muted">Daten: Energy-Charts / SMARD (CC BY 4.0)</span>
      </div>
    </div>
  )
}

function FossilChart({ power }) {
  const series24 = power?.series_24h
  if (!series24?.unix_seconds?.length) return <div className="chart-empty">Keine Verlaufsdaten verfügbar.</div>
  const mix = series24.mix_gw || {}
  const timestamps = series24.unix_seconds
  const lines = [
    { key: 'load', label: 'Verbrauch', values: series24.load_gw, color: '#e2e8f0' },
    { key: 'braunkohle', label: 'Braunkohle', values: mix.braunkohle, color: MIX_COLORS.braunkohle },
    { key: 'steinkohle', label: 'Steinkohle', values: mix.steinkohle, color: MIX_COLORS.steinkohle },
    { key: 'gas', label: 'Erdgas', values: mix.gas, color: MIX_COLORS.gas },
  ]
  const latest = (values) => {
    for (let i = (values || []).length - 1; i >= 0; i--) {
      if (values[i] != null) return values[i]
    }
    return null
  }
  return (
    <div className="chart-block">
      <div className="chart-legend">
        {lines.map((line) => (
          <span key={line.key}>
            <i className="legend-dot" style={{ background: line.color }} /> {line.label} (GW)
          </span>
        ))}
        <span className="legend-muted">24 Stunden, 15-Minuten-Slots</span>
      </div>
      <LineChart timestamps={timestamps} lines={lines} height={250} unit="GW" />
      <div className="chart-foot">
        <span className="num">
          Aktuell: Verbrauch {fmt(latest(series24.load_gw), 1)} GW · Braunkohle {fmt(latest(mix.braunkohle), 1)} GW ·
          Steinkohle {fmt(latest(mix.steinkohle), 1)} GW · Gas {fmt(latest(mix.gas), 1)} GW
        </span>
        <span className="legend-muted">Daten: Energy-Charts / SMARD (CC BY 4.0)</span>
      </div>
    </div>
  )
}

function PriceChart({ price }) {
  const series = price?.series_48h || []
  if (!series.length) return <div className="chart-empty">Keine Preisdaten verfügbar.</div>
  const timestamps = series.map((p) => p.ts)
  const values = series.map((p) => p.eur_mwh)
  return (
    <div className="chart-block">
      <div className="chart-legend">
        <span><i className="legend-dot" style={{ background: '#60a5fa' }} /> Day-Ahead DE-LU (€/MWh)</span>
        <span className="legend-muted">48 Stunden, 15-Minuten-Slots</span>
      </div>
      <LineChart
        timestamps={timestamps}
        lines={[{ key: 'price', label: 'Börsenpreis', values, color: '#60a5fa' }]}
        height={250}
        unit="€/MWh"
        zeroLine
      />
      <div className="chart-foot">
        <span className="num">
          Min {fmt(price.min_eur_mwh, 2)} €/MWh · Ø {fmt(price.avg_eur_mwh, 2)} €/MWh · Max{' '}
          {fmt(price.max_eur_mwh, 2)} €/MWh
        </span>
        <span className="legend-muted">Börsenpreis ohne Steuern und Abgaben</span>
      </div>
    </div>
  )
}

function ForecastChart({ forecast }) {
  const series = forecast?.series_48h || []
  if (!series.length) return <div className="chart-empty">Keine Prognosedaten verfügbar.</div>
  const timestamps = series.map((p) => p.ts)
  const solar = series.map((p) => p.solar_gw)
  const wind = series.map((p) => p.wind_gw)
  const maxRen = Math.max(
    ...series.map((p) => p.ren_share_pct).filter((v) => v !== null && v !== undefined),
    0,
  )
  const visible = series.filter((_, index) => index % 2 === 0).slice(0, 96)
  return (
    <div className="chart-block">
      <div className="chart-legend">
        <span><i className="legend-dot" style={{ background: '#3ddc97' }} /> Wind (GW)</span>
        <span><i className="legend-dot" style={{ background: '#ffd234' }} /> Solar (GW)</span>
        <span className="legend-muted">48-h-Prognose, 15-Minuten-Slots</span>
      </div>
      <LineChart
        timestamps={timestamps}
        lines={[
          { key: 'wind', label: 'Wind', values: wind, color: '#3ddc97' },
          { key: 'solar', label: 'Solar', values: solar, color: '#ffd234' },
        ]}
        height={250}
        unit="GW"
      />
      <div className="chart-foot">
        <span>Erneuerbaren-Anteil-Prognose max. {fmt(maxRen, 1)} %</span>
        <span className="legend-muted">Daten: Energy-Charts Prognose (CC BY 4.0)</span>
      </div>
      <details className="values-details">
        <summary>Werte als Tabelle (2-h-Auswahl)</summary>
        <div className="values-table-wrap">
          <table className="data-table compact">
            <thead>
              <tr><th>Zeit</th><th className="num">Wind GW</th><th className="num">Solar GW</th><th className="num">EE-Anteil %</th></tr>
            </thead>
            <tbody>
              {visible.map((p) => (
                <tr key={p.ts}>
                  <td>{new Date(p.ts * 1000).toLocaleString('de-DE', { timeZone: 'Europe/Berlin', weekday: 'short', hour: '2-digit', minute: '2-digit' })}</td>
                  <td className="num">{fmt(p.wind_gw, 1)}</td>
                  <td className="num">{fmt(p.solar_gw, 1)}</td>
                  <td className="num">{fmt(p.ren_share_pct, 0)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </div>
  )
}

function ShareChart({ power, forecast }) {
  const series24 = power?.series_24h
  const fc = forecast?.series_48h || []
  if (!series24?.unix_seconds?.length && !fc.length) {
    return <div className="chart-empty">Keine Anteilsdaten verfügbar.</div>
  }
  const actualMap = new Map()
  ;(series24?.unix_seconds || []).forEach((ts, i) => {
    const value = series24.renewable_share_load_pct?.[i]
    if (value != null) actualMap.set(ts, value)
  })
  const forecastMap = new Map()
  fc.forEach((p) => {
    if (p.ren_share_pct != null) forecastMap.set(p.ts, p.ren_share_pct)
  })
  const timestamps = [...new Set([...actualMap.keys(), ...forecastMap.keys()])].sort((a, b) => a - b)
  const actual = timestamps.map((ts) => (actualMap.has(ts) ? actualMap.get(ts) : null))
  const prognosis = timestamps.map((ts) => (forecastMap.has(ts) ? forecastMap.get(ts) : null))
  return (
    <div className="chart-block">
      <div className="chart-legend">
        <span><i className="legend-dot" style={{ background: '#3ddc97' }} /> Ist: EE-Anteil am Verbrauch (24 h)</span>
        <span><i className="legend-dot" style={{ background: '#ffd234' }} /> Prognose: EE-Anteil am Verbrauch (48 h)</span>
      </div>
      <LineChart
        timestamps={timestamps}
        lines={[
          { key: 'actual', label: 'Ist', values: actual, color: '#3ddc97' },
          { key: 'forecast', label: 'Prognose', values: prognosis, color: '#ffd234' },
        ]}
        height={250}
        unit="%"
        valueScale={1}
      />
      <div className="chart-foot">
        <span>
          Aktuell: {fmt(power?.renewable_share_load_pct, 1)} % Erneuerbare am Verbrauch ·{' '}
          {fmt(power?.renewable_share_gen_pct, 1)} % an der Erzeugung
        </span>
        <span className="legend-muted">Daten: Energy-Charts (CC BY 4.0)</span>
      </div>
    </div>
  )
}

function FlowsChart({ flows }) {
  const neighbors = flows?.neighbors || []
  if (!neighbors.length) return <div className="chart-empty">Keine Flussdaten verfügbar.</div>
  const maxAbs = Math.max(...neighbors.map((n) => Math.abs(n.gw || 0)), 1)
  const W = 720
  const rowH = 30
  const height = neighbors.length * rowH + 34
  const center = W / 2
  const half = W / 2 - 84
  return (
    <div className="chart-block">
      <div className="chart-legend">
        <span><i className="legend-dot" style={{ background: '#3ddc97' }} /> Import nach Deutschland</span>
        <span><i className="legend-dot" style={{ background: '#f87171' }} /> Export aus Deutschland</span>
        <span className="legend-muted">Physische Grenzflüsse, GW</span>
      </div>
      <svg className="chart-svg chart-svg-tall" viewBox={`0 0 ${W} ${height}`} preserveAspectRatio="none" role="img" aria-label="Stromfluss mit Nachbarländern">
        <line x1={center} x2={center} y1="6" y2={height - 8} stroke="currentColor" strokeOpacity="0.3" vectorEffect="non-scaling-stroke" />
        {neighbors.map((n, i) => {
          const y = 16 + i * rowH
          const width = (Math.abs(n.gw) / maxAbs) * half
          const isImport = n.gw > 0
          const color = isImport ? '#3ddc97' : '#f87171'
          const x = isImport ? center - width : center
          return (
            <g key={n.key}>
              <text x={center - 8} y={y + 4} textAnchor="end" className="chart-axis-text">
                {n.name}
              </text>
              <rect x={x} y={y - 8} width={Math.max(1, width)} height="15" rx="2" fill={color} opacity="0.85">
                <title>{`${n.name}: ${n.gw > 0 ? '+' : ''}${fmt(n.gw, 2)} GW`}</title>
              </rect>
              <text x={center + 8} y={y + 4} textAnchor="start" className="chart-axis-text">
                {`${n.gw > 0 ? '+' : ''}${fmt(n.gw, 2)} GW`}
              </text>
            </g>
          )
        })}
      </svg>
      <div className="chart-foot">
        <span className="num">
          Import {fmt(flows.import_gw, 2)} GW · Export {fmt(flows.export_gw, 2)} GW · Netto {flows.net_gw >= 0 ? '+' : ''}
          {fmt(flows.net_gw, 2)} GW
        </span>
        <span className="legend-muted">Positiv = Import, negativ = Export · Energy-Charts cbpf (CC BY 4.0)</span>
      </div>
    </div>
  )
}

function FreqChart({ freq }) {
  const history = freq?.history || []
  if (!history.length) return <div className="chart-empty">Keine Frequenzdaten verfügbar.</div>
  const timestamps = history.map((p) => p.ts)
  const values = history.map((p) => p.hz)
  const min = Math.min(...values)
  const max = Math.max(...values)
  const avg = values.reduce((a, b) => a + b, 0) / values.length
  return (
    <div className="chart-block">
      <div className="chart-legend">
        <span><i className="legend-dot" style={{ background: '#3ddc97' }} /> Netzfrequenz (Hz)</span>
        <span className="legend-muted">30 Minuten, 3-Sekunden-Auflösung, Sollwert 50,000 Hz</span>
      </div>
      <LineChart
        timestamps={timestamps}
        lines={[{ key: 'freq', label: 'Netzfrequenz', values, color: '#3ddc97' }]}
        height={250}
        unit="Hz"
        digits={3}
      />
      <div className="chart-foot">
        <span>
          Min {fmt(min, 3)} Hz · Ø {fmt(avg, 3)} Hz · Max {fmt(max, 3)} Hz
        </span>
        <span className="legend-muted">Daten: Energy-Charts / Netzfrequenz (CC BY 4.0)</span>
      </div>
    </div>
  )
}
