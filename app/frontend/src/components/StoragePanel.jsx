import { LineChart } from './Charts.jsx'
import { fmt, signed } from '../format.js'

export default function StoragePanel({ live }) {
  const storage = live?.storage_soc
  const battery = live?.battery_overview
  if (!storage && !battery) {
    return (
      <section className="panel">
        <div className="panel-head">
          <h2>Pumpspeicher &amp; Batterien</h2>
        </div>
        <div className="empty">Noch keine Speicherdaten geladen.</div>
      </section>
    )
  }
  const series = storage?.series_24h || []
  const timestamps = series.map((p) => p.t)
  const batteryTotal = battery?.total_germany || {}
  const large = battery?.large_scale || {}
  const indicator = battery?.market_indicator || {}
  return (
    <section className="panel storage-panel">
      <div className="panel-head">
        <h2>Pumpspeicher &amp; Batterien</h2>
        <span className="panel-meta">
          {storage ? `SMARD/Energy-Charts · Stand ${storage.stand_hm || '–'} Uhr` : 'MaStR-Snapshot'}
        </span>
      </div>

      {storage && (
        <div className="storage-block">
          <div className="storage-headline">
            <div className="storage-mode">
              <span className="planner-box-label">Pumpspeicher aktuell</span>
              <b>
                <span className={`mode-dot mode-${storage.current_mode}`} />
                {storage.current_mode_label || storage.current_mode}
              </b>
            </div>
            <div className="storage-metrics">
              <div>
                <span>Pumpen</span>
                <b className="num">{fmt(storage.current_pump_gw, 2)} GW</b>
              </div>
              <div>
                <span>Turbinen</span>
                <b className="num">{fmt(storage.current_turb_gw, 2)} GW</b>
              </div>
              <div>
                <span>Netzleistung</span>
                <b className="num">{signed(storage.current_net_gw, 2)} GW</b>
              </div>
              <div>
                <span>Kapazität (ca.)</span>
                <b className="num">{fmt(storage.capacity_gwh, 0)} GWh</b>
              </div>
            </div>
          </div>

          <div className="storage-energy-row">
            <span>
              24 h gepumpt <b className="num">{fmt(storage.energy_pumped_24h_gwh, 1)} GWh</b>
            </span>
            <span>
              24 h turbiniert <b className="num">{fmt(storage.energy_turbined_24h_gwh, 1)} GWh</b>
            </span>
            <span>
              24 h Netto (Speicheränderung){' '}
              <b className={`num ${storage.net_energy_24h_gwh < 0 ? 'bad' : 'good'}`}>
                {signed(storage.net_energy_24h_gwh, 1)} GWh
              </b>
            </span>
            <span>
              Wirkungsgrad ca. <b className="num">{fmt(storage.eta_roundtrip_pct, 0)} %</b> (η je 88 %)
            </span>
            <span>
              Installiert ca. <b className="num">{fmt(storage.installed_gw, 1)} GW</b>
            </span>
          </div>

          {series.length > 2 && (
            <div className="storage-chart">
              <div className="chart-legend">
                <span><i className="legend-dot" style={{ background: '#38bdf8' }} /> Pumpen (GW)</span>
                <span><i className="legend-dot" style={{ background: '#3ddc97' }} /> Turbinieren (GW)</span>
                <span className="legend-muted">24-Stunden-Leistungsverlauf, 15-Minuten-Werte</span>
              </div>
              <LineChart
                timestamps={timestamps}
                lines={[
                  { key: 'pump', label: 'Pumpen', values: series.map((p) => p.pump_gw), color: '#38bdf8' },
                  { key: 'turb', label: 'Turbinieren', values: series.map((p) => p.turb_gw), color: '#3ddc97' },
                ]}
                height={170}
                unit="GW"
              />
            </div>
          )}
          <p className="hint">{storage.disclaimer}</p>
        </div>
      )}

      {battery && (
        <div className="battery-block">
          <div className="battery-head">
            <h3>Batteriespeicher in Deutschland</h3>
            <span className="badge-soft">MaStR-Snapshot {batteryTotal.as_of || '–'}</span>
          </div>
          <div className="battery-metrics">
            <div className="battery-metric">
              <span>Bestand gesamt (inkl. Heimspeicher)</span>
              <b className="num">{fmt(batteryTotal.power_gw, 1)} GW</b>
              <span className="num">{fmt(batteryTotal.capacity_gwh, 1)} GWh</span>
            </div>
            <div className="battery-metric">
              <span>Großspeicher &gt; 1 MWh</span>
              <b className="num">{fmt(large.count, 0)} Anlagen</b>
              <span className="num">{fmt(large.total_gw, 1)} GW · {fmt(large.total_gwh, 1)} GWh</span>
            </div>
            <div className="battery-metric">
              <span>Pipeline bis 2030 (Großspeicher)</span>
              <b className="num">+{fmt(large.pipeline_gwh, 0)} GWh</b>
              <span className="num">+{fmt(large.pipeline_gw, 0)} GW geplant</span>
            </div>
            <div className="battery-metric">
              <span>Energy-Charts installiert (2026)</span>
              <b className="num">{fmt(batteryTotal.ise_installed_gw, 1)} GW</b>
              <span className="num">{fmt(batteryTotal.ise_installed_gwh, 1)} GWh</span>
            </div>
          </div>
          <div className={`market-indicator market-${indicator.code || 'bereit'}`}>
            <div>
              <span className="planner-box-label">Markt-Indikator Batterien</span>
              <b>{indicator.label_de}</b>
            </div>
            <p>{indicator.reason_de}</p>
            <span className="num market-prices">
              Jetzt {fmt(indicator.current_ct_kwh, 2)} ct/kWh · Ø heute {fmt(indicator.avg_ct_kwh, 2)} ct/kWh
              {indicator.ratio_to_avg_pct != null ? ` · ${fmt(indicator.ratio_to_avg_pct, 0)} %` : ''}
            </span>
          </div>
          <p className="hint">{battery.disclaimer}</p>
        </div>
      )}
    </section>
  )
}
