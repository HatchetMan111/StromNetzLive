import { ArrowDownLeft, ArrowUpRight, Minus } from 'lucide-react'
import { fmt, signed, timeBerlin } from '../format.js'

export default function FlowsPanel({ live }) {
  const flows = live?.flows
  if (!flows) {
    return (
      <section className="panel">
        <div className="panel-head">
          <h2>Nachbarländer</h2>
        </div>
        <div className="empty">Noch keine Flussdaten geladen.</div>
      </section>
    )
  }
  const neighbors = flows.neighbors || []
  const maxAbs = Math.max(...neighbors.map((n) => Math.abs(n.gw || 0)), 1)
  return (
    <section className="panel">
      <div className="panel-head">
        <h2>Nachbarländer</h2>
        <span className="panel-meta">Stand {timeBerlin(flows.timestamp_unix)} Uhr · 15 min</span>
      </div>
      <div className="flow-summary">
        <div className="flow-card flow-import">
          <span>Import</span>
          <b className="num">{fmt(flows.import_gw, 2)} GW</b>
        </div>
        <div className="flow-card flow-export">
          <span>Export</span>
          <b className="num">{fmt(flows.export_gw, 2)} GW</b>
        </div>
        <div className="flow-card flow-net">
          <span>Netto {flows.net_gw >= 0 ? 'Import' : 'Export'}</span>
          <b className="num">{signed(flows.net_gw, 2)} GW</b>
        </div>
      </div>
      <div className="flows-table" role="table" aria-label="Stromaustausch mit Nachbarländern">
        {neighbors.map((n) => {
          const isImport = n.gw > 0
          const isExport = n.gw < 0
          const width = Math.abs(n.gw) / maxAbs * 50
          return (
            <div className="flow-row" role="row" key={n.key}>
              <span className="flow-name" role="cell">
                {isImport ? (
                  <ArrowDownLeft size={14} className="flow-icon import" />
                ) : isExport ? (
                  <ArrowUpRight size={14} className="flow-icon export" />
                ) : (
                  <Minus size={14} className="flow-icon" />
                )}
                {n.name}
              </span>
              <span className="flow-track" role="cell" aria-hidden="true">
                <span className="flow-zero" />
                <span
                  className={`flow-bar ${isImport ? 'import' : 'export'}`}
                  style={{
                    width: `${width}%`,
                    left: isImport ? '50%' : `${50 - width}%`,
                  }}
                />
              </span>
              <span className={`flow-value num ${isImport ? 'import' : isExport ? 'export' : ''}`} role="cell">
                {signed(n.gw, 2)} GW
              </span>
            </div>
          )
        })}
      </div>
      <p className="hint">
        Positiv = Import nach Deutschland, negativ = Export. Physische Grenzflüsse aus
        Energy-Charts cbpf (CC BY 4.0); der Netto-Wert kann vom Handelssaldo abweichen.
      </p>
    </section>
  )
}
