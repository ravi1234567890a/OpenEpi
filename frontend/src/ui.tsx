import { type ReactNode, useEffect, useId, useRef, useState } from 'react'
import { call } from './api'
import type { ExperimentInfo, Kind } from './types'

export function NumberField({ label, value, onChange, min, max, unit, hint, integer, placeholder }: {
  label: ReactNode; value: number | null; onChange: (v: number | null) => void; min?: number; max?: number
  unit?: string; hint?: string; integer?: boolean; placeholder?: string
}) {
  const id = useId()
  const [text, setText] = useState(value === null ? '' : String(value))
  useEffect(() => {
    // Keep half-typed text such as "0." while its meaning still matches the value.
    if ((text.trim() === '' ? null : Number(text)) !== value) setText(value === null ? '' : String(value))
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [value])
  const v = Number(text)
  const bad = text.trim() !== '' && (!Number.isFinite(v) || (integer && !Number.isInteger(v))
    || (min !== undefined && v < min) || (max !== undefined && v > max))
  return (
    <div className="field">
      <label htmlFor={id}>{label}{unit && <span className="unit"> ({unit})</span>}</label>
      <input id={id} inputMode="decimal" value={text} placeholder={placeholder} aria-invalid={bad}
        aria-describedby={bad || hint ? `${id}-h` : undefined}
        onChange={(e) => {
          setText(e.target.value)
          const t = e.target.value.trim()
          if (t === '') onChange(null)
          else if (Number.isFinite(Number(t))) onChange(Number(t))
        }} />
      {(bad || hint) && <small id={`${id}-h`} className={bad ? 'bad' : ''}>
        {bad ? `Enter a ${integer ? 'whole ' : ''}number${min !== undefined && max !== undefined ? ` from ${min.toLocaleString()} to ${max.toLocaleString()}` : ''}.` : hint}
      </small>}
    </div>
  )
}

export function Select<T extends string>({ label, value, onChange, options, hint }: {
  label: string; value: T; onChange: (v: T) => void; options: [T, string][]; hint?: string
}) {
  const id = useId()
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <select id={id} value={value} onChange={(e) => onChange(e.target.value as T)}>
        {options.map(([k, n]) => <option key={k} value={k}>{n}</option>)}
      </select>
      {hint && <small>{hint}</small>}
    </div>
  )
}

export function Check({ label, value, onChange }: { label: string; value: boolean; onChange: (v: boolean) => void }) {
  return <label className="check"><input type="checkbox" checked={value} onChange={(e) => onChange(e.target.checked)} />{label}</label>
}

export const Problem = ({ children }: { children: ReactNode }) => <p className="problem" role="alert">{children}</p>

export function Facts({ items }: { items: [string, ReactNode][] }) {
  return <dl className="facts">{items.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
}

/** Runs an experiment and keeps the exact settings that produced the shown result. */
export function useRun<R>(kind: Kind) {
  const [state, set] = useState<{ result?: R; spec?: Record<string, unknown>; error?: string; busy: boolean }>({ busy: false })
  const go = async (spec: unknown) => {
    set((s) => ({ ...s, busy: true, error: undefined }))
    try {
      const r = await call<{ spec: Record<string, unknown>; result: R }>(`/run/${kind}`, 'POST', spec)
      set({ ...r, busy: false })
    } catch (e) {
      set((s) => ({ ...s, busy: false, error: (e as Error).message }))
    }
  }
  return { ...state, go }
}

export function Save({ kind, spec }: { kind: Kind; spec?: Record<string, unknown> }) {
  const [name, setName] = useState('')
  const [state, set] = useState<{ busy?: boolean; saved?: string; error?: string }>({})
  useEffect(() => set({}), [spec])
  if (!spec) return null
  const save = async () => {
    set({ busy: true })
    try {
      const e = await call<ExperimentInfo>('/experiments', 'POST', { name: name.trim(), kind, spec })
      set({ saved: e.id })
    } catch (e) { set({ error: (e as Error).message }) }
  }
  return (
    <form className="save" onSubmit={(e) => { e.preventDefault(); void save() }}>
      <label htmlFor="save-name">Save this experiment</label>
      <input id="save-name" value={name} maxLength={200} placeholder="Name" onChange={(e) => setName(e.target.value)} />
      <button disabled={!name.trim() || state.busy}>{state.busy ? 'Saving…' : 'Save'}</button>
      {state.saved && <span role="status">Saved. <a href={`#/experiments?id=${state.saved}`}>Open it</a></span>}
      {state.error && <Problem>{state.error}</Problem>}
    </form>
  )
}

export function Workbench({ title, intro, controls, busy, onRun, action, error, children }: {
  title: string; intro: string; controls: ReactNode; busy: boolean; onRun: () => void; action: string
  error?: string; children: ReactNode
}) {
  const results = useRef<HTMLDivElement>(null)
  return (
    <>
      <header className="head"><h1>{title}</h1><p>{intro}</p></header>
      <div className="bench">
        <form className="controls" noValidate onSubmit={(e) => { e.preventDefault(); onRun()
          // On a phone the results sit below the settings, out of sight.
          if (window.innerWidth <= 860) results.current?.scrollIntoView({ block: 'start' })
        }}>
          {controls}
          <div className="run"><button className="primary" disabled={busy}>{busy ? 'Working…' : action}</button></div>
        </form>
        <div className="results" ref={results} aria-busy={busy}>
          {error && <Problem>{error}</Problem>}
          {children}
        </div>
      </div>
    </>
  )
}
