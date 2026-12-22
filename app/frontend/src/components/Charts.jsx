function finite(values) {
  return (values || []).map((v) => (v === null || v === undefined || Number.isNaN(Number(v)) ? null : Number(v)))
}

function extent(values) {
  const nums = values.filter((v) => v !== null)
  if (!nums.length) return null
  return [Math.min(...nums), Math.max(...nums)]
}

function xTicks(timestamps, count = 5) {
  if (!timestamps?.length) return []
  const step = Math.max(1, Math.floor((timestamps.length - 1) / (count - 1)))
  const indexes = []
  for (let i = 0; i < timestamps.length; i += step) indexes.push(i)
  if (indexes[indexes.length - 1] !== timestamps.length - 1) indexes.push(timestamps.length - 1)
  return indexes.map((i) => ({
    i,
    label: new Date(timestamps[i] * 1000).toLocaleTimeString('de-DE', {
      timeZone: 'Europe/Berlin',
      hour: '2-digit',
      minute: '2-digit',
    }),
  }))
}

export function Sparkline({ values, height = 64, color = '#3ddc97', baseline = null, showArea = true }) {
  const nums = finite(values)
  const ext = extent(nums)
  if (!ext || nums.length < 2) return <div className="chart-empty">Keine Verlaufsdaten</div>
  let [min, max] = ext
  if (baseline !== null && baseline !== undefined) {
    min = Math.min(min, baseline)
    max = Math.max(max, baseline)
  }
  if (max - min < 0.5) {
    min -= 0.5
    max += 0.5
  }
  const pad = 6
  const W = 720
  const y = (v) => pad + ((max - v) / (max - min)) * (height - 2 * pad)
  const coords = []
  nums.forEach((v, i) => {
    if (v === null) return
    const x = (i / (nums.length - 1)) * W
    coords.push([x, y(v)])
  })
  const line = coords.map(([cx, cy], i) => `${i === 0 ? 'M' : 'L'}${cx.toFixed(1)},${cy.toFixed(1)}`).join(' ')
  const area = `${line} L${coords[coords.length - 1][0].toFixed(1)},${height - pad} L${coords[0][0].toFixed(1)},${height - pad} Z`
  const baselineY = baseline !== null && baseline !== undefined ? y(baseline) : null
  return (
    <svg
      className="chart-svg"
      viewBox={`0 0 ${W} ${height}`}
      preserveAspectRatio="none"
      role="img"
      aria-label="Verlaufsdiagramm"
    >
      {showArea && <path d={area} fill={color} opacity="0.12" />}
      {baselineY !== null && (
        <line
          x1="0"
          x2={W}
          y1={baselineY}
          y2={baselineY}
          stroke="currentColor"
          strokeOpacity="0.25"
          strokeDasharray="4 4"
          vectorEffect="non-scaling-stroke"
        />
      )}
      <path
        d={line}
        fill="none"
        stroke={color}
        strokeWidth="2"
        strokeLinejoin="round"
        strokeLinecap="round"
        vectorEffect="non-scaling-stroke"
      />
    </svg>
  )
}

export function LineChart({
  timestamps,
  lines,
  height = 230,
  unit = '',
  digits = 1,
  zeroLine = false,
  valueScale = 1,
  valueSuffix = '',
}) {
  const W = 720
  const left = 44
  const right = 10
  const top = 12
  const bottom = height - 24
  const all = []
  const normalized = lines.map((line) => {
    const vals = finite(line.values).map((v) => (v === null ? null : v * valueScale))
    vals.forEach((v) => {
      if (v !== null) all.push(v)
    })
    return { ...line, vals }
  })
  if (!all.length) return <div className="chart-empty">Keine Daten für dieses Diagramm</div>
  let min = Math.min(...all)
  let max = Math.max(...all)
  if (zeroLine) {
    min = Math.min(0, min)
    max = Math.max(0, max)
  }
  if (max - min < 1e-6) {
    max += 1
    min -= 1
  }
  const range = max - min
  const padRange = range * 0.08
  if (!zeroLine) {
    min -= padRange
    max += padRange
  } else {
    max += range * 0.05
    if (min < 0) min -= range * 0.05
  }
  const x = (i, n) => left + (n <= 1 ? 0 : (i / (n - 1)) * (W - left - right))
  const y = (v) => top + ((max - v) / (max - min)) * (bottom - top)
  const grid = [0, 0.5, 1].map((t) => {
    const value = max - t * (max - min)
    return { value, y: y(value) }
  })
  const n = timestamps?.length || 0
  const ticks = xTicks(timestamps, 5)
  const zeroY = min < 0 && max > 0 ? y(0) : null
  const fmtAxis = (v) => {
    const abs = Math.abs(v)
    if (abs >= 1000) return `${(v / 1000).toLocaleString('de-DE', { maximumFractionDigits: 1 })}k`
    return v.toLocaleString('de-DE', { maximumFractionDigits: abs < 10 ? 1 : 0 })
  }
  return (
    <svg
      className="chart-svg chart-svg-tall"
      viewBox={`0 0 ${W} ${height}`}
      preserveAspectRatio="none"
      role="img"
      aria-label="Liniendiagramm"
    >
      {grid.map((g, i) => (
        <g key={i}>
          <line
            x1={left}
            x2={W - right}
            y1={g.y}
            y2={g.y}
            stroke="currentColor"
            strokeOpacity="0.12"
            vectorEffect="non-scaling-stroke"
          />
          <text x={left - 6} y={g.y + 3} textAnchor="end" className="chart-axis-text">
            {fmtAxis(g.value)}
          </text>
        </g>
      ))}
      {zeroY !== null && (
        <line
          x1={left}
          x2={W - right}
          y1={zeroY}
          y2={zeroY}
          stroke="currentColor"
          strokeOpacity="0.35"
          strokeDasharray="3 3"
          vectorEffect="non-scaling-stroke"
        />
      )}
      {normalized.map((line) => {
        let path = ''
        let started = false
        line.vals.forEach((v, i) => {
          if (v === null) {
            started = false
            return
          }
          const px = x(i, line.vals.length)
          const py = y(v)
          path += `${started ? 'L' : 'M'}${px.toFixed(1)},${py.toFixed(1)} `
          started = true
        })
        return (
          <path
            key={line.key}
            d={path.trim()}
            fill="none"
            stroke={line.color}
            strokeWidth="2"
            strokeLinejoin="round"
            strokeLinecap="round"
            vectorEffect="non-scaling-stroke"
          />
        )
      })}
      {ticks.map((tick) => (
        <text
          key={tick.i}
          x={x(tick.i, n)}
          y={height - 6}
          textAnchor={tick.i === 0 ? 'start' : tick.i === n - 1 ? 'end' : 'middle'}
          className="chart-axis-text"
        >
          {tick.label}
        </text>
      ))}
      {unit && (
        <text x={left} y={10} className="chart-axis-text" textAnchor="start">
          {unit}
        </text>
      )}
    </svg>
  )
}

export function StackedAreaChart({ timestamps, series, colors, height = 240, unit = 'GW' }) {
  const W = 720
  const left = 44
  const right = 10
  const top = 16
  const bottom = height - 24
  const n = timestamps?.length || 0
  if (!n || !series?.length) return <div className="chart-empty">Keine Verlaufsdaten</div>
  const activeSeries = series
    .map((s) => ({ ...s, vals: finite(s.values).map((v) => (v === null ? 0 : v)) }))
    .filter((s) => s.vals.some((v) => v !== 0))
  if (!activeSeries.length) return <div className="chart-empty">Keine Verlaufsdaten</div>
  const cumulative = new Array(n).fill(0)
  const layers = activeSeries.map((s) => {
    const lower = [...cumulative]
    for (let i = 0; i < n; i++) {
      const v = s.vals[i] || 0
      cumulative[i] = cumulative[i] + Math.max(0, v)
    }
    return { ...s, lower, upper: [...cumulative] }
  })
  const max = Math.max(...cumulative, 1)
  const x = (i) => left + (n <= 1 ? 0 : (i / (n - 1)) * (W - left - right))
  const y = (v) => top + ((max - v) / max) * (bottom - top)
  const ticks = xTicks(timestamps, 5)
  return (
    <svg
      className="chart-svg chart-svg-tall"
      viewBox={`0 0 ${W} ${height}`}
      preserveAspectRatio="none"
      role="img"
      aria-label="Gestapeltes Flächendiagramm"
    >
      {[0, 0.5, 1].map((t, idx) => {
        const value = max * (1 - t)
        const yy = y(value)
        return (
          <g key={idx}>
            <line
              x1={left}
              x2={W - right}
              y1={yy}
              y2={yy}
              stroke="currentColor"
              strokeOpacity="0.12"
              vectorEffect="non-scaling-stroke"
            />
            <text x={left - 6} y={yy + 3} textAnchor="end" className="chart-axis-text">
              {value.toLocaleString('de-DE', { maximumFractionDigits: 1 })}
            </text>
          </g>
        )
      })}
      {layers.map((layer) => {
        let path = ''
        for (let i = 0; i < n; i++) {
          path += `${i === 0 ? 'M' : 'L'}${x(i).toFixed(1)},${y(layer.upper[i]).toFixed(1)} `
        }
        for (let i = n - 1; i >= 0; i--) {
          path += `L${x(i).toFixed(1)},${y(layer.lower[i]).toFixed(1)} `
        }
        path += 'Z'
        return (
          <path
            key={layer.key}
            d={path}
            fill={colors[layer.key] || '#94a3b8'}
            opacity="0.82"
            stroke={colors[layer.key] || '#94a3b8'}
            strokeWidth="0.6"
            vectorEffect="non-scaling-stroke"
          >
            <title>{layer.label}</title>
          </path>
        )
      })}
      {ticks.map((tick) => (
        <text
          key={tick.i}
          x={x(tick.i)}
          y={height - 6}
          textAnchor={tick.i === 0 ? 'start' : tick.i === n - 1 ? 'end' : 'middle'}
          className="chart-axis-text"
        >
          {tick.label}
        </text>
      ))}
      <text x={left} y={11} className="chart-axis-text" textAnchor="start">
        {unit}
      </text>
    </svg>
  )
}

export function HourlyPriceBars({ hours, bestWindow, peakWindow, currentTs, height = 260 }) {
  const W = 720
  const left = 44
  const right = 10
  const signalH = 9
  const top = 28
  const bottom = height - 24
  if (!hours?.length) return <div className="chart-empty">Keine Preisdaten verfügbar</div>
  const values = hours.map((h) => Number(h.eur_mwh)).filter((v) => Number.isFinite(v))
  if (!values.length) return <div className="chart-empty">Keine Preisdaten verfügbar</div>
  const rawMin = Math.min(...values)
  const rawMax = Math.max(...values)
  let min = Math.min(rawMin, 0)
  let max = Math.max(rawMax, 0)
  if (max === min) max = min + 1
  const range = max - min
  const slotW = (W - left - right) / hours.length
  const barW = Math.max(2, slotW - 2)
  const x = (i) => left + i * slotW
  const y = (v) => top + ((max - v) / range) * (bottom - top - signalH - 4)
  const zeroY = y(0)
  const bestStart = bestWindow?.start_unix
  const bestEnd = bestWindow?.end_unix
  const peakStart = peakWindow?.start_unix
  const peakEnd = peakWindow?.end_unix
  const overlaps = (h, start, end) =>
    start != null && end != null && h.ts < end && h.ts + 3600 > start
  const signalColors = { rot: '#f87171', gelb: '#fbbf24', grün: '#3ddc97' }
  const currentHour = currentTs != null ? Math.floor(currentTs / 3600) : null
  return (
    <svg
      className="chart-svg chart-svg-tall"
      viewBox={`0 0 ${W} ${height}`}
      preserveAspectRatio="none"
      role="img"
      aria-label="Börsenpreis je Stunde mit Signalampel"
    >
      <text x={left} y={9} className="chart-axis-text" textAnchor="start">
        Signal
      </text>
      {[0, 0.5, 1].map((t, idx) => {
        const value = max - t * range
        return (
          <g key={idx}>
            <line
              x1={left}
              x2={W - right}
              y1={y(value)}
              y2={y(value)}
              stroke="currentColor"
              strokeOpacity="0.1"
              vectorEffect="non-scaling-stroke"
            />
            <text x={left - 6} y={y(value) + 3} textAnchor="end" className="chart-axis-text">
              {value.toLocaleString('de-DE', { maximumFractionDigits: 0 })}
            </text>
          </g>
        )
      })}
      <line
        x1={left}
        x2={W - right}
        y1={zeroY}
        y2={zeroY}
        stroke="currentColor"
        strokeOpacity="0.35"
        vectorEffect="non-scaling-stroke"
      />
      {hours.map((h, i) => {
        const value = Number(h.eur_mwh)
        const topY = Math.min(y(value), zeroY)
        const barH = Math.max(1.2, Math.abs(y(value) - zeroY))
        const inBest = overlaps(h, bestStart, bestEnd)
        const inPeak = overlaps(h, peakStart, peakEnd)
        const isCurrentHour = currentHour != null && Math.floor(h.ts / 3600) === currentHour
        const isPast = currentTs != null && h.ts + 3600 <= currentTs
        let fill = value < 0 ? '#f87171' : '#60a5fa'
        if (inBest) fill = '#ffd234'
        if (inPeak) fill = '#ef4444'
        if (isCurrentHour) fill = '#f8fafc'
        const signalColor = signalColors[h.signal_color] || '#334155'
        return (
          <g key={h.ts}>
            <rect
              x={x(i) + 1}
              y={15}
              width={Math.max(1.5, barW)}
              height={signalH}
              rx="1.5"
              fill={signalColor}
              opacity={h.signal_color ? 0.9 : 0.35}
            >
              <title>{`Signal: ${h.signal_color || 'keine Daten'}`}</title>
            </rect>
            <rect
              x={x(i) + 1}
              y={topY}
              width={barW}
              height={barH}
              rx="1"
              fill={fill}
              opacity={isPast && !inBest ? 0.36 : 0.93}
            >
              <title>
                {`${h.day_label || ''} ${h.label} · ${Number(h.ct_kwh).toLocaleString('de-DE', {
                  minimumFractionDigits: 2,
                  maximumFractionDigits: 2,
                })} ct/kWh · ${Number(h.eur_mwh).toLocaleString('de-DE', {
                  maximumFractionDigits: 0,
                })} €/MWh${h.share_pct != null ? ` · EE ${h.share_pct} %` : ''}`}
              </title>
            </rect>
            {isCurrentHour && (
              <line
                x1={x(i) + 1 + barW / 2}
                x2={x(i) + 1 + barW / 2}
                y1={top}
                y2={bottom}
                stroke="#f8fafc"
                strokeWidth="1"
                strokeDasharray="3 3"
                vectorEffect="non-scaling-stroke"
              />
            )}
          </g>
        )
      })}
      {hours.map((h, i) => {
        const dt = new Date(h.ts * 1000)
        const parts = new Intl.DateTimeFormat('de-DE', {
          timeZone: 'Europe/Berlin',
          hour: '2-digit',
          hour12: false,
        }).formatToParts(dt)
        const hour = Number(parts.find((p) => p.type === 'hour')?.value ?? h.hour)
        if (hour % 6 !== 0) return null
        return (
          <text
            key={`tick-${h.ts}`}
            x={x(i) + slotW / 2}
            y={height - 8}
            textAnchor="middle"
            className="chart-axis-text"
          >
            {`${String(hour).padStart(2, '0')}:00`}
          </text>
        )
      })}
      <text x={W - right} y={9} className="chart-axis-text" textAnchor="end">
        €/MWh
      </text>
    </svg>
  )
}

export function PriceBars({ points, bestWindow, currentTs, height = 240 }) {
  const W = 720
  const left = 44
  const right = 10
  const top = 16
  const bottom = height - 24
  if (!points?.length) return <div className="chart-empty">Keine Preisdaten verfügbar</div>
  const values = points.map((p) => Number(p.eur_mwh)).filter((v) => Number.isFinite(v))
  if (!values.length) return <div className="chart-empty">Keine Preisdaten verfügbar</div>
  const rawMin = Math.min(...values)
  const rawMax = Math.max(...values)
  let min = Math.min(rawMin, 0)
  let max = Math.max(rawMax, 0)
  if (max === min) max = min + 1
  const range = max - min
  const x = (i) => left + (i / points.length) * (W - left - right)
  const y = (v) => top + ((max - v) / range) * (bottom - top)
  const zeroY = y(0)
  const barW = Math.max(1, (W - left - right) / points.length - 1.2)
  const bestStart = bestWindow?.start_unix
  const bestEnd = bestWindow?.end_unix
  const ticks = []
  points.forEach((p, i) => {
    const d = new Date(p.ts * 1000)
    const parts = new Intl.DateTimeFormat('de-DE', {
      timeZone: 'Europe/Berlin',
      hour: '2-digit',
      minute: '2-digit',
      hour12: false,
    }).formatToParts(d)
    const hour = Number(parts.find((x) => x.type === 'hour')?.value)
    const minute = Number(parts.find((x) => x.type === 'minute')?.value)
    if (minute === 0 && hour % 6 === 0) {
      ticks.push({
        i,
        label: d.toLocaleTimeString('de-DE', {
          timeZone: 'Europe/Berlin',
          hour: '2-digit',
          minute: '2-digit',
        }),
      })
    }
  })
  return (
    <svg
      className="chart-svg chart-svg-tall"
      viewBox={`0 0 ${W} ${height}`}
      preserveAspectRatio="none"
      role="img"
      aria-label="Börsenpreis als Balkendiagramm"
    >
      {[0, 0.5, 1].map((t, idx) => {
        const value = max - t * range
        return (
          <g key={idx}>
            <line
              x1={left}
              x2={W - right}
              y1={y(value)}
              y2={y(value)}
              stroke="currentColor"
              strokeOpacity="0.1"
              vectorEffect="non-scaling-stroke"
            />
            <text x={left - 6} y={y(value) + 3} textAnchor="end" className="chart-axis-text">
              {value.toLocaleString('de-DE', { maximumFractionDigits: 0 })}
            </text>
          </g>
        )
      })}
      <line
        x1={left}
        x2={W - right}
        y1={zeroY}
        y2={zeroY}
        stroke="currentColor"
        strokeOpacity="0.35"
        vectorEffect="non-scaling-stroke"
      />
      {points.map((p, i) => {
        const value = Number(p.eur_mwh)
        const topY = Math.min(y(value), zeroY)
        const barH = Math.max(1.2, Math.abs(y(value) - zeroY))
        const inBest = bestStart != null && bestEnd != null && p.ts >= bestStart && p.ts < bestEnd
        const isCurrent = currentTs != null && p.ts === currentTs
        let fill = value < 0 ? '#f87171' : '#60a5fa'
        if (inBest) fill = '#ffd234'
        if (isCurrent) fill = '#f8fafc'
        const isPast = currentTs != null && p.ts < currentTs
        return (
          <rect
            key={p.ts}
            x={x(i)}
            y={topY}
            width={barW}
            height={barH}
            rx="0.8"
            fill={fill}
            opacity={isPast && !inBest ? 0.38 : 0.92}
          >
            <title>
              {new Date(p.ts * 1000).toLocaleString('de-DE', {
                timeZone: 'Europe/Berlin',
                weekday: 'short',
                hour: '2-digit',
                minute: '2-digit',
              })}{' '}
              · {Number(p.ct_kwh).toLocaleString('de-DE', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}{' '}
              ct/kWh
            </title>
          </rect>
        )
      })}
      {ticks.map((tick) => (
        <text
          key={tick.i}
          x={x(tick.i)}
          y={height - 6}
          textAnchor="middle"
          className="chart-axis-text"
        >
          {tick.label}
        </text>
      ))}
      <text x={left} y={11} className="chart-axis-text" textAnchor="start">
        €/MWh
      </text>
    </svg>
  )
}
