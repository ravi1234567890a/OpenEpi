import { useMemo, useState } from 'react'
import { once, useLoad } from '../api'
import { num, word } from '../format'
import type { DiseaseInfo, Diseases } from '../types'
import { Facts, Problem } from '../ui'

const EVIDENCE: Record<string, string> = {
  'systematic review': 'Median across the studies in a published systematic review.',
  'published study': 'From a published study, with the citation.',
  curated: 'Read from the literature by hand for this project.',
  assumption: 'No value was found in the sources. Change it before relying on it.',
}
const ROUTE: Record<string, string> = { respiratory: 'Airborne', contact: 'Contact', faecal_oral: 'Food and water', vector: 'Insect-borne', sexual: 'Sexual', animal: 'From animals' }

function Detail({ d }: { d: DiseaseInfo }) {
  const p = d.parameters
  const q = `?disease=${d.key}`
  return (
    <>
      <h2>{d.name}</h2>
      <p>{d.notes}</p>
      <Facts items={[['Pathogen', d.pathogen || 'not recorded'], ['Spreads by', ROUTE[d.route] ?? d.route],
        ['R0', num(p.r0?.value)], ['Infectious for', `${num(p.infectious_period?.value)} days`]]} />
      <p className="note">{d.route_description}</p>
      {!d.person_to_person && <p className="warn"><strong>Careful.</strong> This does not spread directly from person to person, so the models here can only be an analogy for it.</p>}
      <div className="scroll" tabIndex={0}>
        <table><thead><tr><th>Quantity</th><th>Value</th><th>Range</th><th>Evidence</th><th>Checked</th><th>Source</th></tr></thead>
          <tbody>{Object.entries(p).map(([k, v]) => (
            <tr key={k}><th scope="row">{word(k)}</th>
              <td>{v.value === null ? 'lifelong' : num(v.value)}</td>
              <td>{v.low !== null && v.high !== null ? `${num(v.low)} to ${num(v.high)}` : ''}</td>
              <td><span className={`tag ${v.evidence.replace(' ', '-')}`} title={EVIDENCE[v.evidence]}>{v.evidence}</span></td>
              <td>{d.checks?.[k] && <span className={`tag check-${d.checks[k].status}`} title={[d.checks[k].against, d.checks[k].where, d.checks[k].says, d.checks[k].result].filter(Boolean).join('. ')}>{d.checks[k].label}</span>}</td>
              <td className="source">{v.source}{v.note ? ` ${v.note}` : ''}</td></tr>))}</tbody></table>
      </div>
      <p className="note">Checked means read in the source by hand; checked against the database means rebuilt from epireview or epiparameterDB with identical results; unverified means cited but not yet checked. Hover a status for details, and see docs/VALUE_CHECKS.md.</p>
      {d.severity_by_age && <p className="note"><strong>Deaths by age.</strong> {d.severity_by_age[3]}</p>}
      <p className="actions">
        <a className="button" href={`#/population${q}`}>Simulate a population</a>
        {d.person_to_person && <a className="button" href={`#/pandemic${q}`}>Run a world pandemic</a>}
      </p>
    </>)
}

export default function DiseasesPage({ query }: { query: URLSearchParams }) {
  const { data, error } = useLoad(() => once<Diseases>('/diseases'), [])
  const [key, setKey] = useState(query.get('disease') ?? 'covid_ancestral')
  const [find, setFind] = useState('')
  const list = useMemo(() => (data?.diseases ?? []).filter((d) =>
    `${d.name} ${d.pathogen} ${d.route}`.toLowerCase().includes(find.toLowerCase())), [data, find])
  if (error) return <Problem>{error}</Problem>
  if (!data) return <p>Loading the catalogue…</p>
  const chosen = data.diseases.find((d) => d.key === key) ?? list[0]
  return (
    <>
      <header className="head"><h1>Diseases</h1>
        <p>{data.diseases.length} diseases, each value with the source it came from. Everything here can be changed in a simulation.</p></header>
      <p className="warn"><strong>Read this first.</strong> {data.warning}</p>
      <div className="bench">
        <div className="controls">
          <div className="field"><label htmlFor="find">Search</label>
            <input id="find" value={find} onChange={(e) => setFind(e.target.value)} placeholder="measles, airborne, virus" /></div>
          <ul className="picker">{list.map((d) => (
            <li key={d.key}><button className={d.key === chosen?.key ? 'on' : ''} onClick={() => setKey(d.key)}>
              <strong>{d.name}</strong><span>R0 {num(d.parameters.r0?.value)} · {ROUTE[d.route] ?? d.route}</span></button></li>))}
          </ul>
        </div>
        <div className="results">{chosen ? <Detail d={chosen} /> : <p>Nothing matches that search.</p>}</div>
      </div>
    </>)
}
