import { useEffect, useMemo, useRef, useState } from 'react'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import { Layers, RotateCcw, Wind, Zap } from 'lucide-react'
import { api } from '../api.js'
import { fmt, PLANT_COLORS, PLANT_LAYERS, PLANT_TYPE_LABELS } from '../format.js'
import { createMapAnimator } from '../mapAnimation.js'

const WARNING_COLORS = { 1: '#facc15', 2: '#fb923c', 3: '#ef4444', 4: '#b91c1c' }

function plantRadius(capacity) {
  if (!capacity) return 3
  return Math.min(14, Math.max(3, 2.5 + Math.sqrt(capacity) * 0.32))
}

function escapeHtml(value) {
  return String(value ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
}

function prefersReducedMotion() {
  return (
    typeof window !== 'undefined' &&
    window.matchMedia &&
    window.matchMedia('(prefers-reduced-motion: reduce)').matches
  )
}

export default function MapPanel({ live, plantsData, focus }) {
  const containerRef = useRef(null)
  const mapRef = useRef(null)
  const animatorRef = useRef(null)
  const groupsRef = useRef({})
  const warningsGroupRef = useRef(null)
  const animStateRef = useRef({})
  const [assets, setAssets] = useState({ map: null, centroids: null })
  const [assetError, setAssetError] = useState('')
  const [tilesFailed, setTilesFailed] = useState(false)
  const [toggles, setToggles] = useState(() => {
    const reduce = prefersReducedMotion()
    return {
      wind: true,
      solar: true,
      storage: true,
      conventional: true,
      warnings: true,
      flowFx: !reduce,
      windFx: !reduce,
    }
  })

  useEffect(() => {
    let cancelled = false
    Promise.all([api.assets.map(), api.assets.centroids()])
      .then(([map, centroids]) => {
        if (cancelled) return
        setAssets({ map, centroids })
        setAssetError('')
      })
      .catch((error) => {
        if (!cancelled) setAssetError(error.message || 'Kartenassets nicht erreichbar')
      })
    return () => {
      cancelled = true
    }
  }, [])

  const counts = useMemo(() => {
    const result = { wind: 0, solar: 0, storage: 0, conventional: 0 }
    for (const plant of plantsData?.plants || []) {
      if (result[plant.layer] !== undefined) result[plant.layer] += 1
    }
    result.warnings = live?.dwd?.by_state?.length || 0
    return result
  }, [plantsData, live])

  // Animationsdaten aktuell halten (ohne die Karte neu aufzubauen).
  useEffect(() => {
    const windPlant = plantsData?.plants || []
    animStateRef.current = {
      flows: live?.flows || null,
      weather: live?.weather || null,
      plants: windPlant,
      toggles,
      windFactor: live?.fleet?.factors_pct?.wind_onshore ?? 35,
    }
  }, [live, plantsData, toggles])

  useEffect(() => {
    if (!assets.map || !assets.centroids || !plantsData || !containerRef.current || mapRef.current) return undefined
    const map = L.map(containerRef.current, {
      center: [51.1, 10.4],
      zoom: 6,
      minZoom: 5,
      maxZoom: 12,
      zoomControl: false,
      attributionControl: true,
    })
    mapRef.current = map
    L.control.zoom({ position: 'bottomright' }).addTo(map)

    const tiles = L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 18,
      attribution:
        '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">OpenStreetMap</a>-Mitwirkende',
    })
    tiles.on('tileerror', () => setTilesFailed(true))
    tiles.addTo(map)

    const outline = L.geoJSON(assets.map, {
      style: {
        color: '#7dd3fc',
        weight: 1,
        opacity: 0.55,
        fillColor: '#1d4ed8',
        fillOpacity: 0.08,
      },
      interactive: false,
    }).addTo(map)
    const bounds = outline.getBounds()
    if (bounds.isValid()) map.fitBounds(bounds, { padding: [12, 12] })

    const groups = {
      wind: L.layerGroup(),
      solar: L.layerGroup(),
      storage: L.layerGroup(),
      conventional: L.layerGroup(),
      warnings: L.layerGroup(),
    }
    for (const plant of plantsData.plants || []) {
      if (typeof plant.lat !== 'number' || typeof plant.lon !== 'number') continue
      const layerKey = groups[plant.layer] ? plant.layer : 'conventional'
      const color = PLANT_COLORS[plant.type] || '#94a3b8'
      const marker = L.circleMarker([plant.lat, plant.lon], {
        radius: plant.layer === 'wind' ? Math.max(4, plantRadius(plant.capacity_mw) * 0.72) : plantRadius(plant.capacity_mw),
        color,
        weight: 1,
        opacity: 0.9,
        fillColor: color,
        fillOpacity: plant.layer === 'wind' ? 0.42 : 0.72,
      })
      const capacity = plant.capacity_mw ? `${fmt(plant.capacity_mw, 1)} MW` : 'Leistung k. A.'
      const label = PLANT_TYPE_LABELS[plant.type] || plant.type
      const place = [plant.city, plant.plz].filter(Boolean).join(' · ')
      marker.bindTooltip(
        `<b>${escapeHtml(plant.name)}</b><br/><span>${escapeHtml(label)} · ${escapeHtml(capacity)}</span>${
          place ? `<br/><span>${escapeHtml(place)}</span>` : ''
        }`,
        { direction: 'top', sticky: true, opacity: 0.96, className: 'plant-tip' },
      )
      marker.addTo(groups[layerKey])
    }
    groupsRef.current = groups
    warningsGroupRef.current = groups.warnings

    for (const [key, group] of Object.entries(groups)) {
      if (toggles[key]) group.addTo(map)
    }

    // Animations-Canvas über der Karte
    const canvas = L.DomUtil.create('canvas', 'map-anim-canvas')
    canvas.setAttribute('aria-hidden', 'true')
    map.getContainer().appendChild(canvas)
    const animator = createMapAnimator(map, canvas)
    animator.setStateGetter(() => animStateRef.current)
    animatorRef.current = animator

    const observer = new ResizeObserver(() => {
      try {
        map.invalidateSize()
        animator.resize()
      } catch {
        /* Karte bereits entfernt */
      }
    })
    observer.observe(containerRef.current)

    return () => {
      observer.disconnect()
      animator.destroy()
      animatorRef.current = null
      map.remove()
      mapRef.current = null
      groupsRef.current = {}
      warningsGroupRef.current = null
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [assets, plantsData])

  // Fokus von außen (Anlagentabelle / Bundesland-Balken)
  useEffect(() => {
    const map = mapRef.current
    const animator = animatorRef.current
    if (!focus || !map || !animator) return
    let target = null
    if (focus.type === 'plant' && focus.plant) {
      const plant = focus.plant
      if (typeof plant.lat === 'number' && typeof plant.lon === 'number') {
        target = [plant.lat, plant.lon]
      }
    } else if (focus.type === 'state' && focus.code) {
      const centroid = (assets.centroids?.states || []).find((state) => state.code === focus.code)
      if (centroid) target = [centroid.lat, centroid.lon]
    }
    if (!target) return
    map.flyTo(target, focus.type === 'plant' ? 9 : 7, { duration: 0.8 })
    animator.pulseAt(target)
  }, [focus, assets.centroids])

  useEffect(() => {
    const map = mapRef.current
    if (!map) return
    for (const key of ['wind', 'solar', 'storage', 'conventional']) {
      const group = groupsRef.current[key]
      if (!group) continue
      if (toggles[key]) {
        if (!map.hasLayer(group)) group.addTo(map)
      } else if (map.hasLayer(group)) {
        map.removeLayer(group)
      }
    }
    const warningsGroup = warningsGroupRef.current
    if (warningsGroup) {
      if (toggles.warnings) {
        if (!map.hasLayer(warningsGroup)) warningsGroup.addTo(map)
      } else if (map.hasLayer(warningsGroup)) {
        map.removeLayer(warningsGroup)
      }
    }
  }, [toggles])

  useEffect(() => {
    const warningsGroup = warningsGroupRef.current
    const map = mapRef.current
    if (!warningsGroup || !assets.centroids) return
    warningsGroup.clearLayers()
    const centroids = new Map(
      (assets.centroids.states || []).map((state) => [state.code, state]),
    )
    for (const state of live?.dwd?.by_state || []) {
      const centroid = centroids.get(state.code)
      if (!centroid) continue
      const color = WARNING_COLORS[state.max_level] || WARNING_COLORS[1]
      const marker = L.circleMarker([centroid.lat, centroid.lon], {
        radius: 8 + Math.min(4, state.max_level) * 4,
        color,
        weight: 2,
        opacity: 0.95,
        fillColor: color,
        fillOpacity: 0.14,
        dashArray: '4 4',
      })
      marker.bindTooltip(
        `<b>${escapeHtml(state.name)}</b><br/><span>${state.count} Warnung(en) · max. Stufe ${state.max_level}</span>`,
        { direction: 'top', sticky: true, opacity: 0.96, className: 'plant-tip' },
      )
      marker.addTo(warningsGroup)
    }
    if (map && toggles.warnings && !map.hasLayer(warningsGroup)) warningsGroup.addTo(map)
  }, [live, assets.centroids, toggles.warnings])

  const resetView = () => {
    const map = mapRef.current
    if (!map) return
    map.fitBounds(
      [
        [47.2, 5.8],
        [55.1, 15.1],
      ],
      { padding: [12, 12] },
    )
  }

  const toggle = (key) => setToggles((current) => ({ ...current, [key]: !current[key] }))

  return (
    <section className="panel map-panel">
      <div className="panel-head">
        <h2>Interaktive Deutschlandkarte</h2>
        <span className="panel-meta">
          {plantsData?.meta?.count ? `${fmt0(plantsData.meta.count)} Anlagen (Auswahl)` : 'Karte'}
        </span>
      </div>
      <div className="map-toolbar">
        <span className="map-toolbar-label">
          <Layers size={15} /> Ebenen
        </span>
        {PLANT_LAYERS.map((layer) => (
          <button
            key={layer.key}
            type="button"
            className={`layer-toggle ${toggles[layer.key] ? 'active' : ''}`}
            onClick={() => toggle(layer.key)}
            aria-pressed={toggles[layer.key]}
          >
            <i className="legend-dot" style={{ background: layer.color }} />
            {layer.label}
            <span className="layer-count num">{counts[layer.key]}</span>
          </button>
        ))}
        <button
          type="button"
          className={`layer-toggle ${toggles.warnings ? 'active' : ''}`}
          onClick={() => toggle('warnings')}
          aria-pressed={toggles.warnings}
        >
          <i className="legend-dot" style={{ background: WARNING_COLORS[2] }} />
          DWD-Warnungen
          <span className="layer-count num">{counts.warnings}</span>
        </button>
        <button
          type="button"
          className={`layer-toggle fx-toggle ${toggles.flowFx ? 'active' : ''}`}
          onClick={() => toggle('flowFx')}
          aria-pressed={toggles.flowFx}
          title="Animierte Stromflüsse an den Grenzen"
        >
          <Zap size={13} /> Stromfluss
        </button>
        <button
          type="button"
          className={`layer-toggle fx-toggle ${toggles.windFx ? 'active' : ''}`}
          onClick={() => toggle('windFx')}
          aria-pressed={toggles.windFx}
          title="Windfeld-Streifen und rotierende Windrotoren"
        >
          <Wind size={13} /> Windfeld
        </button>
        <button type="button" className="layer-toggle reset" onClick={resetView} title="Kartenausschnitt zurücksetzen">
          <RotateCcw size={14} /> Zurücksetzen
        </button>
      </div>
      <div className={`map-wrap ${tilesFailed ? 'tiles-failed' : ''}`}>
        <div ref={containerRef} className="map-canvas" aria-label="Deutschlandkarte mit Kraftwerken und Warnungen" />
        {!assets.map && !assetError && <div className="map-loading">Karte wird geladen …</div>}
        {assetError && <div className="map-loading error">Karte nicht verfügbar: {assetError}</div>}
        {tilesFailed && (
          <div className="map-note">
            Kartenkacheln nicht erreichbar – Umriss, Anlagen und Warnungen werden lokal angezeigt.
          </div>
        )}
      </div>
      <div className="map-legend">
        {PLANT_LAYERS.map((layer) => (
          <span key={layer.key}>
            <i className="legend-dot" style={{ background: layer.color }} /> {layer.label}
          </span>
        ))}
        <span><i className="legend-line import" /> Stromfluss Import</span>
        <span><i className="legend-line export" /> Export</span>
        <span><i className="legend-ring" /> DWD-Warnung (Stufe 1–4)</span>
        <span className="legend-muted">
          Punktgröße ∝ √Leistung · Animationen aus Live-Grenzflüssen und Windfeld (Open-Meteo) ·
          Grenzen: BKG/geoBoundaries · Anlagen: OPSD/Wikidata (Auswahl) · Kacheln: OSM
        </span>
      </div>
      <p className="hint">
        Die Karte zeigt eine Auswahl bekannter Anlagen (keine vollständige Anlagenliste); die
        Anlagengröße skaliert mit der Wurzel der Nennleistung. Die bewegten Punkte zeigen Richtung und
        Stärke des Stromaustauschs mit den Nachbarländern (grün = Import, rot = Export); Windfelder und
        Rotoren werden aus aktuellen Windmessdaten und der Windeinspeisung animiert. Auslastungen je
        Einzelanlage sind nicht öffentlich und werden bewusst nicht erfunden.
      </p>
    </section>
  )
}

function fmt0(value) {
  return Number(value || 0).toLocaleString('de-DE', { maximumFractionDigits: 0 })
}
