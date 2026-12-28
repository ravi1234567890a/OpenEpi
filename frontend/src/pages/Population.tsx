import { useEffect, useState } from 'react'
import { once, useLoad } from '../api'
import { DiseasePicker } from '../DiseasePicker'
import { ResultView } from '../results'
import type { Countries, PopulationResult } from '../types'
import { Check, NumberField, Save, Select, useRun, Workbench } from '../ui'

interface Policy { start: number | null; end: number | null; closeSchools: boolean; closeWork: boolean; neighbourhood: number | null; isolation: number | null; city: string }
const NEW: Policy = { start: 30, end: 120, closeSchools: true, closeWork: false, neighbourhood: 30, isolation: 50, city: 'all' }
interface City { name: string; share: number | null }

export default function Population({ query }: { query: URLSearchParams }) {
  const world = useLoad(() => once<Countries>('/countries'), [])
  const [disease, setDisease] = useState(query.get('disease') ?? 'covid_ancestral')
  const [overrides, setOverrides] = useState<Record<string, number | null>>({})
  const [s, set] = useState<Record<string, number | null>>({
    people: 100000, year: 2025, days: 240, initial_infections: 50, imported_per_day: 0,
    class_size: 25, workplace_size: 20, neighbourhood_size: 500, employment: 72,
    household_size: null, seasonality: 0, runs: 3, seed: 1,
  })
  const [country, setCountry] = useState('USA')
  const [policies, setPolicies] = useState<Policy[]>([])
  const [cities, setCities] = useState<City[]>([])
  const [town, setTown] = useState({ commuting: 5 as number | null, start: 'all', behaviour: false, threshold: 1 as number | null })
  const [vax, setVax] = useState({ on: false, start: 60 as number | null, rate: 0.5 as number | null, efficacy: 80 as number | null, oldest: true })
  const run = useRun<PopulationResult>('population')
  useEffect(() => { if (query.get('disease')) setDisease(query.get('disease')!) }, [query])
  const f = (k: string, label: string, min: number, max: number, unit?: string, hint?: string, integer?: boolean) =>
    <NumberField label={label} unit={unit} hint={hint} min={min} max={max} integer={integer}
      value={s[k]} onChange={(v) => set({ ...s, [k]: v })} />
  const edit = (i: number, p: Partial<Policy>) => setPolicies(policies.map((x, k) => (k === i ? { ...x, ...p } : x)))
  const submit = () => run.go({
    disease, overrides, country, year: s.year, people: s.people, days: s.days,
    initial_infections: s.initial_infections, imported_per_day: s.imported_per_day,
    class_size: s.class_size, workplace_size: s.workplace_size,
    neighbourhood_size: s.neighbourhood_size, employment: (s.employment ?? 0) / 100,
    household_size: s.household_size, seasonality: s.seasonality, runs: s.runs, seed: s.seed,
    policies: policies.map((p) => ({
      start: p.start, end: p.end,
      closures: [...(p.closeSchools ? ['classroom'] : []), ...(p.closeWork ? ['workplace'] : [])],
      reductions: { neighbourhood: (p.neighbourhood ?? 0) / 100 },
      isolation: (p.isolation ?? 0) / 100,
      cities: p.city === 'all' ? [] : [Number(p.city)],
    })),
    cities: cities.map((c) => ({ name: c.name, share: c.share })), commuting: (town.commuting ?? 0) / 100,
    seed_city: cities.length && town.start !== 'all' ? Number(town.start) : null,
    behaviour_threshold: town.behaviour ? (town.threshold ?? 0) / 100 : null,
    vaccination: vax.on ? { start: vax.start, doses_per_day: (vax.rate ?? 0) / 100, efficacy: (vax.efficacy ?? 0) / 100, oldest_first: vax.oldest } : null,
  })
  return (
    <Workbench title="Follow every person" intro="Build a population with real households, classrooms and workplaces, then watch an infection move through it person by person."
      busy={run.busy} onRun={submit} action="Run simulation" error={run.error ?? world.error}
      controls={<>
        <DiseasePicker value={disease} onChange={setDisease} overrides={overrides} onOverride={setOverrides} />
        <fieldset><legend>Where and when</legend>
          <Select label="Country" value={country} onChange={setCountry}
            options={(world.data?.countries ?? []).map((c) => [c.code, c.name])}
            hint="Sets the age structure and household sizes." />
          {f('year', 'Year', 2024, 2080, undefined, 'Population ages are projected to this year.', true)}
          {f('people', 'People', 1000, 5000000, undefined, 'Each one is tracked separately. A million takes about a minute per run.', true)}
          {f('household_size', 'Average household size', 1.1, 12, undefined, 'Leave empty to use the country value.')}
        </fieldset>
        <fieldset><legend>How people meet</legend>
          {f('class_size', 'Class size', 2, 200, undefined, undefined, true)}
          {f('workplace_size', 'Workplace size', 2, 1000, undefined, undefined, true)}
          {f('neighbourhood_size', 'Neighbourhood size', 10, 5000, undefined, undefined, true)}
          {f('employment', 'Adults in work', 0, 100, '%')}
          <Check label="People cut contacts when many are ill" value={town.behaviour} onChange={(behaviour) => setTown({ ...town, behaviour })} />
          {town.behaviour && <NumberField label="Share ill at which contacts outside the home halve" unit="%" min={0.001} max={50} value={town.threshold} onChange={(threshold) => setTown({ ...town, threshold })} />}
        </fieldset>
        <fieldset><legend>Towns and cities</legend>
          {cities.map((c, i) => <div className="row" key={i}>
            <label>Name <input value={c.name} maxLength={40} onChange={(e) => setCities(cities.map((x, k) => (k === i ? { ...x, name: e.target.value } : x)))} /></label>
            <NumberField label="Share of people" min={0} value={c.share} onChange={(share) => setCities(cities.map((x, k) => (k === i ? { ...x, share } : x)))} />
            <button type="button" className="quiet" aria-label={`Remove ${c.name}`} onClick={() => setCities(cities.length > 2 ? cities.filter((_, k) => k !== i) : [])}>Remove</button>
          </div>)}
          {cities.length > 0 && <>
            <NumberField label="Pupils and workers who travel to another city" unit="%" min={0} max={100} value={town.commuting} onChange={(commuting) => setTown({ ...town, commuting })} />
            <Select label="Infections start in" value={town.start} onChange={(start) => setTown({ ...town, start })}
              options={[['all', 'Every city'], ...cities.map((c, i) => [String(i), c.name] as [string, string])]} /></>}
          {cities.length < 50 && <button type="button" onClick={() => setCities(cities.length
            ? [...cities, { name: `City ${cities.length + 1}`, share: 1 }]
            : [{ name: 'City 1', share: 2 }, { name: 'City 2', share: 1 }])}>Add a city</button>}
        </fieldset>
        <fieldset><legend>Measures</legend>
          {policies.map((p, i) => <div className="quantity" key={i}>
            <div className="row">{[['start', 'From day'], ['end', 'To day']].map(([k, label]) =>
              <NumberField key={k} label={label} min={0} value={p[k as 'start' | 'end']}
                onChange={(v) => edit(i, { [k]: v })} />)}</div>
            <Check label="Close schools" value={p.closeSchools} onChange={(v) => edit(i, { closeSchools: v })} />
            <Check label="Close workplaces" value={p.closeWork} onChange={(v) => edit(i, { closeWork: v })} />
            <div className="row">
              <NumberField label="Cut neighbourhood contact" unit="%" min={0} max={100} value={p.neighbourhood} onChange={(v) => edit(i, { neighbourhood: v })} />
              <NumberField label="Stay home when ill" unit="%" min={0} max={100} value={p.isolation} onChange={(v) => edit(i, { isolation: v })} /></div>
            {cities.length > 0 && <Select label="Applies in" value={p.city} onChange={(city) => edit(i, { city })}
              options={[['all', 'Every city'], ...cities.map((c, k) => [String(k), c.name] as [string, string])]} />}
            <button type="button" className="quiet" onClick={() => setPolicies(policies.filter((_, k) => k !== i))}>Remove</button>
          </div>)}
          {policies.length < 8 && <button type="button" onClick={() => setPolicies([...policies, NEW])}>Add a measure</button>}
        </fieldset>
        <fieldset><legend>Vaccination</legend>
          <Check label="Run a campaign" value={vax.on} onChange={(on) => setVax({ ...vax, on })} />
          {vax.on && <>
            <NumberField label="Starts on day" min={0} value={vax.start} onChange={(start) => setVax({ ...vax, start })} />
            <NumberField label="People vaccinated each day" unit="%" min={0} max={20} value={vax.rate} onChange={(rate) => setVax({ ...vax, rate })} />
            <NumberField label="Protection given" unit="%" min={0} max={100} value={vax.efficacy} onChange={(efficacy) => setVax({ ...vax, efficacy })} />
            <Check label="Oldest first" value={vax.oldest} onChange={(oldest) => setVax({ ...vax, oldest })} /></>}
        </fieldset>
        <fieldset><legend>Run</legend>
          {f('days', 'Days', 10, 1095, undefined, undefined, true)}
          {f('initial_infections', 'Infected at the start', 1, 100000, undefined, undefined, true)}
          {f('imported_per_day', 'New arrivals infected each day', 0, 1000)}
          {f('seasonality', 'Seasonal swing', 0, 0.9, undefined, '0 is none; 0.3 means 30% more transmission in winter than average.')}
          {f('runs', 'Runs', 1, 10, undefined, 'More runs show how much chance matters.', true)}
          {f('seed', 'Random seed', 0, 4294967295, undefined, undefined, true)}
        </fieldset>
      </>}>
      {run.busy && <p role="status">Building the population and running it. A few hundred thousand people take a few seconds; millions take minutes.</p>}
      {run.result ? <><ResultView r={run.result} /><Save kind="population" spec={run.spec} /></>
        : !run.busy && !run.error && <p className="empty">Ready. Choose <strong>Run simulation</strong>.</p>}
    </Workbench>)
}
