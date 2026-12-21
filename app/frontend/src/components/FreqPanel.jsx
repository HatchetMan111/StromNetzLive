import { useEffect, useRef, useState } from 'react'
import { Volume2, VolumeX } from 'lucide-react'
import { Sparkline } from './Charts.jsx'
import { fmt, signed, timeSecondsBerlin } from '../format.js'

export default function FreqPanel({ freqData, freqFallback }) {
  const freq = freqData?.freq || freqFallback || null
  const stale = (freqData?.stale ?? true) || !freq
  const [toneOn, setToneOn] = useState(false)
  const audioRef = useRef({ ctx: null, osc: null, gain: null })

  const toneFrequency = () => {
    const delta = Number(freq?.delta_mhz ?? 0)
    return Math.min(440, Math.max(180, 220 + delta * 2.4))
  }

  useEffect(() => {
    if (!toneOn) return undefined
    const AudioCtx = window.AudioContext || window.webkitAudioContext
    if (!AudioCtx) {
      setToneOn(false)
      return undefined
    }
    const ctx = new AudioCtx()
    const osc = ctx.createOscillator()
    const gain = ctx.createGain()
    osc.type = 'sine'
    osc.frequency.value = toneFrequency()
    gain.gain.value = 0.025
    osc.connect(gain)
    gain.connect(ctx.destination)
    osc.start()
    audioRef.current = { ctx, osc, gain }
    return () => {
      try {
        osc.stop()
      } catch {
        /* bereits gestoppt */
      }
      try {
        ctx.close()
      } catch {
        /* bereits geschlossen */
      }
      audioRef.current = { ctx: null, osc: null, gain: null }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [toneOn])

  useEffect(() => {
    const { osc, ctx } = audioRef.current
    if (!toneOn || !osc || !ctx) return
    osc.frequency.setTargetAtTime(toneFrequency(), ctx.currentTime, 0.15)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [freq?.delta_mhz, toneOn])

  if (!freq) {
    return (
      <section className="panel">
        <div className="panel-head">
          <h2>Netzfrequenz</h2>
        </div>
        <div className="empty">Noch keine Frequenzdaten geladen.</div>
      </section>
    )
  }

  const history = freq.history || []
  const values = history.map((p) => p.hz)
  const min = values.length ? Math.min(...values) : null
  const max = values.length ? Math.max(...values) : null
  const avg = values.length ? values.reduce((a, b) => a + b, 0) / values.length : null
  const color = stale ? '#94a3b8' : freq.in_deadband ? '#3ddc97' : '#fbbf24'

  return (
    <section className="panel">
      <div className="panel-head">
        <h2>Netzfrequenz</h2>
        <span className="panel-meta">Live · 30 s</span>
      </div>
      <div className="freq-main">
        <div className="freq-value">
          <span className="num">{fmt(freq.hz, 3)}</span>
          <small>Hz</small>
        </div>
        <div className={`freq-delta ${freq.in_deadband ? 'good' : 'warn'}`}>
          {signed(freq.delta_mhz, 1)} mHz
        </div>
      </div>
      <div className="freq-sub">
        <span className={`pill ${stale ? 'pill-stale' : freq.in_deadband ? 'pill-ok' : 'pill-warn'}`}>
          {stale ? 'veraltet' : freq.in_deadband ? 'im Totband ±10 mHz' : 'außerhalb Totband'}
        </span>
        <span>Messung {timeSecondsBerlin(freq.ts)} · Sollwert 50,000 Hz</span>
      </div>
      <div className="freq-chart">
        <Sparkline values={values} color={color} baseline={50} height={72} />
      </div>
      <div className="freq-stats">
        <span>Min <b className="num">{fmt(min, 3)}</b> Hz</span>
        <span>Ø <b className="num">{fmt(avg, 3)}</b> Hz</span>
        <span>Max <b className="num">{fmt(max, 3)}</b> Hz</span>
        <button
          type="button"
          className={`tone-btn ${toneOn ? 'is-on' : ''}`}
          onClick={() => setToneOn((v) => !v)}
          aria-pressed={toneOn}
          title="Hörbarer Ton aus der Netzfrequenz (WebAudio, kein Audio vom Server)"
        >
          {toneOn ? <Volume2 size={14} /> : <VolumeX size={14} />}
          {toneOn ? 'Ton an' : 'Ton aus'}
        </button>
      </div>
      <p className="hint">
        30-Minuten-Verlauf, 3-Sekunden-Auflösung. Totband ±10 mHz um 50,000 Hz; die Frequenz ist ein
        Indikator für Angebot und Nachfrage im europäischen Verbundnetz.
      </p>
    </section>
  )
}
