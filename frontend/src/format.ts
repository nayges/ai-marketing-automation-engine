export const pct = (v: number | string | null | undefined, digits = 2) => {
  if (v === null || v === undefined || v === '') return '—'
  return `${(Number(v) * 100).toFixed(digits)}%`
}
export const pts = (v: number | null | undefined, digits = 2) => (v === null || v === undefined ? '—' : `${v >= 0 ? '+' : ''}${(v * 100).toFixed(digits)} pts`)
export const interval = (iv: [number, number] | null | undefined, digits = 2) => (iv ? `${pct(iv[0], digits)} – ${pct(iv[1], digits)}` : '—')
export const int = (v: number | null | undefined) => (v === null || v === undefined ? '—' : v.toLocaleString('en-CA'))
// Amounts arrive as decimal strings and are only formatted, never re-computed in the browser.
export const money = (v: string | number | null | undefined, cur = '') => {
  if (v === null || v === undefined || v === '') return '—'
  const [w, f = '00'] = String(v).split('.')
  return `${w.replace(/\B(?=(\d{3})+(?!\d))/g, ',')}.${f.padEnd(2, '0')}${cur ? ' ' + cur : ''}`
}
export const dt = (v: string | null | undefined) => (v ? new Date(v).toLocaleString('en-CA', { dateStyle: 'medium', timeStyle: 'short' }) : '—')
export const day = (v: string | null | undefined) => (v ? new Date(v.length === 10 ? v + 'T12:00:00' : v).toLocaleDateString('en-CA', { dateStyle: 'medium' }) : '—')
export const label = (s: string) => s.replace(/_/g, ' ')
export const CHANNEL_LABEL: Record<string, string> = { email: 'Email', linkedin: 'LinkedIn', search_ad: 'Search ad', social: 'Social post' }
