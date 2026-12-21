export function fmt(value, digits = 1) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return '–'
  return Number(value).toLocaleString('de-DE', {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  })
}

export function fmt0(value) {
  return fmt(value, 0)
}

export function signed(value, digits = 1) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return '–'
  const number = Number(value)
  return `${number > 0 ? '+' : ''}${fmt(number, digits)}`
}

export function timeBerlin(ts) {
  if (!ts) return '–'
  return new Date(Number(ts) * 1000).toLocaleTimeString('de-DE', {
    timeZone: 'Europe/Berlin',
    hour: '2-digit',
    minute: '2-digit',
  })
}

export function timeSecondsBerlin(ts) {
  if (!ts) return '–'
  return new Date(Number(ts) * 1000).toLocaleTimeString('de-DE', {
    timeZone: 'Europe/Berlin',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  })
}

export function dateTimeBerlin(ts) {
  if (!ts) return '–'
  return new Date(Number(ts) * 1000).toLocaleString('de-DE', {
    timeZone: 'Europe/Berlin',
    day: '2-digit',
    month: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  })
}

export function clockBerlin(date) {
  return date.toLocaleTimeString('de-DE', {
    timeZone: 'Europe/Berlin',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  })
}

export function clamp(value, min, max) {
  return Math.min(max, Math.max(min, value))
}

export const MIX_COLORS = {
  wind: '#3ddc97',
  solar: '#ffd234',
  biomasse: '#9ccc65',
  wasser: '#38bdf8',
  pumpspeicher: '#0ea5e9',
  gas: '#fb923c',
  braunkohle: '#b45309',
  steinkohle: '#94a3b8',
  muell: '#c084fc',
  oel: '#f87171',
  sonstige: '#a8a29e',
}

export const PLANT_COLORS = {
  wind_onshore: '#34d399',
  wind_offshore: '#22d3ee',
  solar: '#ffd234',
  pumpspeicher: '#38bdf8',
  batterie: '#2dd4bf',
  wasser: '#60a5fa',
  biomasse: '#84cc16',
  gas: '#fb923c',
  braunkohle: '#b45309',
  steinkohle: '#94a3b8',
  muell: '#c084fc',
  oel: '#f87171',
  atom: '#e879f9',
  sonstige: '#a8a29e',
}

export const PLANT_TYPE_LABELS = {
  wind_onshore: 'Wind onshore',
  wind_offshore: 'Wind offshore',
  solar: 'Solar',
  pumpspeicher: 'Pumpspeicher',
  batterie: 'Batteriespeicher',
  wasser: 'Wasserkraft',
  biomasse: 'Biomasse',
  gas: 'Erdgas',
  braunkohle: 'Braunkohle',
  steinkohle: 'Steinkohle',
  muell: 'Abfall',
  oel: 'Öl',
  atom: 'Kernkraft',
  sonstige: 'Sonstige',
}

export const PLANT_LAYERS = [
  { key: 'wind', label: 'Wind', types: ['wind_onshore', 'wind_offshore'], color: '#34d399' },
  { key: 'solar', label: 'Solar', types: ['solar'], color: '#ffd234' },
  {
    key: 'storage',
    label: 'Speicher',
    types: ['pumpspeicher', 'batterie'],
    color: '#38bdf8',
  },
  {
    key: 'conventional',
    label: 'Kraftwerke',
    types: ['gas', 'braunkohle', 'steinkohle', 'oel', 'muell', 'atom', 'sonstige', 'wasser', 'biomasse'],
    color: '#fb923c',
  },
]
