export const usdt = (v?: number | null) =>
  v == null ? '—' : `${v.toLocaleString('es-MX', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} USDT`
export const porc = (v?: number | null, d = 2) => (v == null ? '—' : `${(v * 100).toFixed(d)}%`)
export const conSigno = (v?: number | null, d = 2) => (v == null ? '—' : `${v >= 0 ? '+' : ''}${(v * 100).toFixed(d)}%`)
export function leer<T>(x: T | string | null | undefined): T | null {
  if (x == null) return null
  if (typeof x !== 'string') return x
  try { return JSON.parse(x) as T } catch { return null }
}
