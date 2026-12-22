import { useEffect, useRef, useState } from 'react'
import { once, useLoad } from '../api'
import { word } from '../format'
import { ResultView } from '../results'
import type { Models, SimResult } from '../types'
import { NumberField, Problem, Save, Select, useRun, Workbench } from '../ui'

interface Control { start: number | null; end: number | null; reduction: number | null }

export default function Simulate() {
  const models = useLoad(() => once<Models>('/models'), [])
  const [model, setModel] = useState('seir')
  const [params, setParams] = useState<Record<string, number | null>>({})
  const [s, set] = useState({ population: 100000 as number | null, initial_infected: 10 as number | null,
    immune: 0 as number | null, days: 180 as number | null, runs: 100 as number | null, seed: 1 as number | null })
  const [solver, setSolver] = useState('dopri5')
  const [controls, setControls] = useState<Control[]>([])
  const run = useRun<SimResult>('simulate')
  const m = models.data?.models.find((x) => x.key === model)
  const submit = () => run.go({
    model, population: s.population, initial_infected: s.initial_infected, immune_fraction: (s.immune ?? 0) / 100,
    days: s.days, stochastic_runs: s.runs, seed: s.seed, solver,
    params: Object.fromEntries((m?.parameters ?? []).map((p) => [p.name, params[p.name] === undefined ? p.default : params[p.name]])),
    interventions: controls.map((c) => ({ start: c.start, end: c.end, reduction: c.reduction === null ? null : c.reduction / 100 })),
  })
  const started = useRef(false)
  useEffect(() => { if (m && !started.current) { started.current = true; void submit() } })
  if (models.error) return <Problem>{models.error}</Problem>
  if (!m) return <p>Loading models…</p>
  const edit = (i: number, c: Partial<Control>) => setControls(controls.map((x, k) => (k === i ? { ...x, ...c } : x)))
  return (
    <Workbench title="Simulate an outbreak" intro="Choose a model and its assumptions, and see what follows from them."
      busy={run.busy} onRun={submit} action="Run simulation" error={run.error}
      controls={<>
        <Select label="Model" value={model} onChange={(k) => setModel(k)} options={models.data!.models.map((x) => [x.key, x.name])} hint={m.description} />
        <details><summary>What this model assumes</summary><ul>{m.assumptions.map((a) => <li key={a}>{a}</li>)}</ul></details>
        <fieldset><legend>Disease</legend>
          {m.parameters.map((p) => <NumberField key={`${model}-${p.name}`} label={word(p.name)} unit={p.unit || undefined} hint={p.description}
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
