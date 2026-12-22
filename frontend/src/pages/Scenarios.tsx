import { useState } from 'react'
import { once, useLoad } from '../api'
import { DiseasePicker } from '../DiseasePicker'
import { ScenarioView } from '../ScenarioView'
import type { Countries, ScenarioResult } from '../types'
import { Check, NumberField, Save, Select, useRun, Workbench } from '../ui'

interface Item { name: string; start: number | null; end: number | null; schools: boolean; work: number | null; other: number | null
  vaccinate: boolean; vstart: number | null; rate: number | null; efficacy: number | null; uptake: number | null; order: string }
const blank = (name: string, p: Partial<Item> = {}): Item => ({ name, start: 30, end: null, schools: false, work: 0, other: 0, vaccinate: false, vstart: 60, rate: 0.4, efficacy: 80, uptake: 80, order: 'oldest_first', ...p })
const VARY: [string, string][] = [['r0', 'R0'], ['latent_period', 'Latent period'], ['infectious_period', 'Infectious period'], ['asymptomatic_fraction', 'No symptoms'], ['immunity_years', 'Immunity'], ['cfr', 'Deaths per case']]

export default function Scenarios({ query }: { query: URLSearchParams }) {
  const world = useLoad(() => once<Countries>('/countries'), [])
  const [disease, setDisease] = useState(query.get('disease') ?? 'covid_ancestral')
  const [overrides, setOverrides] = useState<Record<string, number | null>>({})
  const [country, setCountry] = useState('GBR')
  const [start, setStart] = useState('2027-01-15')
  const [s, set] = useState<Record<string, number | null>>({ days: 365, samples: 300, seed_infections: 50, seasonality: 15, fraction: 4, delay: 7, stay: 7, beds: 250 })
  const [vary, setVary] = useState(VARY.map((v) => v[0]))
  const [items, setItems] = useState<Item[]>([blank('Close schools', { schools: true }), blank('Vaccinate, oldest first', { vaccinate: true })])
  const run = useRun<ScenarioResult>('scenarios')
  const edit = (i: number, p: Partial<Item>) => setItems(items.map((x, k) => (k === i ? { ...x, ...p } : x)))
  const f = (k: string, label: string, min: number, max: number, unit?: string, hint?: string, integer?: boolean) =>
    <NumberField label={label} unit={unit} hint={hint} min={min} max={max} integer={integer} value={s[k]} onChange={(v) => set({ ...s, [k]: v })} />
  const submit = () => run.go({
    disease, overrides, country, start, days: s.days, samples: s.samples, seed_infections: s.seed_infections, seasonality: (s.seasonality ?? 0) / 100, vary,
    hospital: { fraction: (s.fraction ?? 0) / 100, delay: s.delay, stay: s.stay, beds_per_100k: s.beds || null },
    scenarios: items.map((x) => ({
      name: x.name.trim() || 'Scenario',
      measures: x.schools || x.work || x.other ? [{ start: x.start ?? 0, end: x.end ?? undefined, classroom: x.schools ? 0 : 1,
        workplace: 1 - (x.work ?? 0) / 100, other: 1 - (x.other ?? 0) / 100 }] : [],
      vaccination: x.vaccinate ? { start: x.vstart ?? 0, doses_per_day: (x.rate ?? 0) / 100, efficacy: (x.efficacy ?? 0) / 100, order: x.order, uptake: (x.uptake ?? 0) / 100 } : undefined })),
  })
  return (
    <Workbench title="Compare responses under uncertainty" busy={run.busy} onRun={submit} action="Compare scenarios" error={run.error}
      intro="Run an outbreak many times with the disease's numbers drawn from their published ranges, under each response you define, and see how much each one helps and how sure that is."
      controls={<>
        <DiseasePicker value={disease} onChange={setDisease} overrides={overrides} onOverride={setOverrides} personToPerson />
        <fieldset><legend>Where and when</legend>
          <Select label="Country" value={country} onChange={setCountry} options={(world.data?.countries ?? []).map((c) => [c.code, c.name])} />
          <div className="field"><label htmlFor="sc-start">First infections arrive</label><input id="sc-start" value={start} onChange={(e) => setStart(e.target.value)} placeholder="YYYY-MM-DD" />
            <small>The date sets where in the seasonal cycle the outbreak begins.</small></div>
          {f('days', 'Length', 30, 1500, 'days', undefined, true)}{f('seed_infections', 'Infections at the start', 1, 1000000, 'people')}{f('seasonality', 'Seasonal swing in spread', 0, 90, '%')}
        </fieldset>
        <fieldset><legend>Uncertainty</legend>
          {f('samples', 'Draws', 1, 2000, undefined, 'More draws give steadier ranges. 300 takes about a second.', true)}
          {VARY.map(([k, n]) => <Check key={k} label={`Draw ${n.toLowerCase()} from its range`} value={vary.includes(k)} onChange={(on) => setVary(on ? [...vary, k] : vary.filter((x) => x !== k))} />)}
        </fieldset>
        <fieldset><legend>Hospitals (your assumptions)</legend>
          {f('fraction', 'Infections admitted', 0, 100, '%', 'The catalogue has no hospital figures. Set this for your disease and age mix.')}{f('delay', 'Days from infection to admission', 0, 60, 'days', undefined, true)}
          {f('stay', 'Length of stay', 1, 90, 'days', undefined, true)}{f('beds', 'Beds available', 0, 5000, 'per 100,000', 'Leave empty for no capacity line.')}
        </fieldset>
        <fieldset><legend>Responses to compare with doing nothing</legend>
          {items.map((x, i) => (
            <div className="scenario" key={i}>
              <div className="field"><label htmlFor={`n${i}`}>Name</label><input id={`n${i}`} value={x.name} maxLength={80} onChange={(e) => edit(i, { name: e.target.value })} /></div>
              <div className="row">
                <NumberField label="Starts" unit="day" integer min={0} max={3650} value={x.start} onChange={(v) => edit(i, { start: v })} />
                <NumberField label="Ends" unit="day" integer min={1} max={3650} value={x.end} placeholder="never" onChange={(v) => edit(i, { end: v })} />
              </div>
              <Check label="Schools closed" value={x.schools} onChange={(v) => edit(i, { schools: v })} />
              <div className="row"><NumberField label="Less work contact" unit="%" min={0} max={100} value={x.work} onChange={(v) => edit(i, { work: v })} />
                <NumberField label="Less contact everywhere" unit="%" min={0} max={100} value={x.other} onChange={(v) => edit(i, { other: v })} /></div>
              <Check label="Vaccinate" value={x.vaccinate} onChange={(v) => edit(i, { vaccinate: v })} />
              {x.vaccinate && <>
                <div className="row"><NumberField label="Starts" unit="day" integer min={0} max={3650} value={x.vstart} onChange={(v) => edit(i, { vstart: v })} />
                  <NumberField label="Offered each day" unit="% of people" min={0.001} max={5} value={x.rate} onChange={(v) => edit(i, { rate: v })} /></div>
                <div className="row"><NumberField label="Protects" unit="%" min={0} max={100} value={x.efficacy} onChange={(v) => edit(i, { efficacy: v })} />
                  <NumberField label="Accept it, at most" unit="%" min={1} max={100} value={x.uptake} onChange={(v) => edit(i, { uptake: v })} /></div>
                <Select label="Who first" value={x.order} onChange={(v) => edit(i, { order: v })}
                  options={[['oldest_first', 'Oldest first'], ['youngest_first', 'Youngest first'], ['adults_first', 'Working-age adults, then older, then children'], ['everyone', 'Everyone at once']]} /></>}
              <button type="button" className="quiet" onClick={() => setItems(items.filter((_, k) => k !== i))}>Remove</button>
            </div>))}
          {items.length < 8 && <button type="button" onClick={() => setItems([...items, blank(`Response ${items.length + 1}`)])}>Add a response</button>}
        </fieldset>
      </>}>
      {run.result ? <><ScenarioView r={run.result} /><Save kind="scenarios" spec={run.spec} /></>
        : !run.busy && <p className="empty">Two responses are set up. Change them, then choose <strong>Compare scenarios</strong>.</p>}
    </Workbench>)
}
