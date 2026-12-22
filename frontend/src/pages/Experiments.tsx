import type { Data } from 'plotly.js'
import { useMemo, useState } from 'react'
import { call, useLoad } from '../api'
import { word } from '../format'
import { Plot } from '../Plot'
import { headline, ResultView } from '../results'
import type { Colors } from '../theme'
import type { Experiment, ExperimentInfo, SimResult } from '../types'
import { Problem } from '../ui'

const when = (iso: string) => new Date(iso).toLocaleString('en-US', { dateStyle: 'medium', timeStyle: 'short' })

function One({ id }: { id: string }) {
  const { data: e, error } = useLoad(() => call<Experiment>(`/experiments/${id}`), [id])
  const [check, setCheck] = useState<{ text?: string; busy?: boolean }>({})
  if (error) return <Problem>{error}</Problem>
  if (!e) return <p>Loading…</p>
  const again = async () => {
    setCheck({ busy: true })
    try {
      const r = await call<{ identical: boolean }>(`/experiments/${id}/reproduce`, 'POST')
      setCheck({ text: r.identical ? 'Ran it again and got the same result.' : 'Ran it again and the result differs from the saved one. A different software version, or a changed dataset, can cause this.' })
    } catch (x) { setCheck({ text: (x as Error).message }) }
  }
  return (
    <>
      <p><a href="#/experiments">All experiments</a></p>
      <header className="head"><h1>{e.name}</h1><p>{word(e.kind)}, saved {when(e.created)}</p></header>
      <p className="actions"><button onClick={again} disabled={check.busy}>{check.busy ? 'Running again…' : 'Check it reproduces'}</button>
        <a className="button" href={`/api/experiments/${id}/report`}>Download report</a></p>
      {check.text && <p role="status">{check.text}</p>}
      <ResultView r={e.result} />
      <details><summary>Exact settings</summary><pre>{JSON.stringify({ kind: e.kind, spec: e.spec }, null, 2)}</pre>
        <p className="note">{Object.entries(e.environment).map(([k, v]) => `${k} ${v}`).join(', ')}. Fingerprint {e.fingerprint.slice(0, 16)}.</p></details>
    </>)
}

const show = (v: unknown) => (typeof v === 'object' && v !== null ? JSON.stringify(v) : String(v ?? 'not set'))

function Compare({ ids }: { ids: string[] }) {
  const { data, error } = useLoad(() => Promise.all(ids.map((i) => call<Experiment>(`/experiments/${i}`))), [ids.join()])
  const sims = data?.every((e) => e.kind === 'simulate')
  const t = useMemo(() => (c: Colors) => sims ? data!.map((e, i) => {
    const y = (e.result as SimResult).new_cases
    return { x: y.map((_, k) => k + 1), y, name: e.name, mode: 'lines', line: { width: 2, color: [c.blue, c.orange, c.aqua, c.yellow][i] } } as Partial<Data>
  }) : [], [data, sims])
  if (error) return <Problem>{error}</Problem>
  if (!data) return <p>Loading…</p>
  const heads = data.map((e) => new Map(headline(e.result)))
  const facts = [...new Set(heads.flatMap((h) => [...h.keys()]))]
  const keys = [...new Set(data.flatMap((e) => Object.keys(e.spec)))].filter((k) => new Set(data.map((e) => show(e.spec[k]))).size > 1)
  return (
    <section><h2>Comparison</h2>
      {sims && <Plot title="New cases per day" x="Day" y="New cases" traces={t} />}
      <div className="scroll" tabIndex={0}><table><thead><tr><th />{data.map((e) => <th key={e.id}>{e.name}</th>)}</tr></thead>
        <tbody>{facts.map((f) => <tr key={f}><th scope="row">{f}</th>{heads.map((h, i) => <td key={i}>{h.get(f) ?? ''}</td>)}</tr>)}
          {keys.map((k) => <tr key={k} className="setting"><th scope="row">Setting: {word(k)}</th>{data.map((e) => <td key={e.id}>{show(e.spec[k])}</td>)}</tr>)}</tbody></table></div>
      <p className="note">Only settings that differ are listed.</p></section>)
}

export default function Experiments({ query }: { query: URLSearchParams }) {
  const id = query.get('id')
  return id ? <One key={id} id={id} /> : <List />
}

function List() {
  const [version, bump] = useState(0)
  const { data, error } = useLoad(() => call<ExperimentInfo[]>('/experiments'), [version])
  const [picked, pick] = useState<string[]>([])
  const [failed, setFailed] = useState('')
  const kind = data?.find((e) => e.id === picked[0])?.kind
  const remove = async (e: ExperimentInfo) => {
    if (!window.confirm(`Delete “${e.name}”? This cannot be undone.`)) return
    try { await call(`/experiments/${e.id}`, 'DELETE'); pick(picked.filter((p) => p !== e.id)); bump(version + 1) } catch (x) { setFailed((x as Error).message) }
  }
  return (
    <>
      <header className="head"><h1>Experiments</h1><p>Each saved experiment keeps its exact settings and result, so it can be checked later. Tick two to four of the same type to compare them.</p></header>
      {(error || failed) && <Problem>{error || failed}</Problem>}
      {data && !data.length && <p className="empty">Nothing saved yet. <a href="#/simulate">Run a simulation</a> and save it from the bottom of the page.</p>}
      {!!data?.length && <div className="scroll" tabIndex={0}><table>
        <thead><tr><th>Compare</th><th>Name</th><th>Type</th><th>Saved</th><th /></tr></thead>
        <tbody>{data.map((e) => <tr key={e.id}>
          <td><input type="checkbox" aria-label={`Compare ${e.name}`} checked={picked.includes(e.id)}
            disabled={!picked.includes(e.id) && (picked.length >= 4 || (!!kind && kind !== e.kind))}
            onChange={(x) => pick(x.target.checked ? [...picked, e.id] : picked.filter((p) => p !== e.id))} /></td>
          <th scope="row"><a href={`#/experiments?id=${e.id}`}>{e.name}</a></th><td>{word(e.kind)}</td><td>{when(e.created)}</td>
          <td><button className="quiet" aria-label={`Delete ${e.name}`} onClick={() => remove(e)}>Delete</button></td></tr>)}</tbody></table></div>}
      {picked.length > 1 && <Compare ids={picked} />}
    </>)
}
