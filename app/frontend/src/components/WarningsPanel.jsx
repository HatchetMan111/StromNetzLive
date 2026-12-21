import { useMemo, useState } from 'react'
import { AlertTriangle, ChevronDown, ChevronUp } from 'lucide-react'
import { dateTimeBerlin, timeBerlin } from '../format.js'

const LEVEL_LABELS = {
  1: 'Wetterwarnung',
  2: 'Warnung',
  3: 'Unwetterwarnung',
  4: 'Extremes Unwetter',
}

function levelClass(level) {
  if (level >= 4) return 'lvl-4'
  if (level === 3) return 'lvl-3'
  if (level === 2) return 'lvl-2'
  return 'lvl-1'
}

export default function WarningsPanel({ live }) {
  const dwd = live?.dwd
  const [filter, setFilter] = useState('all')
  const [limit, setLimit] = useState(12)

  const alerts = useMemo(() => {
    const all = dwd?.alerts || []
    if (filter === 'level2') return all.filter((a) => a.level >= 2)
    if (filter === 'severe') return all.filter((a) => a.level >= 3)
    return all
  }, [dwd, filter])

  if (!dwd) {
    return (
      <section className="panel">
        <div className="panel-head">
          <h2>Aktuelle DWD-Unwetterwarnungen</h2>
        </div>
        <div className="empty">Noch keine DWD-Warnungen geladen.</div>
      </section>
    )
  }

  const visible = alerts.slice(0, limit)
  const states = (dwd.by_state || []).slice(0, 5)

  return (
    <section className="panel">
      <div className="panel-head">
        <h2>Aktuelle DWD-Unwetterwarnungen</h2>
        <span className="panel-meta">Stand {timeBerlin(dwd.stand_unix)} Uhr</span>
      </div>
      <div className="warnings-top">
        <div className="warnings-counts">
          <span><b className="num">{dwd.total_alerts}</b> Meldungen</span>
          <span><b className="num">{dwd.warning_count ?? 0}</b> ab Stufe 2</span>
          <span><b className="num">{dwd.severe_count ?? 0}</b> ab Stufe 3</span>
        </div>
        <div className="segmented" role="group" aria-label="Warnstufe filtern">
          <button
            type="button"
            className={filter === 'all' ? 'active' : ''}
            onClick={() => {
              setFilter('all')
              setLimit(12)
            }}
          >
            Alle
          </button>
          <button
            type="button"
            className={filter === 'level2' ? 'active' : ''}
            onClick={() => {
              setFilter('level2')
              setLimit(12)
            }}
          >
            Stufe 2+
          </button>
          <button
            type="button"
            className={filter === 'severe' ? 'active' : ''}
            onClick={() => {
              setFilter('severe')
              setLimit(12)
            }}
          >
            Unwetter
          </button>
        </div>
      </div>

      {states.length > 0 && (
        <div className="state-chips">
          {states.map((s) => (
            <span key={s.code} className={`state-chip ${levelClass(s.max_level)}`}>
              {s.name}: {s.count} × max. Stufe {s.max_level}
            </span>
          ))}
        </div>
      )}

      {alerts.length === 0 ? (
        <div className="empty">
          Keine aktiven Warnungen in dieser Filterstufe. <AlertTriangle size={16} />
        </div>
      ) : (
        <>
          <div className="warning-list">
            {visible.map((a) => (
              <article className={`warning-item ${levelClass(a.level)}`} key={a.id}>
                <div className="warning-badge">
                  <span className="warning-level">Stufe {a.level}</span>
                  <span className="warning-type">{LEVEL_LABELS[a.level] || a.event}</span>
                </div>
                <div className="warning-body">
                  <div className="warning-head">
                    <b>{a.headline || a.event}</b>
                    <span className="warning-region">{a.region_name || a.state}</span>
                  </div>
                  {a.description && <p>{a.description}</p>}
                  <div className="warning-meta">
                    <span>{a.state}</span>
                    {a.start_unix && <span>ab {dateTimeBerlin(a.start_unix)}</span>}
                    {a.end_unix && <span>bis {dateTimeBerlin(a.end_unix)}</span>}
                  </div>
                </div>
              </article>
            ))}
          </div>
          {alerts.length > limit && (
            <button type="button" className="more-btn" onClick={() => setLimit((v) => v + 24)}>
              Weitere {Math.min(24, alerts.length - limit)} anzeigen <ChevronDown size={15} />
            </button>
          )}
          {limit > 12 && alerts.length > 12 && (
            <button type="button" className="more-btn" onClick={() => setLimit(12)}>
              Weniger anzeigen <ChevronUp size={15} />
            </button>
          )}
        </>
      )}
      <p className="hint">
        {dwd.copyright || '© Deutscher Wetterdienst'} · Stufen: 1 Wetterwarnung, 2 Warnung, 3
        Unwetterwarnung, 4 extremes Unwetter. Es gilt die amtliche DWD-Warnung.
      </p>
    </section>
  )
}
