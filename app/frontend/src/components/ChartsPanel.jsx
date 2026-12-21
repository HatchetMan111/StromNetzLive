import { useState } from 'react'
import { LineChart, Sparkline, StackedAreaChart } from './Charts.jsx'
import { fmt, MIX_COLORS } from '../format.js'

const TABS = [
  { id: 'mix', label: 'Strommix 24 h' },
  { id: 'price', label: 'Börsenpreis 24 h' },
  { id: 'forecast', label: 'Prognose 48 h' },
  { id: 'freq', label: 'Frequenz 30 min' },
]

export default function ChartsPanel({ live, freqData }) {
  const [tab, setTab] = useState('mix')
  const power = live?.power
  const price = live?.price
  const forecast = live?.forecast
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
      {tab === 'price' && <PriceChart price={price} />}
      {tab === 'forecast' && <ForecastChart forecast={forecast} />}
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

function PriceChart({ price }) {
  const series = price?.series || []
  if (!series.length) return <div className="chart-empty">Keine Preisdaten verfügbar.</div>
  const timestamps = series.map((p) => p.ts)
  const values = series.map((p) => p.eur_mwh)
  return (
    <div className="chart-block">
      <div className="chart-legend">
        <span><i className="legend-dot" style={{ background: '#60a5fa' }} /> Day-Ahead DE-LU (€/MWh)</span>
        <span className="legend-muted">24 Stunden, 15-Minuten-Slots</span>
      </div>
      <LineChart
        timestamps={timestamps}
        lines={[{ key: 'price', label: 'Börsenpreis', values, color: '#60a5fa' }]}
        height={250}
        unit="€/MWh"
        zeroLine
      />
      <div className="chart-foot">
        <span>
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
