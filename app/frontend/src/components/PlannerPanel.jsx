import { PriceBars } from './Charts.jsx'
import { fmt, timeBerlin } from '../format.js'

const DEVICES = [
  {
    name: 'Wärmepumpe / Warmwasser',
    tip: 'Thermenspeicher im günstigen Fenster aufladen',
  },
  {
    name: 'Waschmaschine / Geschirrspüler',
    tip: 'Timer auf das günstige Fenster legen',
  },
  {
    name: 'E-Auto / Wallbox',
    tip: 'Laden im günstigen Fenster, Abendspitze meiden',
  },
]

function WindowBox({ label, window: win, kind }) {
  if (!win) {
    return (
      <div className={`planner-box ${kind}`}>
        <span className="planner-box-label">{label}</span>
        <b>–</b>
        <span className="planner-box-sub">noch keine passenden Preisfenster</span>
      </div>
    )
  }
  return (
    <div className={`planner-box ${kind}`}>
      <span className="planner-box-label">{label}</span>
      <b className="num">
        {win.day_label} {win.start_hm}–{win.end_hm}
      </b>
      <span className="planner-box-sub num">
        Ø {fmt(win.avg_ct_kwh, 2)} ct/kWh · {fmt(win.avg_eur_mwh, 1)} €/MWh
      </span>
    </div>
  )
}

export default function PlannerPanel({ live }) {
  const price = live?.price
  const signal = live?.signal
  if (!price) {
    return (
      <section className="panel">
        <div className="panel-head">
          <h2>Stromampel &amp; 48-Stunden-Planer</h2>
        </div>
        <div className="empty">Noch keine Preisdaten geladen.</div>
      </section>
    )
  }
  const color = signal?.current_color || 'grau'
  const best = price.best_window_3h
  const peak = price.peak_window_1h
  return (
    <section className="panel planner-panel">
      <div className="panel-head">
        <h2>Stromampel &amp; 48-Stunden-Planer</h2>
        <span className="panel-meta">Day-Ahead DE-LU · Stand {timeBerlin(price.current_ts)} Uhr</span>
      </div>
      <div className="planner-top">
        <div className="ampel-card">
          <span className="ampel-label">Stromampel</span>
          <div className="ampel-row">
            <span className={`ampel-dot ampel-${color}`} />
            <div>
              <b>{signal?.current_label || 'nicht verfügbar'}</b>
              <span>
                {signal?.current_share_pct != null
                  ? `${fmt(signal.current_share_pct, 1)} % Erneuerbaren-Anteil am Verbrauch`
                  : 'Signal der Energy-Charts'}
              </span>
            </div>
          </div>
        </div>
        <div className="price-now">
          <span className="planner-box-label">Börsenpreis jetzt</span>
          <b className="num">
            {fmt(price.current_ct_kwh, 2)} <small>ct/kWh</small>
          </b>
          <span className="planner-box-sub num">{fmt(price.current_eur_mwh, 2)} €/MWh</span>
        </div>
        <WindowBox label="Günstigste 3 Stunden" window={best} kind="best" />
        <WindowBox label="Teuerste Stunde (meiden)" window={peak} kind="peak" />
      </div>

      <div className="price-chart-wrap">
        <div className="chart-legend">
          <span><i className="legend-dot" style={{ background: '#60a5fa' }} /> Preis</span>
          <span><i className="legend-dot" style={{ background: '#ffd234' }} /> günstigstes 3-h-Fenster</span>
          <span><i className="legend-dot" style={{ background: '#f8fafc' }} /> jetzt</span>
          <span className="legend-muted">Vergangenheit gedimmt · 15-Minuten-Slots</span>
        </div>
        <PriceBars
          points={price.series_48h}
          bestWindow={best}
          currentTs={price.current_ts}
          height={240}
        />
        <div className="price-stats">
          <span>Min <b className="num">{fmt(price.min_eur_mwh, 2)}</b> €/MWh</span>
          <span>Ø <b className="num">{fmt(price.avg_eur_mwh, 2)}</b> €/MWh</span>
          <span>Max <b className="num">{fmt(price.max_eur_mwh, 2)}</b> €/MWh</span>
          <span>
            Spanne{' '}
            <b className="num">
              {price.max_eur_mwh != null && price.min_eur_mwh != null
                ? fmt(price.max_eur_mwh - price.min_eur_mwh, 2)
                : '–'}
            </b>{' '}
            €/MWh
          </span>
        </div>
      </div>

      <div className="device-table">
        <h3>Was das für drei Geräte heißt</h3>
        <div className="device-grid">
          {DEVICES.map((device) => (
            <div className="device-card" key={device.name}>
              <b>{device.name}</b>
              <span>{device.tip}</span>
              <span className="device-times num">
                {best ? `Günstig: ${best.day_label} ${best.start_hm}–${best.end_hm}` : 'Günstig: –'}
                <br />
                {peak ? `Meiden: ${peak.day_label} ${peak.start_hm}–${peak.end_hm}` : 'Meiden: –'}
              </span>
            </div>
          ))}
        </div>
      </div>
      <p className="hint">
        Börsenpreis ohne Steuern, Abgaben, Netzentgelte und Lieferantenmarge; der Endverbraucherpreis
        liegt deutlich höher. Günstigstes 3-Stunden- und teuerste 1-Stunden-Fenster werden aus den
        verfügbaren Day-Ahead-Preisen berechnet.
      </p>
    </section>
  )
}
