import { useMemo, useState } from 'react'
import { MapPin } from 'lucide-react'
import { fmt, fmt0, PLANT_COLORS, PLANT_TYPE_LABELS } from '../format.js'

const BANDS = [
  { key: 'alle', label: 'Alle' },
  { key: '100', label: '≥ 100 MW' },
  { key: '10-100', label: '10–100 MW' },
  { key: 'unter10', label: '< 10 MW' },
]

const TYPE_FILTERS = [
  { key: 'alle', label: 'Alle Typen', types: null },
  { key: 'wind_onshore', label: 'Wind an Land', types: ['wind_onshore'] },
  { key: 'wind_offshore', label: 'Wind auf See', types: ['wind_offshore'] },
  { key: 'solar', label: 'Solar', types: ['solar'] },
  { key: 'speicher', label: 'Speicher', types: ['pumpspeicher', 'batterie'] },
  { key: 'gas', label: 'Gas', types: ['gas'] },
  { key: 'kohle', label: 'Kohle', types: ['braunkohle', 'steinkohle'] },
  { key: 'wasser', label: 'Wasser', types: ['wasser'] },
  { key: 'biomasse', label: 'Biomasse', types: ['biomasse'] },
  { key: 'muell', label: 'Abfall', types: ['muell'] },
  { key: 'oel', label: 'Öl', types: ['oel'] },
  { key: 'sonstige', label: 'Sonstige', types: ['sonstige', 'atom'] },
]

export default function PlantsPanel({ live, plantsData, onLocate }) {
  const [band, setBand] = useState('alle')
  const [typeFilter, setTypeFilter] = useState('alle')
  const [sort, setSort] = useState('capacity')
  const [limit, setLimit] = useState(50)
  const [query, setQuery] = useState('')

  const plants = plantsData?.plants || []
  const factors = live?.fleet?.factors_pct || {}

  const filtered = useMemo(() => {
    const types = TYPE_FILTERS.find((t) => t.key === typeFilter)?.types
    const q = query.trim().toLowerCase()
    const list = plants.filter((plant) => {
      const cap = Number(plant.capacity_mw) || 0
      if (band === '100' && cap < 100) return false
      if (band === '10-100' && (cap < 10 || cap >= 100)) return false
      if (band === 'unter10' && (cap <= 0 || cap >= 10)) return false
      if (types && !types.includes(plant.type)) return false
      if (q) {
        const haystack = `${plant.name} ${plant.city || ''} ${plant.plz || ''} ${plant.operator || ''} ${plant.state || ''}`.toLowerCase()
        if (!haystack.includes(q)) return false
      }
      return true
    })
    const factorFor = (plant) => {
      const value = factors[plant.type]
      return typeof value === 'number' ? value : 0
    }
    list.sort((a, b) => {
      if (sort === 'name') return String(a.name).localeCompare(String(b.name), 'de')
      if (sort === 'now') {
        const diff = (Number(b.capacity_mw) || 0) * factorFor(b) - (Number(a.capacity_mw) || 0) * factorFor(a)
        if (Math.abs(diff) > 0.01) return diff
      }
      if (sort === 'type') {
        const typeDiff = String(a.type).localeCompare(String(b.type), 'de')
        if (typeDiff) return typeDiff
      }
      return (Number(b.capacity_mw) || 0) - (Number(a.capacity_mw) || 0)
    })
    return list
  }, [plants, band, typeFilter, sort, query, factors])

  const changeFilter = (setter, value) => {
    setter(value)
    setLimit(50)
  }

  const shown = filtered.slice(0, limit)
  const totalWithCapacity = plants.filter((p) => Number(p.capacity_mw) > 0).length
  const fleetMeta = live?.fleet?.meta || {}

  return (
    <section className="panel plants-panel">
      <div className="panel-head">
        <h2>Großanlagen in Deutschland</h2>
        <span className="panel-meta">
          {fmt0(filtered.length)} von {fmt0(plants.length)} Anlagen (Auswahl) · Stand {fleetMeta.stand || '2026'}
        </span>
      </div>
      <div className="plants-toolbar">
        <div className="filter-row">
          <span className="filter-label">Leistung</span>
          {BANDS.map((entry) => (
            <button
              key={entry.key}
              type="button"
              className={`layer-toggle ${band === entry.key ? 'active' : ''}`}
              onClick={() => changeFilter(setBand, entry.key)}
              aria-pressed={band === entry.key}
            >
              {entry.label}
            </button>
          ))}
        </div>
        <div className="filter-row">
          <span className="filter-label">Typ</span>
          <div className="filter-scroll">
            {TYPE_FILTERS.map((entry) => (
              <button
                key={entry.key}
                type="button"
                className={`layer-toggle ${typeFilter === entry.key ? 'active' : ''}`}
                onClick={() => changeFilter(setTypeFilter, entry.key)}
                aria-pressed={typeFilter === entry.key}
              >
                {entry.label}
              </button>
            ))}
          </div>
        </div>
        <div className="filter-row plants-tools">
          <input
            type="search"
            className="search-input"
            placeholder="Name, Ort, PLZ, Betreiber …"
            value={query}
            onChange={(event) => changeFilter(setQuery, event.target.value)}
            aria-label="Anlagen durchsuchen"
          />
          <label className="sort-select">
            <span>Sortierung</span>
            <select value={sort} onChange={(event) => setSort(event.target.value)}>
              <option value="capacity">Kapazität</option>
              <option value="now">MW jetzt (Schätzung)</option>
              <option value="name">Name</option>
              <option value="type">Typ</option>
            </select>
          </label>
        </div>
      </div>

      <div className="plants-table-wrap">
        <table className="data-table plants-table">
          <thead>
            <tr>
              <th>Anlage / Ort</th>
              <th>Typ</th>
              <th className="num">Auslastung (Flottenschätzung)</th>
              <th className="num">MW jetzt</th>
              <th className="num">Kapazität</th>
              <th>Regelzone / Bundesland</th>
              <th aria-label="Karte" />
            </tr>
          </thead>
          <tbody>
            {shown.map((plant) => {
              const factor = factors[plant.type]
              const factorPct = typeof factor === 'number' ? factor : null
              const cap = Number(plant.capacity_mw) || 0
              const mwNow = factorPct != null && cap > 0 ? (cap * factorPct) / 100 : null
              const typeLabel = PLANT_TYPE_LABELS[plant.type] || plant.type
              const place = [plant.city, plant.plz].filter(Boolean).join(' · ')
              return (
                <tr
                  key={plant.id}
                  tabIndex={0}
                  onClick={() => onLocate?.(plant)}
                  onKeyDown={(event) => {
                    if (event.key === 'Enter' || event.key === ' ') {
                      event.preventDefault()
                      onLocate?.(plant)
                    }
                  }}
                  title="Auf Karte anzeigen"
                >
                  <td>
                    <b>{plant.name}</b>
                    {place && <span className="cell-sub">{place}</span>}
                    {plant.operator && <span className="cell-sub">{plant.operator}</span>}
                  </td>
                  <td>
                    <span className="type-cell">
                      <i className="legend-dot" style={{ background: PLANT_COLORS[plant.type] || '#94a3b8' }} />
                      {typeLabel}
                    </span>
                  </td>
                  <td className="num">
                    {factorPct != null ? (
                      <span className="util-cell">
                        <b>{fmt(factorPct, 1)} %</b>
                        <span className="util-bar"><i style={{ width: `${Math.min(100, factorPct)}%` }} /></span>
                      </span>
                    ) : (
                      '–'
                    )}
                  </td>
                  <td className="num">{mwNow != null ? `${fmt(mwNow, 1)} MW` : '–'}</td>
                  <td className="num">{cap > 0 ? `${fmt(cap, 1)} MW` : 'k. A.'}</td>
                  <td>
                    <span>{plant.tso || '–'}</span>
                    {plant.state && <span className="cell-sub">{plant.state}</span>}
                  </td>
                  <td className="locate-cell">
                    <MapPin size={15} />
                  </td>
                </tr>
              )
            })}
            {!shown.length && (
              <tr>
                <td colSpan={7} className="empty-cell">Keine Anlagen für diese Filter gefunden.</td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      <div className="plants-footer">
        <span className="num">
          {shown.length} von {fmt0(filtered.length)} gefilterten Anlagen angezeigt · {fmt0(totalWithCapacity)} mit Leistungsangabe
        </span>
        <div className="plants-footer-buttons">
          {limit < filtered.length && (
            <button type="button" className="btn-soft" onClick={() => setLimit((value) => value + 50)}>
              50 weitere
            </button>
          )}
          {limit < filtered.length && (
            <button type="button" className="btn-soft" onClick={() => setLimit(filtered.length)}>
              Alle laden
            </button>
          )}
          {limit > 50 && (
            <button type="button" className="btn-soft" onClick={() => setLimit(50)}>
              Auf 50 zurücksetzen
            </button>
          )}
        </div>
      </div>
      <p className="hint">
        Auswahl bekannter Anlagen (OPSD-Konventionelle Daten Stand 2020 &amp; Wikidata, keine vollständige
        MaStR-Liste). „MW jetzt“ und „Auslastung“ sind eine <b>Flottenschätzung</b>: aktuelle Erzeugung
        je Technologie aus Energy-Charts geteilt durch installierte Leistung ({fleetMeta.source || 'Energy-Charts installed_power'})
        – keine Einzelanlagenmessung. Regelzone grob nach Bundesland zugeordnet. Zeile anklicken zeigt die
        Anlage auf der Karte.
      </p>
    </section>
  )
}
