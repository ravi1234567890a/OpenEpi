import type { Data as Trace } from 'plotly.js'
import { useMemo, useState } from 'react'
import { call, forget, once, useLoad } from '../api'
import { DatasetSelect } from '../DatasetSelect'
import { day, num } from '../format'
import { Plot } from '../Plot'
import type { Colors } from '../theme'
import type { Dataset, Issue } from '../types'
import { Check, Facts, NumberField, Problem, Select } from '../ui'

const Issues = ({ issues }: { issues: Issue[] }) => issues.length
  ? <ul className="issues">{issues.map((i) => <li key={i.message}><strong>{i.level === 'error' ? 'Must fix.' : 'Check.'}</strong> {i.message}</li>)}</ul>
  : <p className="note">The automatic checks found no problems.</p>

function View({ k, onDelete }: { k: string; onDelete: () => void }) {
  const { data: d, error } = useLoad(() => once<Dataset>(`/datasets/${encodeURIComponent(k)}`), [k])
  const [failed, setFailed] = useState('')
  const t = useMemo(() => (c: Colors) => d ? [{ x: d.dates, y: d.counts, type: 'bar', name: 'Count', marker: { color: c.blue } } as Partial<Trace>] : [], [d])
  if (error) return <Problem>{error}</Problem>
  if (!d) return <p>Loading…</p>
  const q = `?dataset=${encodeURIComponent(k)}`
  const remove = async () => {
    if (!window.confirm(`Delete “${d.name}”? Saved experiments that use it can no longer be run again.`)) return
    try { await call(`/datasets/${encodeURIComponent(k)}`, 'DELETE'); forget('/datasets'); onDelete() } catch (e) { setFailed((e as Error).message) }
  }
  return (
    <>
      <h2>{d.name}</h2>
      <p>{d.notes}</p>
      <Facts items={[['Period', `${day(d.dates[0])} to ${day(d.dates[d.dates.length - 1])}`],
        ['Counted', d.interval === 7 ? 'weekly' : d.interval === 1 ? 'daily' : `every ${d.interval} days`],
        ...(d.total !== null ? [['Total cases', num(d.total)] as [string, string]] : []), ['Population', num(d.population)]]} />
      <Plot title={d.kind === 'prevalence' ? 'People ill' : 'New cases'} x="Date" y={d.kind === 'prevalence' ? 'People ill' : 'New cases'} traces={t} legend={false} />
      <Issues issues={d.issues} />
      <p className="actions"><a className="button" href={`#/fit${q}`}>Fit a model</a>
        {d.kind === 'incidence' && <a className="button" href={`#/forecast${q}`}>Test forecasts</a>}
        {d.kind === 'incidence' && d.interval === 1 && <a className="button" href={`#/rt${q}`}>Track transmission</a>}
        {k.startsWith('import:') && <button onClick={remove}>Delete dataset</button>}</p>
      {failed && <Problem>{failed}</Problem>}
      {d.citation && <p className="note">Source: {d.citation} {d.source.license && `License: ${d.source.license}.`} {d.source.url && <a href={d.source.url}>Original file</a>}</p>}
    </>)
}

interface Report { issues: Issue[]; changes: string[]; ok: boolean; dates: string[]; counts: (number | null)[]; key: string | null }

function Import({ onDone }: { onDone: (k: string) => void }) {
  const [csv, setCsv] = useState('')
  const [file, setFile] = useState('')
  const [s, set] = useState({ name: '', disease: '', kind: 'incidence' as 'incidence' | 'prevalence', population: null as number | null,
    sort: false, fill_gaps: false, negatives_to_missing: false, weekly: false })
  const [state, setState] = useState<{ report?: Report; error?: string; busy?: boolean }>({})
  const send = async (dry_run: boolean) => {
    setState({ busy: true })
    try {
      const r = await call<Report>('/datasets', 'POST', { ...s, csv, dry_run })
      setState({ report: r })
      if (r.key) { forget('/datasets'); onDone(r.key) }
    } catch (e) { setState({ error: (e as Error).message }) }
  }
  const change = (x: Partial<typeof s>) => { set({ ...s, ...x }); setState({}) }
  const ready = csv && s.name.trim() && s.population
  return (
    <form className="import" onSubmit={(e) => { e.preventDefault(); void send(false) }}>
      <h2>Import a dataset</h2>
      <p>Use a CSV file with one column of dates and one of counts, for example <code>date,cases</code>.</p>
      <div className="field"><label htmlFor="csv">CSV file</label>
        <input id="csv" type="file" accept=".csv,text/csv" onChange={async (e) => {
          const f = e.target.files?.[0]
          if (!f) return
          if (f.size > 2_000_000) { setState({ error: 'This file is over 2 MB. Case counts by day or week should be far smaller.' }); return }
          setCsv(await f.text()); setFile(f.name)
          change(s.name ? {} : { name: f.name.replace(/\.csv$/i, '') })
        }} />{file && <small>{file}</small>}</div>
      <div className="field"><label htmlFor="dname">Name</label><input id="dname" value={s.name} maxLength={200} onChange={(e) => change({ name: e.target.value })} /></div>
      <div className="field"><label htmlFor="ddis">Disease</label><input id="ddis" value={s.disease} maxLength={100} onChange={(e) => change({ disease: e.target.value })} /></div>
      <NumberField label="Population" integer min={1} max={1e10} value={s.population} onChange={(v) => change({ population: v })} />
      <Select label="What the counts are" value={s.kind} onChange={(v) => change({ kind: v })} options={[['incidence', 'New cases in each period'], ['prevalence', 'People ill at that time']]} />
      <fieldset><legend>Fixes to apply</legend>
        <Check label="Sort by date" value={s.sort} onChange={(v) => change({ sort: v })} />
        <Check label="Add missing dates, with no count" value={s.fill_gaps} onChange={(v) => change({ fill_gaps: v })} />
        <Check label="Treat negative counts as missing" value={s.negatives_to_missing} onChange={(v) => change({ negatives_to_missing: v })} />
        <Check label="Add daily counts up into weeks" value={s.weekly} onChange={(v) => change({ weekly: v })} /></fieldset>
      <p className="actions"><button type="button" disabled={!ready || state.busy} onClick={() => send(true)}>Check file</button>
        <button className="primary" disabled={!ready || state.busy}>Import dataset</button></p>
      {state.error && <Problem>{state.error}</Problem>}
      {state.report && <div role="status">{!state.report.ok && <p><strong>Not imported.</strong> Fix the problems below first; some have a matching option above.</p>}
        <Issues issues={state.report.issues} />{state.report.changes.map((c) => <p key={c}>{c}</p>)}</div>}
    </form>)
}

export default function DataPage({ query }: { query: URLSearchParams }) {
  const [key, setKey] = useState(query.get('dataset') ?? 'flu_school_1978')
  const [version, bump] = useState(0)
  return (
    <>
      <header className="head"><h1>Data</h1><p>Real outbreaks, with their sources and known problems. Add your own below.</p></header>
      <div className="bench">
        <div className="controls"><DatasetSelect key={version} value={key} onChange={setKey} /><Import onDone={(k) => { setKey(k); bump(version + 1) }} /></div>
        <div className="results"><View k={key} onDelete={() => { setKey('flu_school_1978'); bump(version + 1) }} /></div>
      </div>
    </>)
}
