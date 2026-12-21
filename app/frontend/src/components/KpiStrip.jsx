import { Activity, ArrowLeftRight, Cloud, Euro, Gauge, Leaf } from 'lucide-react'
import { fmt, signed } from '../format.js'

function Card({ icon: Icon, label, value, unit, sub, tone = '', title }) {
  return (
    <div className={`kpi ${tone}`} title={title}>
      <div className="kpi-head">
        <span className="kpi-label">{label}</span>
        <span className="kpi-icon">
          <Icon size={16} strokeWidth={2} />
        </span>
      </div>
      <div className="kpi-value">
        <span className="num">{value}</span>
        {unit && <small>{unit}</small>}
      </div>
      <div className="kpi-sub">{sub}</div>
    </div>
  )
}

export default function KpiStrip({ live, freqData }) {
  const power = live?.power || {}
  const price = live?.price || {}
  const flows = live?.flows || {}
  const freq = freqData?.freq || live?.freq || {}
  const freqStale = (freqData?.stale ?? live?.sources?.freq?.stale) || !freq.hz
  const freqTone = freq.hz && !freqStale ? (freq.in_deadband ? 'tone-good' : 'tone-warn') : ''

  return (
    <section className="kpi-strip" aria-label="Aktuelle Kennzahlen">
      <Card
        icon={Gauge}
        label="Verbrauch"
        value={fmt(power.load_gw, 2)}
        unit="GW"
        sub={`Erzeugung ${fmt(power.generation_gw, 2)} GW`}
      />
      <Card
        icon={Leaf}
        label="Erneuerbare"
        value={fmt(power.renewable_share_gen_pct, 1)}
        unit="%"
        sub={`${fmt(power.renewable_share_load_pct, 1)} % des Verbrauchs`}
        tone="tone-good"
        title="Anteil an der inländischen Erzeugung (oben) und am Verbrauch (unten)"
      />
      <Card
        icon={Euro}
        label="Börsenstrompreis"
        value={fmt(price.current_ct_kwh, 2)}
        unit="ct/kWh"
        sub={`${fmt(price.current_eur_mwh, 2)} €/MWh · Day-Ahead DE-LU`}
      />
      <Card
        icon={Activity}
        label="Netzfrequenz"
        value={fmt(freq.hz, 3)}
        unit="Hz"
        sub={
          freqStale
            ? 'Daten veraltet'
            : `${signed(freq.delta_mhz, 1)} mHz · ${freq.in_deadband ? 'im Totband' : 'außerhalb Totband'}`
        }
        tone={freqTone}
        title="Sollwert 50,000 Hz; Totalband ±10 mHz"
      />
      <Card
        icon={ArrowLeftRight}
        label="Nachbarländer"
        value={signed(flows.net_gw, 2)}
        unit="GW"
        sub={`Import ${fmt(flows.import_gw, 2)} · Export ${fmt(flows.export_gw, 2)} GW`}
        title="Positiv = Netto-Import nach Deutschland, negativ = Netto-Export"
      />
      <Card
        icon={Cloud}
        label="CO₂ je kWh"
        value={fmt(power.co2_g_kwh, 0)}
        unit="g"
        sub="Lebenszyklus-Mix, berechnet"
        title="Gewichteter CO₂eq-Faktor des aktuellen Erzeugungsmixes inkl. Vorkette"
      />
    </section>
  )
}
