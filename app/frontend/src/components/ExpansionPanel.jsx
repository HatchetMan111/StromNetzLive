import { ExternalLink, Gauge } from 'lucide-react'
import { fmt } from '../format.js'

export default function ExpansionPanel({ live }) {
  const stats = live?.storage_stats
  if (!stats) {
    return (
      <section className="panel">
        <div className="panel-head">
          <h2>Ausbau-Tachometer Speicher</h2>
        </div>
        <div className="empty">Noch keine Ausbaudaten geladen.</div>
      </section>
    )
  }
  const bestand = stats.bestand || {}
  const zubau = stats.zubau || {}
  const pipeline = stats.pipeline_2030 || {}
  const bedarf = stats.remod_bedarf || {}
  const ziele = bedarf.ziele || []
  const ziel2030 = ziele.find((z) => z.jahr === 2030) || { min_gwh: 66, tech_gwh: 104, max_gwh: 169 }
  const ziel2035 = ziele.find((z) => z.jahr === 2035)
  const ziel2045 = ziele.find((z) => z.jahr === 2045)
  const bestandGwh = Number(bestand.gesamt_gwh) || 0
  const pipelineGwh = Number(pipeline.gross_geplant_gwh) || 0
  const maxScale = Number(ziel2030.max_gwh) || 169
  const pct = (value) => `${Math.min(100, Math.max(0, (Number(value) || 0) / maxScale * 100))}%`
  const history = zubau.historie || []
  const maxHist = Math.max(...history.map((h) => Number(h.gwh) || 0), 1)
  const meta = stats.meta || {}
  return (
    <section className="panel expansion-panel">
      <div className="panel-head">
        <h2>Ausbau-Tachometer: Batteriespeicher 2026 → 2030</h2>
        <span className="panel-meta">Stand MaStR {meta.stand_mastr || '13.10.2026'}</span>
      </div>

      <div className="expansion-headline">
        <div>
          <span className="planner-box-label">Am Netz (Bestand)</span>
          <b className="num">{fmt(bestandGwh, 1)} GWh</b>
          <span className="num">{fmt(bestand.gesamt_gw, 1)} GW · Ø {fmt(bestand.speicherdauer_h, 1)} h</span>
        </div>
        <div>
          <span className="planner-box-label">Pipeline Großspeicher bis 2030</span>
          <b className="num">+{fmt(pipelineGwh, 0)} GWh</b>
          <span className="num">+{fmt(pipeline.gross_geplant_gw, 0)} GW geplant</span>
        </div>
        <div>
          <span className="planner-box-label">Bedarf 2030 (Technologieoffen)</span>
          <b className="num">{fmt(ziel2030.tech_gwh, 0)} GWh</b>
          <span className="num">Korridor {fmt(ziel2030.min_gwh, 0)}–{fmt(ziel2030.max_gwh, 0)} GWh</span>
        </div>
        <div>
          <span className="planner-box-label">Nötiger Zubau bis 2030</span>
          <b className="num">{fmt(zubau.noetig_bis_2030_gwh_jahr, 0)} GWh/Jahr</b>
          <span className="num">2026 hochgerechnet {fmt(zubau.jahr_2026_hochgerechnet_gwh, 0)} GWh</span>
        </div>
      </div>

      <div className="tacho-wrap">
        <div className="tacho-bar" role="img" aria-label="Speicherausbau im Vergleich zum Bedarf 2030">
          <div className="tacho-corridor" style={{ left: pct(ziel2030.min_gwh), width: `calc(${pct(ziel2030.max_gwh)} - ${pct(ziel2030.min_gwh)})` }} />
          <div className="tacho-fill" style={{ width: pct(bestandGwh) }} />
          <div
            className="tacho-pipeline"
            style={{ left: pct(bestandGwh), width: pct(pipelineGwh) }}
          />
          <div className="tacho-target" style={{ left: pct(ziel2030.tech_gwh) }}>
            <span>Ziel 2030<br />{fmt(ziel2030.tech_gwh, 0)} GWh</span>
          </div>
        </div>
        <div className="tacho-scale">
          <span>0</span>
          <span>{fmt(ziel2030.min_gwh, 0)} GWh (Min.)</span>
          <span>{fmt(ziel2030.max_gwh, 0)} GWh (Max.)</span>
        </div>
        <div className="tacho-legend">
          <span><i className="legend-dot" style={{ background: '#3ddc97' }} /> Bestand {fmt(bestandGwh, 1)} GWh</span>
          <span><i className="legend-dot" style={{ background: '#60a5fa' }} /> Pipeline +{fmt(pipelineGwh, 0)} GWh</span>
          <span><i className="legend-dot" style={{ background: 'var(--accent)' }} /> Zielkorridor 2030 ({fmt(ziel2030.min_gwh, 0)}–{fmt(ziel2030.max_gwh, 0)} GWh)</span>
        </div>
        <p className="hint">
          Bestand plus Pipeline bis Ende 2030 ergibt rund {fmt(pipeline.bestand_plus_pipeline_2030_gwh, 0)} GWh.
          Es fehlen also weiterhin rund {fmt(Math.max(0, ziel2030.tech_gwh - bestandGwh - pipelineGwh), 0)} GWh
          bis zum Zielpfad 2030 – selbst wenn alle geplanten Großspeicher rechtzeitig ans Netz gehen.
        </p>
      </div>

      <div className="expansion-grid">
        <div className="expansion-card">
          <h3>Zubau vs. Tempo</h3>
          <div className="pace-row">
            <span>2025</span>
            <div className="pace-bar"><i style={{ width: `${Math.min(100, (zubau.jahr_2025_gwh / zubau.noetig_bis_2030_gwh_jahr) * 100)}%` }} /></div>
            <b className="num">{fmt(zubau.jahr_2025_gwh, 1)} GWh</b>
          </div>
          <div className="pace-row">
            <span>2026*</span>
            <div className="pace-bar"><i style={{ width: `${Math.min(100, (zubau.jahr_2026_hochgerechnet_gwh / zubau.noetig_bis_2030_gwh_jahr) * 100)}%` }} /></div>
            <b className="num">{fmt(zubau.jahr_2026_hochgerechnet_gwh, 0)} GWh</b>
          </div>
          <div className="pace-row needed">
            <span>nötig</span>
            <div className="pace-bar"><i style={{ width: '100%' }} /></div>
            <b className="num">{fmt(zubau.noetig_bis_2030_gwh_jahr, 0)} GWh/Jahr</b>
          </div>
          <div className="history-bars" aria-label="Speicherzubau je Jahr">
            {history.map((entry) => (
              <div className="history-col" key={entry.jahr} title={`${entry.jahr}: ${fmt(entry.gwh, 1)} GWh Zubau`}>
                <i style={{ height: `${Math.max(3, (Number(entry.gwh) / maxHist) * 100)}%` }} />
                <span>{String(entry.jahr).replace('*', '')}</span>
              </div>
            ))}
          </div>
          <p className="hint">Zubau 2026 bis September {fmt(zubau.jahr_2026_bis_09_gwh, 1)} GWh, davon Großspeicher {fmt(zubau.gross_2026_bis_09_gwh, 1)} GWh. *hochgerechnet.</p>
        </div>

        <div className="expansion-card">
          <h3>Langfristziele &amp; Wasserstoff</h3>
          <ul className="target-list">
            {ziel2035 && (
              <li><span>2035</span><b className="num">{fmt(ziel2035.tech_gwh, 0)} GWh</b><span className="num">Korridor {fmt(ziel2035.min_gwh, 0)}–{fmt(ziel2035.max_gwh, 0)} GWh</span></li>
            )}
            {ziel2045 && (
              <li><span>2045</span><b className="num">{fmt(ziel2045.tech_gwh, 0)} GWh</b><span className="num">Korridor {fmt(ziel2045.min_gwh, 0)}–{fmt(ziel2045.max_gwh, 0)} GWh</span></li>
            )}
            <li><span>Pumpspeicher 2045</span><b className="num">{fmt(bedarf.pumpspeicher_2045_gwh, 0)} GWh</b></li>
            <li><span>H₂-Kraftwerke 2045</span><b className="num">{fmt(bedarf.h2_kraftwerke_2045_gw, 0)} GW</b></li>
            <li><span>H₂-Speicher 2045</span><b className="num">{fmt(bedarf.h2_speicher_2045_twh, 0)} TWh</b></li>
          </ul>
          <p className="hint">
            REMod-Szenario „Technologieoffen“: Batterien decken den Tagesverlauf, Wasserstoffkraftwerke
            überbrücken Dunkelflauten. Netzanschluss ist der Engpass: {fmt(pipeline.anschlussbegehren_gw, 0)} GW
            Anschlussbegehren stehen {fmt(pipeline.anschluss_zugesagt_gw, 0)} GW Zusagen gegenüber.
          </p>
        </div>
      </div>

      <div className="expansion-source">
        <Gauge size={14} />
        <span>
          Quelle: {meta.quelle || 'Fraunhofer ISE / Energy-Charts, BNetzA MaStR, REMod-Studie (2024)'}
          {' '}
          <a href={meta.url} target="_blank" rel="noreferrer">
            Vortragsfolien <ExternalLink size={11} />
          </a>
        </span>
      </div>
    </section>
  )
}
