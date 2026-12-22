import { Activity, ArrowLeftRight, Gauge, Wind } from 'lucide-react'
import { fmt, signed } from '../format.js'

const FACTOR_ICONS = {
  load: Gauge,
  wind_north_south: Wind,
  frequency: Activity,
  border_flow: ArrowLeftRight,
}

export default function GridStressPanel({ live }) {
  const stress = live?.grid_stress
  if (!stress) {
    return (
      <section className="panel">
        <div className="panel-head">
          <h2>Netzbelastung Deutschland</h2>
        </div>
        <div className="empty">Noch keine Netzlastdaten geladen.</div>
      </section>
    )
  }
  const score = Number(stress.score_pct) || 0
  const levelClass = `stress-${stress.level || 'normal'}`
  return (
    <section className="panel grid-stress-panel">
      <div className="panel-head">
        <h2>Netzbelastung Deutschland</h2>
        <span className="panel-meta">Live-Index aus Messwerten</span>
      </div>
      <div className="stress-top">
        <div className="stress-score">
          <b className="num">{fmt(score, 0)} %</b>
          <span className={`stress-badge ${levelClass}`}>{stress.label_de || stress.level}</span>
        </div>
        <div className="stress-bar-wrap">
          <div className="stress-bar" role="img" aria-label={`Netzbelastung ${fmt(score, 0)} Prozent`}>
            <span className="stress-bar-fill" style={{ width: `${Math.min(100, Math.max(0, score))}%` }} />
            <i className="stress-mark" style={{ left: '25%' }} title="25 %" />
            <i className="stress-mark" style={{ left: '55%' }} title="55 %" />
            <i className="stress-mark" style={{ left: '75%' }} title="75 %" />
          </div>
          <div className="stress-bar-labels">
            <span>niedrig</span>
            <span>normal</span>
            <span>erhöht</span>
            <span>hoch</span>
          </div>
        </div>
      </div>
      <p className="stress-summary">{stress.summary_de}</p>
      <div className="stress-factors">
        {(stress.factors || []).map((factor) => {
          const Icon = FACTOR_ICONS[factor.key] || Gauge
          return (
            <div className="stress-factor" key={factor.key}>
              <div className="stress-factor-head">
                <span className="stress-factor-name">
                  <Icon size={15} /> {factor.name_de}
                </span>
                <span className="stress-factor-weight">{fmt(factor.weight_pct, 0)} % Gewicht</span>
              </div>
              <b className="num">{factor.value_de}</b>
              <div className="stress-factor-bar">
                <span
                  className="stress-factor-fill"
                  style={{ width: `${Math.min(100, Math.max(0, factor.load_pct || 0))}%` }}
                />
              </div>
              <span className="stress-factor-meta num">
                {fmt(factor.load_pct, 0)} % Ausschlag · Beitrag {fmt(factor.contribution_pct, 1)} %
              </span>
              <span className="cell-sub">{factor.reason_de}</span>
            </div>
          )
        })}
      </div>
      {live?.flows && (
        <p className="stress-net num">
          Netto-Grenzfluss gesamt: <b>{signed(live.flows.net_gw, 2)} GW</b> (
          {live.flows.net_gw >= 0 ? 'Import' : 'Export'}) · Windanteil an Last:{' '}
          <b>
            {live?.power?.load_gw
              ? `${fmt(((live.power.mix_gw?.wind || 0) / live.power.load_gw) * 100, 1)} %`
              : '–'}
          </b>
        </p>
      )}
      <p className="hint">{stress.disclaimer}</p>
    </section>
  )
}
