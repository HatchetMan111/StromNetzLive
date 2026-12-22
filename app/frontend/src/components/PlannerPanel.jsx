import { HourlyPriceBars } from './Charts.jsx'
import { fmt, fmt0, signed, timeBerlin } from '../format.js'

const DEVICES = [
  { name: 'Waschmaschine / Geschirrspüler', kwh: 1, tip: 'Timer in das günstige Fenster legen' },
  { name: 'Wärmepumpe / Warmwasser', kwh: 6, tip: 'Thermenspeicher im günstigen Fenster aufladen' },
  { name: 'E-Auto / Wallbox', kwh: 30, tip: 'Laden im günstigen Fenster, Abendspitze meiden' },
]

function WindowBox({ label, window: win, kind, delta = false }) {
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
      {delta && win.delta_vs_now_ct != null && (
        <span className="planner-box-delta num">
          {win.delta_vs_now_ct < 0
            ? `${fmt(Math.abs(win.delta_vs_now_ct), 2)} ct unter jetzt`
            : win.delta_vs_now_ct > 0
              ? `${fmt(win.delta_vs_now_ct, 2)} ct über jetzt`
              : 'gleich jetzt'}
        </span>
      )}
    </div>
  )
}

function SpreadCard({ label, value, unit, sub, tone }) {
  return (
    <div className={`spread-card ${tone || ''}`}>
      <span className="spread-label">{label}</span>
      <b className="num">
        {value} <small>{unit}</small>
      </b>
      <span className="spread-sub num">{sub}</span>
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
  const today = price.today_stats || {}
  const econ = price.storage_economics || {}
  const totals = live?.power?.today_totals || {}
  const hours = price.hourly_48h || []
  const cheapCt = best?.avg_ct_kwh ?? null
  const peakCt = peak?.avg_ct_kwh ?? null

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
                  ? `${fmt(signal.current_share_pct, 1)} % Erneuerbare am Verbrauch`
                  : 'Signal der Energy-Charts'}
              </span>
            </div>
          </div>
          <p className="ampel-advice">{signal?.current_advice || 'Keine Signaldaten verfügbar.'}</p>
        </div>
        <div className="price-now">
          <span className="planner-box-label">Börsenpreis jetzt</span>
          <b className="num">
            {fmt(price.current_ct_kwh, 2)} <small>ct/kWh</small>
          </b>
          <span className="planner-box-sub num">{fmt(price.current_eur_mwh, 2)} €/MWh</span>
        </div>
        <WindowBox label="Günstigste 3 Stunden" window={best} kind="best" delta />
        <WindowBox label="Teuerste Stunde (meiden)" window={peak} kind="peak" />
      </div>

      <div className="price-chart-wrap">
        <div className="chart-legend">
          <span><i className="legend-dot" style={{ background: '#60a5fa' }} /> Preis je Stunde</span>
          <span><i className="legend-dot" style={{ background: '#ffd234' }} /> günstigstes 3-h-Fenster</span>
          <span><i className="legend-dot" style={{ background: '#ef4444' }} /> teuerste Stunde</span>
          <span><i className="legend-dot" style={{ background: '#f8fafc' }} /> jetzt</span>
          <span><i className="legend-dot" style={{ background: '#3ddc97' }} /> Signal (grün/gelb/rot)</span>
          <span className="legend-muted">Vergangenheit gedimmt · Stundenbalken aus 15-Minuten-Slots</span>
        </div>
        <HourlyPriceBars
          hours={hours}
          bestWindow={best}
          peakWindow={peak}
          currentTs={price.current_ts}
          height={270}
        />
        <div className="price-stats">
          <span>48-h-Min <b className="num">{fmt(price.min_eur_mwh, 2)}</b> €/MWh</span>
          <span>48-h-Ø <b className="num">{fmt(price.avg_eur_mwh, 2)}</b> €/MWh</span>
          <span>48-h-Max <b className="num">{fmt(price.max_eur_mwh, 2)}</b> €/MWh</span>
          <span className="tomorrow-note">
            {price.tomorrow_available
              ? 'Preise für morgen sind veröffentlicht.'
              : 'Preise für morgen folgen gegen 13 Uhr.'}
          </span>
        </div>
      </div>

      <div className="spread-grid">
        <SpreadCard
          label="Live-Tages-Spread heute"
          value={today.daily_spread_ct != null ? `${fmt(today.daily_spread_ct, 2)} ct/kWh` : '–'}
          unit={today.daily_spread_ct != null ? `${fmt(today.daily_spread_ct * 10, 0)} €/MWh` : ''}
          sub={
            today.available
              ? `Min ${today.min_hm} · ${fmt(today.min_ct_kwh, 2)} ct · Max ${today.max_hm} · ${fmt(today.max_ct_kwh, 2)} ct`
              : 'noch keine Tagesdaten'
          }
          tone="best"
        />
        <SpreadCard
          label="Abend minus Mittag"
          value={today.evening_midday_spread_ct != null ? `${signed(today.evening_midday_spread_ct, 2)} ct/kWh` : '–'}
          unit={today.evening_midday_spread_ct != null ? `${signed(today.evening_midday_spread_ct * 10, 0)} €/MWh` : ''}
          sub={
            today.evening_midday_spread_ct != null
              ? `18–20 Uhr Ø ${fmt(today.evening_avg_ct, 2)} ct vs. 12–14 Uhr Ø ${fmt(today.midday_avg_ct, 2)} ct`
              : 'keine Vergleichswerte'
          }
          tone={today.evening_midday_spread_ct > 0 ? 'peak' : ''}
        />
        <SpreadCard
          label="Speicher-Wirtschaftlichkeit"
          value={econ.margin_ct_kwh != null ? `${signed(econ.margin_ct_kwh, 2)} ct/kWh` : '–'}
          unit="vor Zykluskosten"
          sub={`η = ${fmt(econ.eta_roundtrip_pct ?? 88, 0)} % · Puffer ~${fmt(econ.efficiency_buffer_ct ?? 2, 1)} ct · wirtschaftlich ab ~4–6 ct/kWh`}
          tone={econ.economic ? 'good' : ''}
        />
        <SpreadCard
          label="Heute seit Mitternacht"
          value={`${fmt(totals.energy_gwh, 0)} GWh`}
          unit={totals.cost_eur_mio != null ? `${fmt(totals.cost_eur_mio, 1)} Mio. € Börsenwert` : ''}
          sub={`${totals.co2_tonnes != null ? `${fmt0(totals.co2_tonnes)} t CO₂` : 'CO₂ k. A.'} · Ø ${fmt(totals.ren_avg_pct, 0)} % Erneuerbare · ${fmt(totals.measured_hours, 1)} h Messwerte`}
          tone="neutral"
        />
      </div>

      <div className="econ-row">
        <div className="econ-note">
          <b>Speicher-Einordnung:</b> {econ.label || '–'} – {econ.note}
        </div>
        <div className="ise-note">
          <b>Fraunhofer ISE (Okt. 2026, Modellrechnung):</b> 20 GW 2-h-Batterien senken den mittleren
          Tages-Spread um 60 % (130 → 53 €/MWh); negative Preisstunden halbieren sich (575 → 271).
          {' '}
          <a
            href="https://energy-charts.info/presentations/2026-10-20_Speicher_Bestand_Bedarf_SolarClusterBW.pdf"
            target="_blank"
            rel="noreferrer"
          >
            Quelle: Energy-Charts / Fraunhofer ISE
          </a>
        </div>
      </div>

      <div className="device-table">
        <h3>Was das für drei Geräte heißt</h3>
        <div className="device-table-wrap">
          <table className="data-table device-table-grid">
            <thead>
              <tr>
                <th>Gerät</th>
                <th className="num">Energie</th>
                <th className="num">Günstigste 3 h</th>
                <th className="num">Teuerste Stunde</th>
                <th className="num">Ersparnis</th>
              </tr>
            </thead>
            <tbody>
              {DEVICES.map((device) => {
                const cheap = cheapCt != null ? (cheapCt / 100) * device.kwh : null
                const expensive = peakCt != null ? (peakCt / 100) * device.kwh : null
                const saving = cheap != null && expensive != null ? expensive - cheap : null
                return (
                  <tr key={device.name}>
                    <td>
                      <b>{device.name}</b>
                      <span className="cell-sub">{device.tip}</span>
                    </td>
                    <td className="num">{fmt(device.kwh, 0)} kWh</td>
                    <td className="num">
                      <b>{cheap != null ? `${fmt(cheap, 2)} €` : '–'}</b>
                      {best && <span className="cell-sub">{best.day_label} {best.start_hm}–{best.end_hm}</span>}
                    </td>
                    <td className="num">
                      <b>{expensive != null ? `${fmt(expensive, 2)} €` : '–'}</b>
                      {peak && <span className="cell-sub">{peak.day_label} {peak.start_hm}–{peak.end_hm}</span>}
                    </td>
                    <td className="num">
                      <b className={saving > 0 ? 'good' : ''}>{saving != null ? `${fmt(saving, 2)} €` : '–'}</b>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      </div>
      <p className="hint">
        Börsenpreis ohne Steuern, Abgaben, Netzentgelte und Lieferantenmarge; der Endverbraucherpreis
        liegt deutlich höher. Gerätekosten sind reine Börsenstrom-Kosten. Günstigstes 3-Stunden- und
        teuerste 1-Stunden-Fenster werden aus den verfügbaren Day-Ahead-Preisen berechnet.
      </p>
    </section>
  )
}
