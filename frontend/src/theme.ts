import { useSyncExternalStore } from 'react'

const q = window.matchMedia('(prefers-color-scheme: dark)')
export function useDark() {
  return useSyncExternalStore(
    (f) => { q.addEventListener('change', f); return () => q.removeEventListener('change', f) },
    () => q.matches)
}

const LIGHT = {
  ink: '#122b33', soft: '#4f676e', grid: '#dfe7e9', surface: '#ffffff',
  blue: '#257de0', orange: '#f47230', aqua: '#00b894', yellow: '#f2a600', magenta: '#ee7fac',
  green: '#008a17', violet: '#6a4ce2', red: '#ec4647', grey: '#8a9ba0',
}
const DARK: typeof LIGHT = {
  ink: '#e6eff1', soft: '#a0b4ba', grid: '#2a3f46', surface: '#13252b',
  blue: '#338ced', orange: '#e76624', aqua: '#00a888', yellow: '#d28e05', magenta: '#e24d8b',
  green: '#0aac23', violet: '#9887ef', red: '#eb6263', grey: '#7d9197',
}
export type Colors = typeof LIGHT
export const colors = (dark: boolean) => (dark ? DARK : LIGHT)

/** One colour per state and per method everywhere, whatever else is on the chart. */
export const stateColor = (c: Colors, k: string) => ({
  S: c.blue, I: c.orange, R: c.aqua, E: c.yellow, A: c.magenta, D: c.violet,
  Sh: c.blue, Sl: c.green, Ih: c.orange, Il: c.magenta,
}[k] ?? c.grey)
export const methodColor = (c: Colors, k: string) => ({
  persistence: c.grey, persistence_ratio: c.violet, sir: c.blue, seir: c.orange, trend: c.aqua, neural: c.yellow, ensemble: c.magenta,
}[k] ?? c.grey)
export const fade = (hex: string, a: number) =>
  `rgba(${[1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)).join(',')},${a})`
