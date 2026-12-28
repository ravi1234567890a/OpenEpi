import { useEffect, useRef, useState } from 'react'
import { call, once, useLoad } from '../api'
import { word } from '../format'
import { ResultView } from '../results'
import type { Countries, ModelInfo, Models, SimResult } from '../types'
import { Check, NumberField, Problem, Save, Select, useRun, Workbench } from '../ui'

interface Control { start: number | null; end: number | null; reduction: number | null }
interface Region { name: string; share: number | null; response: number | null }
interface Structure {
  latent_stages: number | null; infectious_stages: number | null; waning: boolean; hospitals: boolean
  vaccination: boolean; behaviour: boolean; seasonality: boolean
  ages: boolean; country: string; survey: string; regions: Region[]; travel_share: number | null
}
const PLAIN: Structure = { latent_stages: 1, infectious_stages: 1, waning: false, hospitals: false, vaccination: false,
  behaviour: false, seasonality: false, ages: false, country: 'USA', survey: 'All', regions: [], travel_share: 2 }
const FEATURES: [keyof Structure, string, string][] = [
  ['hospitals', 'Hospitals and beds', 'Wards and intensive care with a limited number of beds.'],
  ['vaccination', 'Vaccination campaign', 'Doses during a set period, with protection that fades.'],
  ['waning', 'Immunity fades', 'People who recovered become susceptible again.'],
  ['behaviour', 'People respond to cases', 'Contacts fall when many people are ill.'],
  ['seasonality', 'Seasons', 'Transmission rises and falls once a year.'],
]

/** The structure part of a simulation request, or undefined when nothing is added. */
function structureSpec(st: Structure) {
  const plain = st.latent_stages === 1 && st.infectious_stages === 1 && !st.ages && st.regions.length === 0
    && FEATURES.every(([k]) => !st[k])
  if (plain) return undefined
  return {
    latent_stages: st.latent_stages, infectious_stages: st.infectious_stages, waning: st.waning, hospitals: st.hospitals,
    vaccination: st.vaccination, behaviour: st.behaviour, seasonality: st.seasonality,
    ages: st.ages ? { country: st.country, survey: st.survey } : null,
    regions: st.regions.map((r) => ({ name: r.name, share: r.share, response: r.response === null ? null : r.response / 100 })),
    travel_share: st.travel_share === null ? null : st.travel_share / 100,
  }
}

export default function Simulate() {
  const models = useLoad(() => once<Models>('/models'), [])
  const [model, setModel] = useState('seir')
  const [params, setParams] = useState<Record<string, number | null>>({})
  const [s, set] = useState({ population: 100000 as number | null, initial_infected: 10 as number | null,
    immune: 0 as number | null, days: 180 as number | null, runs: 100 as number | null, seed: 1 as number | null })
  const [solver, setSolver] = useState('dopri5')
  const [controls, setControls] = useState<Control[]>([])
  const [st, setSt] = useState<Structure>(PLAIN)
  const [built, setBuilt] = useState<{ spec: string; model?: ModelInfo; error?: string }>({ spec: '' })
  const world = useLoad(() => once<Countries>('/countries'), [])
  const options = useLoad(() => once<{ surveys: string[]; contact_source: { name: string; license: string } }>('/structure'), [])
  const run = useRun<SimResult>('simulate')
  const base = models.data?.models.find((x) => x.key === model)
  const structure = structureSpec(st)
  const wanted = structure ? JSON.stringify({ model, structure }) : ''
  useEffect(() => {
    if (!wanted || wanted === built.spec) return
    let live = true
    call<ModelInfo>('/structure', 'POST', JSON.parse(wanted)).then(
      (b) => live && setBuilt({ spec: wanted, model: b }), (e: Error) => live && setBuilt({ spec: wanted, error: e.message }))
    return () => { live = false }
  }, [wanted, built.spec])
  const m = structure ? (built.spec === wanted && built.model ? { ...base!, ...built.model } : undefined) : base
  const submit = () => run.go({
    model, structure, population: s.population, initial_infected: s.initial_infected, immune_fraction: (s.immune ?? 0) / 100,
    days: s.days, stochastic_runs: s.runs, seed: s.seed, solver,
    params: Object.fromEntries((m?.parameters ?? []).map((p) => [p.name, params[p.name] === undefined ? p.default : params[p.name]])),
    interventions: controls.map((c) => ({ start: c.start, end: c.end, reduction: c.reduction === null ? null : c.reduction / 100 })),
  })
  const started = useRef(false)
  useEffect(() => { if (m && !started.current) { started.current = true; void submit() } })
  if (models.error) return <Problem>{models.error}</Problem>
  if (!base) return <p>Loading models…</p>
  if (!m) return <p>{built.error ? <Problem>{built.error} <button type="button" onClick={() => setSt(PLAIN)}>Remove the additions</button></Problem> : 'Building the model…'}</p>
  const region = (i: number, r: Partial<Region>) => setSt({ ...st, regions: st.regions.map((x, k) => (k === i ? { ...x, ...r } : x)) })
  const edit = (i: number, c: Partial<Control>) => setControls(controls.map((x, k) => (k === i ? { ...x, ...c } : x)))
  return (
    <Workbench title="Simulate an outbreak" intro="Choose a model and its assumptions, and see what follows from them."
      busy={run.busy} onRun={submit} action="Run simulation" error={run.error}
      controls={<>
        <Select label="Model" value={model} onChange={(k) => setModel(k)} options={models.data!.models.map((x) => [x.key, x.name])} hint={m.description} />
        <details><summary>What this model assumes</summary><ul>{m.assumptions.map((a) => <li key={a}>{a}</li>)}</ul></details>
        <fieldset><legend>Add to the model</legend>
          <NumberField label="Steps in the latent stage" integer min={1} max={10} value={st.latent_stages} onChange={(v) => setSt({ ...st, latent_stages: v })}
            hint="More steps make the stage length less variable (a gamma shape). 1 is the usual exponential." />
          <NumberField label="Steps in the infectious stage" integer min={1} max={10} value={st.infectious_stages} onChange={(v) => setSt({ ...st, infectious_stages: v })} />
          {FEATURES.map(([k, label]) => <Check key={k} label={label} value={st[k] as boolean} onChange={(v) => setSt({ ...st, [k]: v })} />)}
          <Check label="Split by age (eight ten-year bands)" value={st.ages} onChange={(v) => setSt({ ...st, ages: v })} />
          {st.ages && <>
            <Select label="Country's ages" value={st.country} onChange={(v) => setSt({ ...st, country: v })}
              options={(world.data?.countries ?? [{ code: 'USA', name: 'United States' }]).map((c) => [c.code, c.name] as [string, string])} />
            <Select label="Contacts measured in" value={st.survey} onChange={(v) => setSt({ ...st, survey: v })}
              options={(options.data?.surveys ?? ['All']).map((x) => [x, x === 'All' ? 'All eight POLYMOD countries' : x] as [string, string])}
              hint={options.data ? `${options.data.contact_source.name}, ${options.data.contact_source.license}.` : undefined} />
          </>}
          <p className="hint">Regions linked by travel{st.regions.length ? '' : ': none'}</p>
          {st.regions.map((r, i) => <div className="row" key={i}>
            <label>Name <input value={r.name} maxLength={40} onChange={(e) => region(i, { name: e.target.value })} /></label>
            <NumberField label="Share of people" min={0} value={r.share} onChange={(v) => region(i, { share: v })} />
            <NumberField label="Follows measures" unit="%" min={0} max={100} value={r.response} onChange={(v) => region(i, { response: v })} />
            <button type="button" className="quiet" aria-label={`Remove region ${r.name}`} onClick={() => setSt({ ...st, regions: st.regions.filter((_, k) => k !== i) })}>Remove</button>
          </div>)}
          {st.regions.length > 0 && <NumberField label="Time spent in other regions" unit="%" min={0} max={100} value={st.travel_share} onChange={(v) => setSt({ ...st, travel_share: v })} />}
          {st.regions.length < 12 && <button type="button" onClick={() => setSt({ ...st, regions: st.regions.length
            ? [...st.regions, { name: `Region ${st.regions.length + 1}`, share: 1, response: 100 }]
            : [{ name: 'Region 1', share: 1, response: 100 }, { name: 'Region 2', share: 1, response: 100 }] })}>Add a region</button>}
        </fieldset>
        <fieldset><legend>Disease</legend>
          {m.parameters.map((p) => <NumberField key={`${m.key}-${p.name}`} label={word(p.name)} unit={p.unit || undefined} hint={p.description}
            min={0} value={params[p.name] === undefined ? p.default : params[p.name]} onChange={(v) => setParams({ ...params, [p.name]: v })} />)}
        </fieldset>
        <fieldset><legend>Population</legend>
          <NumberField label="People" min={10} max={1e10} value={s.population} onChange={(v) => set({ ...s, population: v })} />
          <NumberField label="Infected at the start" min={0} value={s.initial_infected} onChange={(v) => set({ ...s, initial_infected: v })} />
          {m.compartments.includes('R') && <NumberField label="Already immune" unit="%" min={0} max={100} value={s.immune} onChange={(v) => set({ ...s, immune: v })} />}
        </fieldset>
        <fieldset><legend>Control measures</legend>
          {controls.map((c, i) => <div className="row" key={i}>
            <NumberField label="From day" min={0} value={c.start} onChange={(v) => edit(i, { start: v })} />
            <NumberField label="To day" min={0} value={c.end} onChange={(v) => edit(i, { end: v })} />
            <NumberField label="Cut" unit="%" min={0} max={100} value={c.reduction} onChange={(v) => edit(i, { reduction: v })} />
            <button type="button" className="quiet" aria-label={`Remove measure ${i + 1}`} onClick={() => setControls(controls.filter((_, k) => k !== i))}>Remove</button>
          </div>)}
          {controls.length < 10 && <button type="button" onClick={() => setControls([...controls, { start: 30, end: 90, reduction: 40 }])}>Add a measure</button>}
        </fieldset>
        <fieldset><legend>Simulation</legend>
          <NumberField label="Days" integer min={2} max={3650} value={s.days} onChange={(v) => set({ ...s, days: v })} />
          <NumberField label="Random runs" integer min={0} max={500} value={s.runs} onChange={(v) => set({ ...s, runs: v })} hint="Shows how much chance matters. 0 turns it off." />
          <NumberField label="Random seed" integer min={0} value={s.seed} onChange={(v) => set({ ...s, seed: v })} />
          <Select label="Solver" value={solver} onChange={setSolver} options={[['dopri5', 'Adaptive Runge-Kutta 5(4)'], ['rk4', 'Fixed-step Runge-Kutta 4'], ['euler', 'Euler'], ['lsoda', 'LSODA (SciPy)']]} />
        </fieldset>
      </>}>
      {run.result ? <><ResultView r={run.result} /><Save kind="simulate" spec={run.spec} /></> : !run.error && <p>Running…</p>}
    </Workbench>)
}
