import { useCallback, useEffect, useState } from 'react'
import { Moon, RefreshCw, Sun, Zap } from 'lucide-react'
import { api } from './api.js'
import { clockBerlin, timeSecondsBerlin } from './format.js'
import KpiStrip from './components/KpiStrip.jsx'
import MapPanel from './components/MapPanel.jsx'
import MixPanel from './components/MixPanel.jsx'
import FreqPanel from './components/FreqPanel.jsx'
import PlannerPanel from './components/PlannerPanel.jsx'
import FlowsPanel from './components/FlowsPanel.jsx'
import WarningsPanel from './components/WarningsPanel.jsx'
import ChartsPanel from './components/ChartsPanel.jsx'
import Footer from './components/Footer.jsx'

function initialTheme() {
  return document.documentElement.dataset.theme === 'hell' ? 'hell' : 'dark'
}

function applyTheme(theme) {
  document.documentElement.dataset.theme = theme
  try {
    localStorage.setItem('sl-theme', theme)
  } catch {
    /* localStorage kann blockiert sein */
  }
  const meta = document.querySelector('meta[name="theme-color"]')
  if (meta) meta.setAttribute('content', theme === 'hell' ? '#f1f4f8' : '#0b0f14')
}

export default function App() {
  const [live, setLive] = useState(null)
  const [freqData, setFreqData] = useState(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const [theme, setTheme] = useState(initialTheme)
  const [now, setNow] = useState(() => new Date())

  const loadLive = useCallback(async () => {
    try {
      const data = await api.live()
      setLive(data)
      setError('')
    } catch (err) {
      setError(err.message || 'Backend nicht erreichbar')
    } finally {
      setLoading(false)
    }
  }, [])

  const loadFreq = useCallback(async () => {
    try {
      const data = await api.freq()
      setFreqData(data)
    } catch {
      /* /api/live liefert ebenfalls einen Frequenzwert */
    }
  }, [])

  useEffect(() => {
    loadLive()
    loadFreq()
    const liveTimer = window.setInterval(loadLive, 60000)
    const freqTimer = window.setInterval(loadFreq, 10000)
    const clockTimer = window.setInterval(() => setNow(new Date()), 1000)
    return () => {
      window.clearInterval(liveTimer)
      window.clearInterval(freqTimer)
      window.clearInterval(clockTimer)
    }
  }, [loadLive, loadFreq])

  useEffect(() => {
    applyTheme(theme)
  }, [theme])

  const isStale = live?.stale || error
  const badgeClass = !live?.ready ? 'loading' : isStale ? 'stale' : 'live'
  const badgeLabel = !live?.ready ? 'LÄDT' : isStale ? 'VERALTET' : 'LIVE'
  const freqForPanel = freqData?.freq || live?.freq
  const updatedTs = live?.updated_unix

  return (
    <div className="app">
      <header className="topbar">
        <div className="topbar-in">
          <div className="brand">
            <span className="brand-mark" aria-hidden="true">
              <Zap size={22} strokeWidth={2.4} />
            </span>
            <div className="brand-text">
              <h1>
                Stromnetz Live <span className="brand-region">Deutschland</span>
              </h1>
              <span className="brand-sub">Strommix · Börsenpreis · Netzfrequenz · Warnungen</span>
            </div>
          </div>
          <div className="top-right">
            <span className={`live-badge ${badgeClass}`} title="Status der Live-Daten">
              <i /> {badgeLabel}
            </span>
            <span className="top-updated" title="Letzter erfolgreicher Stand der Kernquellen">
              {updatedTs ? `Stand ${timeSecondsBerlin(updatedTs)}` : '–'}
            </span>
            <time className="clock num" dateTime={now.toISOString()}>
              {clockBerlin(now)}
            </time>
            <button
              type="button"
              className="icon-btn"
              onClick={loadLive}
              title="Daten jetzt aktualisieren"
              aria-label="Daten jetzt aktualisieren"
            >
              <RefreshCw size={16} />
            </button>
            <div className="theme-toggle" role="group" aria-label="Darstellung wählen">
              <button
                type="button"
                className={theme === 'hell' ? 'active' : ''}
                onClick={() => setTheme('hell')}
                aria-pressed={theme === 'hell'}
                title="Helles Design"
              >
                <Sun size={15} />
              </button>
              <button
                type="button"
                className={theme === 'dark' ? 'active' : ''}
                onClick={() => setTheme('dark')}
                aria-pressed={theme === 'dark'}
                title="Dunkles Design"
              >
                <Moon size={15} />
              </button>
            </div>
          </div>
        </div>
      </header>

      <main className="container">
        {error && (
          <div className="banner banner-error" role="status">
            <b>Verbindung gestört:</b> {error}
            {live && ' – angezeigt wird der letzte verfügbare Stand.'}
          </div>
        )}
        {!error && live?.stale && (
          <div className="banner banner-warn" role="status">
            <b>Daten veraltet:</b> Mindestens eine Kernquelle ({' '}
            {Object.entries(live.sources || {})
              .filter(([key, meta]) => meta.stale && ['power', 'price', 'flows', 'freq'].includes(key))
              .map(([, meta]) => meta.label)
              .join(', ') || 'Quelle'}{' '}
            ) liefert aktuell keine frischen Werte.
          </div>
        )}

        <KpiStrip live={live} freqData={freqData} />

        <div className="grid-main">
          <MapPanel live={live} />
          <div className="side-col">
            <MixPanel live={live} />
            <FreqPanel freqData={freqData} freqFallback={live?.freq} />
          </div>
        </div>

        <PlannerPanel live={live} />

        <div className="grid-two">
          <FlowsPanel live={live} />
          <WarningsPanel live={live} />
        </div>

        <ChartsPanel live={live} freqData={freqData} />
        <Footer live={live} />
      </main>
    </div>
  )
}
