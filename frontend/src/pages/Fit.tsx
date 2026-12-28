import { useEffect, useMemo, useState } from 'react'
import { once, useLoad } from '../api'
import { DatasetSelect } from '../DatasetSelect'
import { word } from '../format'
import { ResultView } from '../results'
import type { Dataset, FitResult, Models } from '../types'
import { Check, NumberField, Problem, Save, Select, useRun, Workbench } from '../ui'

interface Row { free: boolean; value: number | null; low: number | null; high: number | null }
type Rows = Record<string, Row>
const est = (low: number, high: number): Row => ({ free: true, value: null, low, high })
const fix = (value: number): Row => ({ free: false, value, low: null, high: null })

/** Sensible starting settings; the model's own ranges fill in the rest. */
function defaults(d: Dataset, params: { name: string; default: number; low: number; high: number }[]): Rows {
  const r: Rows = {}
  for (const p of params) r[p.name] = p.name === 'beta' ? est(0.02, 5) : fix(p.default)
  r.population = fix(d.population)
  r.initial_infected = est(0.05, 200)
  r.reporting = fix(1)
  if (d.interval === 1 && r.infectious_period) r.infectious_period = est(0.5, 20)
  if (d.disease === 'Ebola') {
    if (r.infectious_period) r.infectious_period = fix(5.61)
    if (r.latent_period) r.latent_period = fix(5.3)
  }
  if (d.disease === 'Zika') { r.reporting = est(0.005, 1); if (r.latent_period) r.latent_period = fix(10) }
  if (d.disease === 'COVID-19') r.population = est(1000, d.population)
  if (d.control_day !== null) r.control_reduction = est(0, 1)
  return r
}

export default function Fit({ query }: { query: URLSearchParams }) {
  const models = useLoad(() => once<Models>('/models'), [])
  const [dataset, setDataset] = useState(query.get('dataset') ?? 'flu_school_1978')
  const [model, setModel] = useState('sir')
  const data = useLoad(() => once<Dataset>(`/datasets/${encodeURIComponent(dataset)}`), [dataset])
  const [rows, setRows] = useState<Rows>({})
  const [win, setWin] = useState<{ start: number | null; end: number | null }>({ start: 0, end: null })
  const [bayes, setBayes] = useState(true)
  const [likelihood, setLikelihood] = useState<'negbin' | 'poisson' | 'negbin_ar'>('negbin')
  const run = useRun<FitResult>('fit')
  const m = models.data?.models.find((x) => x.key === model)
  const d = data.data
  useEffect(() => {
    if (!d || !m) return
    setRows(defaults(d, m.parameters))
    // Years of waves are not one epidemic; begin with a stretch that could be.
    setWin(d.key.startsWith('covid:') ? { start: 0, end: Math.min(26, d.counts.length) } : { start: 0, end: d.counts.length })
  }, [d, m])
  const usable = useMemo(() => models.data?.models.filter((x) => d?.kind !== 'prevalence' || x.compartments.includes('I')) ?? [], [models.data, d])
  if (models.error) return <Problem>{models.error}</Problem>
  const set = (k: string, r: Partial<Row>) => setRows({ ...rows, [k]: { ...rows[k], ...r } })
  const submit = () => run.go({
    dataset, model, likelihood, bayes, start: win.start ?? 0, end: win.end,
    free: Object.fromEntries(Object.entries(rows).filter(([, r]) => r.free).map(([k, r]) => [k, { low: r.low, high: r.high }])),
    fixed: Object.fromEntries(Object.entries(rows).filter(([, r]) => !r.free).map(([k, r]) => [k, r.value])),
  })
  return (
    <Workbench title="Fit a model to real data" intro="Estimate what the data can tell you about a disease, and see what they cannot."
      busy={run.busy || !d} onRun={submit} action="Fit model" error={run.error ?? data.error}
      controls={<>
        <DatasetSelect value={dataset} onChange={setDataset} />
        {d && <p className="note">{d.notes}</p>}
        <Select label="Model" value={model} onChange={setModel} options={usable.map((x) => [x.key, x.name])} hint={m?.description} />
        <fieldset><legend>What to estimate</legend>
          {Object.entries(rows).map(([k, r]) => <div className="quantity" key={`${dataset}-${model}-${k}`}>
            <Check label={word(k)} value={r.free} onChange={(free) => set(k, free
              ? { free, low: r.low ?? (r.value ?? 1) / 10, high: r.high ?? (r.value ?? 1) * 10 } : { free, value: r.value ?? r.low })} />
            {r.free ? <div className="row"><NumberField label="Lowest" min={0} value={r.low} onChange={(low) => set(k, { low })} />
              <NumberField label="Highest" min={0} value={r.high} onChange={(high) => set(k, { high })} /></div>
              : <NumberField label="Fixed at" min={0} value={r.value} onChange={(value) => set(k, { value })} />}
          </div>)}
          <p className="note">Ticked quantities are estimated within the range. Estimating too many at once leaves none of them pinned down.</p>
        </fieldset>
        <fieldset><legend>Data and method</legend>
          <div className="row">
            <NumberField label="First observation" integer min={1} value={win.start === null ? null : win.start + 1} onChange={(v) => setWin({ ...win, start: v === null ? null : Math.max(0, v - 1) })} />
            <NumberField label="Last observation" integer min={5} max={d?.counts.length} value={win.end} onChange={(end) => setWin({ ...win, end })} /></div>
          <Select label="Noise in the counts" value={likelihood} onChange={setLikelihood}
            options={[['negbin', 'Negative binomial (allows extra noise)'], ['negbin_ar', 'Negative binomial, errors carry week to week'], ['poisson', 'Poisson']]} />
          <Check label="Also run a Bayesian fit" value={bayes} onChange={setBayes} />
        </fieldset>
      </>}>
      {run.busy && <p role="status">Fitting. This can take up to a minute for long series.</p>}
      {run.result ? <><ResultView r={run.result} /><Save kind="fit" spec={run.spec} /></>
        : !run.busy && <p className="empty">The settings are ready to use. Choose <strong>Fit model</strong> to start.</p>}
    </Workbench>)
}
