import type { Data } from 'plotly.js'
import { type ReactNode, useCallback, useState } from 'react'
import { call } from './api'
import { num } from './format'

// eslint-disable-next-line @typescript-eslint/no-explicit-any
export type J = any

/** Calls one of the epidemiologist endpoints and keeps the latest answer. */
export function useTool<R = J>(path: string) {
  const [s, set] = useState<{ r?: R; error?: string; busy: boolean }>({ busy: false })
  const go = useCallback(async (body: unknown) => {
    set((x) => ({ ...x, busy: true, error: undefined }))
    try { set({ r: await call<R>(`/epi/${path}`, 'POST', body), busy: false }) }
    catch (e) { set((x) => ({ ...x, busy: false, error: (e as Error).message })) }
  }, [path])
  return { ...s, go }
}

export const p3 = (p: number | null | undefined) => (p === null || p === undefined ? 'none' : p < 0.001 ? '< 0.001' : p.toFixed(3))
export const pc = (x: number | null | undefined, d = 1) => (x === null || x === undefined ? 'none' : `${(100 * x).toFixed(d)}%`)

/** An estimate with its interval, from either {estimate, low, high} or {estimate, ci}. */
export function Est({ e, pct, digits = 3 }: { e: J; pct?: boolean; digits?: number }) {
  if (!e) return <>none</>
  const f = (x: number) => (pct ? pc(x) : num(x, digits))
  const [lo, hi] = e.ci ?? [e.low, e.high]
  return <>{f(e.estimate)} <span className="range">({f(lo)} to {f(hi)})</span></>
}

export function Parse({ text, onChange, label, rows = 6, hint }: { text: string; onChange: (t: string) => void; label: string; rows?: number; hint?: string }) {
  return (
    <div className="field">
      <label>{label}<textarea rows={rows} value={text} spellCheck={false} onChange={(e) => onChange(e.target.value)} /></label>
      {hint && <small>{hint}</small>}
    </div>)
}

/** Numbers separated by commas, spaces or new lines. Anything else is an error, not a silent zero. */
export function numbers(text: string): { values: number[]; error?: string } {
  const parts = text.split(/[\s,;]+/).filter(Boolean)
  const values = parts.map(Number)
  const bad = parts.findIndex((_, i) => !Number.isFinite(values[i]))
  return bad >= 0 ? { values: [], error: `"${parts[bad]}" is not a number.` } : { values }
}

export function Panel({ title, children, intro }: { title: string; children: ReactNode; intro?: string }) {
  return <section className="panel"><h2>{title}</h2>{intro && <p className="note">{intro}</p>}{children}</section>
}

export function Notes({ items }: { items?: string[] | string }) {
  const list = typeof items === 'string' ? [items] : items ?? []
  return <>{list.map((n) => <p className="note" key={n}>{n}</p>)}</>
}

export const bars = (x: unknown[], y: number[], name: string, color: string, extra: Partial<Data> = {}) =>
  ({ type: 'bar', x, y, name, marker: { color }, ...extra }) as Partial<Data>
export const lines = (x: unknown[], y: (number | null)[], name: string, color: string, dash?: string, width = 2) =>
  ({ type: 'scatter', mode: 'lines', x, y, name, line: { color, width, dash } }) as Partial<Data>
