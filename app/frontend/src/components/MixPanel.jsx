import { fmt, MIX_COLORS, timeBerlin } from '../format.js'

export default function MixPanel({ live }) {
  const power = live?.power
  if (!power) {
    return (
      <section className="panel">
        <div className="panel-head">
          <h2>Woher der Strom gerade kommt</h2>
        </div>
        <div className="empty">Noch keine Strommix-Daten geladen.</div>
      </section>
    )
  }
  const mix = [...(power.mix || [])]
    .filter((m) => m.gw !== null && m.gw !== undefined)
    .sort((a, b) => (b.gw || 0) - (a.gw || 0))
  const active = mix.filter((m) => (m.gw || 0) > 0.001)
  const maxGw = Math.max(...mix.map((m) => m.gw || 0), 1)

  return (
    <section className="panel">
      <div className="panel-head">
        <h2>Woher der Strom gerade kommt</h2>
        <span className="panel-meta">Stand {timeBerlin(power.timestamp_unix)} Uhr</span>
      </div>
      <div className="mix-bar" role="img" aria-label="Strommix als gestapelter Balken">
        {active.map((item) => (
          <div
            key={item.key}
            className="mix-seg"
            style={{
              width: `${Math.max(item.share_pct || 0, 0.35)}%`,
              background: MIX_COLORS[item.key] || '#94a3b8',
            }}
            title={`${item.label}: ${fmt(item.gw, 2)} GW (${fmt(item.share_pct, 1)} %)`}
          />
        ))}
      </div>
      <div className="mix-summary">
        <div>
          <span>Erzeugung</span>
          <b className="num">{fmt(power.generation_gw, 2)} GW</b>
        </div>
        <div>
          <span>Verbrauch</span>
          <b className="num">{fmt(power.load_gw, 2)} GW</b>
        </div>
        <div>
          <span>Erneuerbare</span>
          <b className="num">{fmt(power.renewable_share_gen_pct, 1)} %</b>
        </div>
      </div>
      <div className="mix-list">
        {mix.map((item) => (
          <div className="mix-row" key={item.key}>
            <span className="dot" style={{ background: MIX_COLORS[item.key] || '#94a3b8' }} />
            <span className="mix-label">{item.label}</span>
            <span className="mix-track">
              <span
                className="mix-fill"
                style={{
                  width: `${Math.max(((item.gw || 0) / maxGw) * 100, 0)}%`,
                  background: MIX_COLORS[item.key] || '#94a3b8',
                }}
              />
            </span>
            <span className="mix-value num">{fmt(item.gw, 2)} GW</span>
            <span className="mix-share num">{fmt(item.share_pct, 1)} %</span>
          </div>
        ))}
      </div>
      <p className="hint">
        Anteile an der inländischen Erzeugung. Wind erscheint als Summe aus Onshore (
        {fmt(power.wind_detail_gw?.onshore, 2)} GW) und Offshore (
        {fmt(power.wind_detail_gw?.offshore, 2)} GW).
      </p>
    </section>
  )
}
