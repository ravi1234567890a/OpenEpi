import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import { once, useLoad } from '../api'
import { DiseasePicker } from '../DiseasePicker'
import { day, num } from '../format'
import { ResultView } from '../results'
import type { Countries, PandemicResult } from '../types'
import { Check, NumberField, Save, Select, useRun, Workbench } from '../ui'

const Globe = lazy(() => import('../SpreadGlobe'))

function Spread({ r, places }: { r: PandemicResult; places: Countries['countries'] }) {
  const [i, setI] = useState(0)
  const [playing, setPlaying] = useState(false)
  const at = useRef(0)
  at.current = i
  const step = Math.max(1, Math.round(r.dates.length / 180))
  useEffect(() => {
    if (!playing) return
    const t = setInterval(() => {
      if (at.current + step >= r.dates.length) setPlaying(false)
      else setI(at.current + step)
    }, 90)
    return () => clearInterval(t)
  }, [playing, r.dates.length, step])
  const byCode = new Map(r.countries.map((c) => [c.code, c]))
  const shown = places.filter((p) => byCode.has(p.code))
  // New infections per 100,000 people on the day being shown, from each country's own curve.
  const values = shown.map((p) => {
    const c = byCode.get(p.code)!
    const total = c.infections || 1
    const curve = r.daily_by_country[p.code]
    const today = curve ? curve[i] : (c.arrival_day >= 0 && i >= c.arrival_day
      ? total * Math.exp(-Math.abs(i - c.peak_day) / 30) / 30 : 0)
    return (1e5 * today) / Math.max(c.population, 1)
  })
  const top = Math.max(50, ...values)
  return (
    <figure className="plot spread">
      <figcaption><h3>How it spreads</h3></figcaption>
      <p className="note">New infections per 100,000 people each day. Bars grow as the wave arrives.</p>
      <div className="globe small">
        <Suspense fallback={<p className="on-dark">Loading the globe…</p>}>
          <Globe places={shown.map((p) => ({ name: p.name, lat: p.lat, lon: p.lon }))} values={values} top={top} unit="per 100,000" />
        </Suspense>
        <div className="time">
          <button onClick={() => { if (at.current + step >= r.dates.length) setI(0); setPlaying(!playing) }}>{playing ? 'Pause' : 'Play'}</button>
          <input type="range" min={0} max={r.dates.length - 1} value={i} aria-label="Day" aria-valuetext={day(r.dates[i])}
            onChange={(e) => { setPlaying(false); setI(Number(e.target.value)) }} />
          <output>{day(r.dates[i])} · {num(r.infections[i])} new infections</output>
        </div>
      </div>
    </figure>)
}

export default function Pandemic({ query }: { query: URLSearchParams }) {
  const world = useLoad(() => once<Countries>('/countries'), [])
  const [disease, setDisease] = useState(query.get('disease') ?? 'covid_ancestral')
  const [overrides, setOverrides] = useState<Record<string, number | null>>({})
  const [start, setStart] = useState('2027-03-01')
  const [from, setFrom] = useState('CHN')
  const [s, set] = useState<Record<string, number | null>>({
    days: 540, seed_infections: 100, travel: 0.15, seasonality: 15, reporting: 30, seed: 1 })
  const [trigger, setTrigger] = useState({ on: true, cases: 50 as number | null, reduction: 40 as number | null, duration: 60 as number | null, afterwards: 0 as number | null })
  const [split, setSplit] = useState({ codes: [] as string[], cities: 5 as number | null, domestic: 1 as number | null })
  const [vax, setVax] = useState({ on: false, start: 120 as number | null, rate: 0.4 as number | null, efficacy: 80 as number | null, allocation: 'even' as 'even' | 'rich_first' })
  const run = useRun<PandemicResult>('pandemic')
  const f = (k: string, label: string, min: number, max: number, unit?: string, hint?: string, integer?: boolean) =>
    <NumberField label={label} unit={unit} hint={hint} min={min} max={max} integer={integer} value={s[k]} onChange={(v) => set({ ...s, [k]: v })} />
  const submit = () => run.go({
    disease, overrides, start, days: s.days, seed_country: from, seed_infections: s.seed_infections,
    travel_rate: (s.travel ?? 0) / 100, seasonality: (s.seasonality ?? 0) / 100,
    reporting: (s.reporting ?? 1) / 100, seed: s.seed,
    split: split.codes, cities_per_country: split.cities, domestic_travel: (split.domestic ?? 0) / 100,
    trigger: trigger.on ? { cases_per_100k: trigger.cases, reduction: (trigger.reduction ?? 0) / 100, duration: trigger.duration, afterwards: (trigger.afterwards ?? 0) / 100 } : null,
    rollout: vax.on ? { start_day: vax.start, doses_per_day: (vax.rate ?? 0) / 100, efficacy: (vax.efficacy ?? 0) / 100, allocation: vax.allocation } : null,
  })
  return (
    <Workbench title="Run a pandemic" intro="Start an outbreak anywhere in the world on any date, and watch it travel along real flight routes."
      busy={run.busy} onRun={submit} action="Run pandemic" error={run.error ?? world.error}
      controls={<>
        <DiseasePicker value={disease} onChange={setDisease} overrides={overrides} onOverride={setOverrides} personToPerson />
        <fieldset><legend>Where it starts</legend>
          <Select label="First country" value={from} onChange={setFrom} options={(world.data?.countries ?? []).map((c) => [c.code, c.name])} />
          <div className="field"><label htmlFor="start">Start date</label>
            <input id="start" type="date" value={start} min="2024-01-01" max="2080-12-31" onChange={(e) => setStart(e.target.value)} />
            <small>Any date, including years from now. Population ages follow UN projections for that year.</small></div>
          {f('seed_infections', 'Infected at the start', 1, 1000000, undefined, undefined, true)}
          {f('days', 'Days to run', 30, 3650, undefined, undefined, true)}
        </fieldset>
        <fieldset><legend>Travel and season</legend>
          {f('travel', 'People flying abroad each day', 0, 5, '%', 'Spread between countries follows real airline routes.')}
          {f('seasonality', 'Seasonal swing', 0, 90, '%')}
          {f('reporting', 'Share of cases reported', 1, 100, '%', 'Only affects when measures are triggered.')}
        </fieldset>
        <fieldset><legend>Cities inside countries</legend>
          <p className="hint">Split up to 20 countries into their largest cities and the rest of the country. Each place then mixes and triggers measures on its own, and flights arrive through the cities.</p>
          {split.codes.map((c) => <div className="row" key={c}><span>{world.data?.countries.find((x) => x.code === c)?.name ?? c}</span>
            <button type="button" className="quiet" aria-label={`Stop splitting ${c}`} onClick={() => setSplit({ ...split, codes: split.codes.filter((x) => x !== c) })}>Remove</button></div>)}
          {split.codes.length < 20 && <Select label="Add a country to split" value="" onChange={(c) => c && setSplit({ ...split, codes: [...split.codes, c] })}
            options={[['', 'Choose…'], ...(world.data?.countries ?? []).filter((c) => !split.codes.includes(c.code)).map((c) => [c.code, c.name] as [string, string])]} />}
          {split.codes.length > 0 && <>
            <NumberField label="Cities per country" integer min={1} max={10} value={split.cities} onChange={(cities) => setSplit({ ...split, cities })} />
            <NumberField label="People travelling within the country each day" unit="%" min={0} max={20} value={split.domestic} onChange={(domestic) => setSplit({ ...split, domestic })} /></>}
        </fieldset>
        <fieldset><legend>Measures countries take</legend>
          <Check label="Act when cases rise" value={trigger.on} onChange={(on) => setTrigger({ ...trigger, on })} />
          {trigger.on && <>
            <NumberField label="Trigger at weekly cases per 100,000" min={0.1} max={100000} value={trigger.cases} onChange={(cases) => setTrigger({ ...trigger, cases })} />
            <NumberField label="Cut in transmission" unit="%" min={0} max={95} value={trigger.reduction} onChange={(reduction) => setTrigger({ ...trigger, reduction })} />
            <NumberField label="Measures last" unit="days" min={1} max={1825} value={trigger.duration} onChange={(duration) => setTrigger({ ...trigger, duration })} integer />
            <NumberField label="Lasting change afterwards" unit="%" min={0} max={95} value={trigger.afterwards} onChange={(afterwards) => setTrigger({ ...trigger, afterwards })} /></>}
        </fieldset>
        <fieldset><legend>Vaccination</legend>
          <Check label="Roll out a vaccine" value={vax.on} onChange={(on) => setVax({ ...vax, on })} />
          {vax.on && <>
            <NumberField label="First doses on day" min={0} max={3650} value={vax.start} onChange={(start) => setVax({ ...vax, start })} integer />
            <NumberField label="World doses each day" unit="% of people" min={0} max={5} value={vax.rate} onChange={(rate) => setVax({ ...vax, rate })} />
            <NumberField label="Protection given" unit="%" min={0} max={100} value={vax.efficacy} onChange={(efficacy) => setVax({ ...vax, efficacy })} />
            <Select label="Who gets them first" value={vax.allocation} onChange={(allocation) => setVax({ ...vax, allocation })}
              options={[['even', 'Every country the same share'], ['rich_first', 'Richer countries first']]} /></>}
        </fieldset>
        {f('seed', 'Random seed', 0, 4294967295, undefined, undefined, true)}
      </>}>
      {run.busy && <p role="status">Running every country day by day…</p>}
      {run.result ? <>
        <Spread r={run.result} places={world.data?.countries ?? []} />
        <ResultView r={run.result} />
        <Save kind="pandemic" spec={run.spec} />
      </> : !run.busy && !run.error && <p className="empty">Ready. Choose <strong>Run pandemic</strong>.</p>}
    </Workbench>)
}
