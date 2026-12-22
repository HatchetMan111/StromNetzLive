import L from 'leaflet'

// Grobe Grenzpunkte (lat, lon) und Zielpunkte im Inneren Deutschlands für die
// animierten Stromfluss-Pfeile. Die Richtung folgt dem Vorzeichen des Flusses.
const FLOW_ROUTES = {
  norway: { code: 'NO', from: [54.9, 7.6], to: [52.6, 9.4] },
  denmark: { code: 'DK', from: [54.85, 9.35], to: [52.4, 9.7] },
  sweden: { code: 'SE', from: [54.5, 12.95], to: [52.2, 12.2] },
  poland: { code: 'PL', from: [52.4, 14.5], to: [52.0, 12.6] },
  czech_republic: { code: 'CZ', from: [50.62, 13.35], to: [50.2, 11.9] },
  austria: { code: 'AT', from: [47.75, 12.85], to: [48.8, 11.4] },
  switzerland: { code: 'CH', from: [47.6, 8.5], to: [48.8, 9.5] },
  france: { code: 'FR', from: [48.75, 7.95], to: [49.8, 8.9] },
  luxembourg: { code: 'LU', from: [49.72, 6.42], to: [50.2, 7.4] },
  belgium: { code: 'BE', from: [50.62, 6.15], to: [50.8, 7.1] },
  netherlands: { code: 'NL', from: [52.3, 6.95], to: [51.7, 8.2] },
}

const IMPORT_COLOR = '#3ddc97'
const EXPORT_COLOR = '#f87171'
const STREAK_COUNT = 84
const ROTOR_BLADE_SEGMENTS = 3

function hashString(text) {
  let h = 0
  for (let i = 0; i < text.length; i++) h = (h * 31 + text.charCodeAt(i)) | 0
  return h
}

function randomLoc() {
  // Zufälliger Punkt innerhalb Deutschlands (etwas eingezogen).
  const lat = 47.6 + Math.random() * 7.0
  const lon = 6.2 + Math.random() * 8.4
  return [lat, lon]
}

function bezier(p0, pc, p1, t) {
  const u = 1 - t
  return {
    x: u * u * p0.x + 2 * u * t * pc.x + t * t * p1.x,
    y: u * u * p0.y + 2 * u * t * pc.y + t * t * p1.y,
  }
}

/**
 * Zeichnet animierte Stromflüsse, Windfeld-Streifen und rotierende Windrotoren
 * auf einen Canvas über der Leaflet-Karte. Läuft nur, solange die Karte sichtbar
 * und der Tab aktiv ist.
 */
export function createMapAnimator(map, canvas) {
  const ctx = canvas.getContext('2d')
  let raf = 0
  let lastTs = 0
  let running = false
  let visible = true
  let width = 1
  let height = 1
  let dpr = 1
  let pulse = null
  const flowProgress = {}
  const rotorAngles = new Map()
  const streaks = Array.from({ length: STREAK_COUNT }, () => ({
    pos: randomLoc(),
    age: Math.random() * 4,
    life: 2.6 + Math.random() * 2.6,
  }))

  const reducedMotion =
    typeof window !== 'undefined' &&
    window.matchMedia &&
    window.matchMedia('(prefers-reduced-motion: reduce)').matches

  function resize() {
    const size = map.getSize()
    width = Math.max(1, size.x)
    height = Math.max(1, size.y)
    dpr = Math.min(2, (typeof window !== 'undefined' && window.devicePixelRatio) || 1)
    canvas.width = Math.round(width * dpr)
    canvas.height = Math.round(height * dpr)
    canvas.style.width = `${width}px`
    canvas.style.height = `${height}px`
  }

  let getState = () => null
  let observer = null

  function schedule() {
    if (!running || raf || reducedMotion) return
    if (!visible) return
    raf = requestAnimationFrame(frame)
  }

  function setRunning(next) {
    running = next
    if (running) schedule()
  }

  function buildStationCache(stations, zoom) {
    const zoomScale = Math.max(0.45, Math.min(2.4, Math.pow(1.22, zoom - 6)))
    return stations.map((station) => {
      const pt = map.latLngToContainerPoint([station.lat, station.lon])
      const rad = ((station.wind_dir || 0) * Math.PI) / 180
      const kmh = station.wind_kmh || 0
      const speed = Math.max(6, Math.min(72, kmh)) * 0.82 * zoomScale
      return {
        x: pt.x,
        y: pt.y,
        // Meteorologische Richtung = woher der Wind kommt → Vektor in Bewegungsrichtung
        vx: -Math.sin(rad) * speed,
        vy: Math.cos(rad) * speed,
        kmh,
      }
    })
  }

  function stationField(stations, px, py) {
    let vx = 0
    let vy = 0
    let kmh = 0
    let weightSum = 0
    for (const station of stations) {
      const dx = station.x - px
      const dy = station.y - py
      const dist2 = dx * dx + dy * dy
      const weight = 1 / (dist2 + 900)
      vx += station.vx * weight
      vy += station.vy * weight
      kmh += station.kmh * weight
      weightSum += weight
    }
    if (!weightSum) return { vx: 0, vy: 0, kmh: 0 }
    return { vx: vx / weightSum, vy: vy / weightSum, kmh: kmh / weightSum }
  }

  function drawFlows(state, dt) {
    const flows = state.flows
    if (!flows || !Array.isArray(flows.neighbors)) return
    for (const neighbor of flows.neighbors) {
      const route = FLOW_ROUTES[neighbor.key]
      if (!route) continue
      const gw = Number(neighbor.gw) || 0
      const isImport = gw > 0
      const color = isImport ? IMPORT_COLOR : EXPORT_COLOR
      const startLatLng = isImport ? route.from : route.to
      const endLatLng = isImport ? route.to : route.from
      const p0 = map.latLngToContainerPoint(startLatLng)
      const p1 = map.latLngToContainerPoint(endLatLng)
      // Kontrollpunkt mit leichter Krümmung (stabil je Route)
      const dx = p1.x - p0.x
      const dy = p1.y - p0.y
      const dist = Math.hypot(dx, dy) || 1
      const sign = hashString(neighbor.key) % 2 === 0 ? 1 : -1
      const bend = dist * 0.14 * sign
      const pc = {
        x: (p0.x + p1.x) / 2 - (dy / dist) * bend,
        y: (p0.y + p1.y) / 2 + (dx / dist) * bend,
      }
      const absGw = Math.abs(gw)
      const lineWidth = Math.max(2, Math.min(8, 2 + absGw * 1.7))
      const ctxRef = ctx
      ctxRef.save()
      ctxRef.lineCap = 'round'
      // Statische Kurve
      ctxRef.beginPath()
      ctxRef.moveTo(p0.x, p0.y)
      ctxRef.quadraticCurveTo(pc.x, pc.y, p1.x, p1.y)
      ctxRef.strokeStyle = color
      ctxRef.globalAlpha = absGw < 0.05 ? 0.08 : 0.18
      ctxRef.lineWidth = lineWidth
      ctxRef.stroke()

      if (absGw >= 0.05) {
        const speed = 0.22 + 0.1 * Math.min(4, absGw)
        const current = (flowProgress[neighbor.key] || 0) + dt * speed
        flowProgress[neighbor.key] = current % 1
        for (let dotIndex = 0; dotIndex < 2; dotIndex++) {
          const t = (flowProgress[neighbor.key] + dotIndex * 0.5) % 1
          const pt = bezier(p0, pc, p1, t)
          // Glow
          ctxRef.beginPath()
          ctxRef.arc(pt.x, pt.y, 7, 0, Math.PI * 2)
          ctxRef.fillStyle = color
          ctxRef.globalAlpha = 0.3
          ctxRef.fill()
          // Kern
          ctxRef.beginPath()
          ctxRef.arc(pt.x, pt.y, 3.2, 0, Math.PI * 2)
          ctxRef.fillStyle = '#ffffff'
          ctxRef.globalAlpha = 0.95
          ctxRef.fill()
        }
        // Beschriftung am Grenzpunkt
        const label = `${route.code} ${gw > 0 ? '+' : '−'}${Math.abs(gw).toLocaleString('de-DE', {
          minimumFractionDigits: 1,
          maximumFractionDigits: 1,
        })} GW`
        ctxRef.font = '600 11px system-ui, -apple-system, Segoe UI, sans-serif'
        ctxRef.textAlign = 'center'
        ctxRef.textBaseline = 'middle'
        const labelX = route.from ? map.latLngToContainerPoint(route.from).x : p0.x
        const labelY = (route.from ? map.latLngToContainerPoint(route.from).y : p0.y) - 10
        if (labelX > -70 && labelX < width + 70 && labelY > -20 && labelY < height + 20) {
          const metrics = ctxRef.measureText(label)
          const boxW = metrics.width + 10
          ctxRef.globalAlpha = 0.72
          ctxRef.fillStyle = '#0b0f14'
          ctxRef.beginPath()
          ctxRef.roundRect(labelX - boxW / 2, labelY - 8, boxW, 16, 4)
          ctxRef.fill()
          ctxRef.globalAlpha = 1
          ctxRef.fillStyle = color
          ctxRef.fillText(label, labelX, labelY + 0.5)
        }
      }
      ctxRef.restore()
    }
  }

  function drawWindStreaks(state, dt, stationCache) {
    if (!stationCache?.length) return
    ctx.save()
    ctx.lineCap = 'round'
    for (const streak of streaks) {
      streak.age += dt
      if (streak.age > streak.life) {
        streak.pos = randomLoc()
        streak.age = 0
        streak.life = 2.6 + Math.random() * 2.6
        continue
      }
      const p = map.latLngToContainerPoint(streak.pos)
      const field = stationField(stationCache, p.x, p.y)
      if (!field.vx && !field.vy) continue
      const nextPoint = L.point(p.x + field.vx * dt, p.y + field.vy * dt)
      const nextLatLng = map.containerPointToLatLng(nextPoint)
      streak.pos = [nextLatLng.lat, nextLatLng.lng]
      const progress = streak.age / streak.life
      const alpha = Math.sin(Math.PI * progress) * 0.62
      if (alpha <= 0.02) continue
      const speed = Math.hypot(field.vx, field.vy)
      const tailLen = Math.max(7, Math.min(46, speed * 0.42))
      const tailX = p.x - (field.vx / (speed || 1)) * tailLen
      const tailY = p.y - (field.vy / (speed || 1)) * tailLen
      ctx.beginPath()
      ctx.moveTo(tailX, tailY)
      ctx.lineTo(p.x, p.y)
      ctx.strokeStyle = 'rgb(125, 211, 252)'
      ctx.globalAlpha = alpha
      ctx.lineWidth = 1.25 + Math.min(1.2, (field.kmh || 0) / 45)
      ctx.stroke()
    }
    ctx.restore()
  }

  function drawRotors(state, dt, stationCache) {
    const plants = state.plants
    if (!plants?.length) return
    const zoom = map.getZoom()
    const zoomScale = Math.max(0.75, Math.min(1.7, Math.pow(1.16, zoom - 6)))
    const windLayerOn = state.toggles?.wind !== false
    if (!windLayerOn) return
    ctx.save()
    for (const plant of plants) {
      if (plant.layer !== 'wind') continue
      if (typeof plant.lat !== 'number' || typeof plant.lon !== 'number') continue
      const p = map.latLngToContainerPoint([plant.lat, plant.lon])
      if (p.x < -20 || p.x > width + 20 || p.y < -20 || p.y > height + 20) continue
      let windKmh = 12
      if (stationCache?.length) {
        const field = stationField(stationCache, p.x, p.y)
        windKmh = field.kmh || 0
      }
      const key = plant.id || `${plant.lat},${plant.lon}`
      const capacity = Number(plant.capacity_mw) || 100
      const rotorR = Math.max(5, Math.min(13, (4 + Math.sqrt(capacity) * 0.16) * zoomScale))
      const loadFactor = Math.max(0.12, Math.min(0.95, (state.windFactor ?? 0.35) / 100))
      const omega =
        Math.PI * 2 * (0.1 + (Math.min(90, windKmh) / 60) * 0.3) * (0.35 + 0.65 * loadFactor)
      const angle = (rotorAngles.get(key) || 0) + dt * omega
      rotorAngles.set(key, angle)
      const color = plant.type === 'wind_offshore' ? '#22d3ee' : '#34d399'
      ctx.save()
      ctx.translate(p.x, p.y)
      ctx.globalAlpha = 0.88
      ctx.strokeStyle = color
      ctx.lineWidth = Math.max(1.1, rotorR * 0.15)
      ctx.lineCap = 'round'
      ctx.beginPath()
      for (let b = 0; b < ROTOR_BLADE_SEGMENTS; b++) {
        const a = angle + (b * Math.PI * 2) / ROTOR_BLADE_SEGMENTS
        ctx.moveTo(0, 0)
        ctx.lineTo(Math.cos(a) * rotorR, Math.sin(a) * rotorR)
      }
      ctx.stroke()
      ctx.beginPath()
      ctx.arc(0, 0, Math.max(1.4, rotorR * 0.18), 0, Math.PI * 2)
      ctx.fillStyle = '#0b0f14'
      ctx.fill()
      ctx.strokeStyle = color
      ctx.lineWidth = 1
      ctx.stroke()
      ctx.restore()
    }
    ctx.restore()
  }

  function drawPulse() {
    if (!pulse) return
    const age = (performance.now() - pulse.started) / 1000
    const p = map.latLngToContainerPoint(pulse.latlng)
    if (p.x < -40 || p.x > width + 40 || p.y < -40 || p.y > height + 40) return
    ctx.save()
    ctx.strokeStyle = '#ffd234'
    ctx.lineWidth = 2
    for (let ring = 0; ring < 2; ring++) {
      const t = ((age * 0.55 + ring * 0.5) % 1 + 1) % 1
      const radius = 10 + t * 22
      ctx.globalAlpha = (1 - t) * 0.85
      ctx.beginPath()
      ctx.arc(p.x, p.y, radius, 0, Math.PI * 2)
      ctx.stroke()
    }
    ctx.globalAlpha = 0.95
    ctx.fillStyle = '#ffd234'
    ctx.beginPath()
    ctx.arc(p.x, p.y, 3.2, 0, Math.PI * 2)
    ctx.fill()
    ctx.restore()
  }

  function frame(ts) {
    raf = 0
    if (!running || reducedMotion) return
    if (!visible) return
    const dt = Math.min(0.05, lastTs ? (ts - lastTs) / 1000 : 0.016)
    lastTs = ts
    const state = getState()
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
    ctx.clearRect(0, 0, width, height)
    if (state) {
      try {
        if (state.toggles?.flowFx !== false) drawFlows(state, dt)
        if (state.toggles?.windFx !== false) {
          const stations = state.weather?.stations
          const stationCache = stations?.length ? buildStationCache(stations, map.getZoom()) : null
          drawWindStreaks(state, dt, stationCache)
          drawRotors(state, dt, stationCache)
        }
        drawPulse()
      } catch (error) {
        if (!window.__slAnimError) {
          window.__slAnimError = String(error?.stack || error)
          console.error('StromnetzLive Kartenanimation:', error)
        }
      }
    }
    schedule()
  }

  observer = typeof IntersectionObserver !== 'undefined' && canvas.parentElement
    ? new IntersectionObserver(
        (entries) => {
          visible = entries.some((entry) => entry.isIntersecting)
          if (visible) schedule()
        },
        { threshold: 0.05 },
      )
    : null
  if (observer) observer.observe(canvas.parentElement)

  const onVisibility = () => {
    if (!document.hidden) {
      map.invalidateSize()
      lastTs = 0
      schedule()
    }
  }
  document.addEventListener('visibilitychange', onVisibility)
  map.on('resize', resize)
  resize()
  setRunning(true)

  return {
    setStateGetter(fn) {
      getState = fn
    },
    pulseAt(latlng) {
      pulse = { latlng: L.latLng(latlng), started: performance.now() }
    },
    resize() {
      resize()
    },
    destroy() {
      running = false
      if (raf) cancelAnimationFrame(raf)
      raf = 0
      observer?.disconnect()
      document.removeEventListener('visibilitychange', onVisibility)
      map.off('resize', resize)
      canvas.remove()
    },
  }
}
