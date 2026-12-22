import { useEffect, useState } from 'react'
import { once, useLoad } from '../api'
import { DatasetSelect } from '../DatasetSelect'
import { ResultView } from '../results'
import type { Dataset, ForecastResult, RtResult } from '../types'
import { Check, NumberField, Save, useRun, Workbench } from '../ui'

const METHODS: [string, string][] = [['persistence', 'Persistence: no change from the latest count'], ['persistence_ratio', 'Scaled persistence: the same, with ranges in proportion to the count'],
  ['trend', 'Trend: recent growth continues'],
  ['sir', 'SIR model'], ['seir', 'SEIR model']]

export default function Forecast({ query }: { query: URLSearchParams }) {
  const [dataset, setDataset] = useState(query.get('dataset') ?? 'covid:Germany')
  const d = useLoad(() => once<Dataset>(`/datasets/${encodeURIComponent(dataset)}`), [dataset]).data
  const [methods, setMethods] = useState(METHODS.map((m) => m[0]))
  const [s, set] = useState<Record<string, number | null>>({ first_origin: 30, every: 8, horizon: 4, infectious_period: 5, latent_period: 3 })
  const run = useRun<ForecastResult>('forecast')
  useEffect(() => {
    if (!d) return
    const n = d.counts.length
    set((x) => ({ ...x, first_origin: n > 100 ? 30 : Math.max(6, Math.round(n / 4)), every: Math.max(1, Math.round(n / 20)) }))
  }, [d])
  const unit = d?.interval === 7 ? 'weeks' : 'days'
  const f = (k: string, label: string, min: number, max: number, u?: string, hint?: string) =>
    <NumberField label={label} unit={u} hint={hint} min={min} max={max} value={s[k]} onChange={(v) => set({ ...s, [k]: v })} />
  return (
    <Workbench title="Test forecasts against what happened" intro="Forecast from many past dates using only what was known then, and score every forecast."
      busy={run.busy || !d} onRun={() => run.go({ dataset, methods, ...s })} action="Test forecasts" error={run.error}
      controls={<>
        <DatasetSelect value={dataset} onChange={setDataset} only="incidence" />
        <fieldset><legend>Methods</legend>{METHODS.map(([k, n]) => <Check key={k} label={n} value={methods.includes(k)}
          onChange={(on) => setMethods(METHODS.map((m) => m[0]).filter((m) => (m === k ? on : methods.includes(m))))} />)}
          <p className="note">With two or more, their middle value is scored too, as “Combined”.</p></fieldset>
        <fieldset><legend>Forecast dates</legend>
          {f('first_origin', 'Start after', 6, 1000, 'observations')}{f('every', 'Then every', 1, 52, unit)}{f('horizon', 'Look ahead', 1, 8, unit)}</fieldset>
        <fieldset><legend>Assumed by SIR and SEIR</legend>
          {f('infectious_period', 'Infectious period', 0.5, 60, 'days')}{f('latent_period', 'Latent period', 0.2, 60, 'days', 'SEIR only.')}</fieldset>
      </>}>
      {run.result ? <><ResultView r={run.result} /><Save kind="forecast" spec={run.spec} /></>
        : !run.busy && <p className="empty">The settings are ready to use. Choose <strong>Test forecasts</strong> to start.</p>}
    </Workbench>)
}

export function RtPage({ query }: { query: URLSearchParams }) {
  const [dataset, setDataset] = useState(query.get('dataset') ?? 'sars_canada_2003')
  const [s, set] = useState<Record<string, number | null>>({ mean_serial_interval: 8.4, sd_serial_interval: 3.8, window: 7 })
  const run = useRun<RtResult>('rt')
  const f = (k: string, label: string, min: number, max: number, hint?: string) =>
    <NumberField label={label} unit="days" hint={hint} min={min} max={max} value={s[k]} onChange={(v) => set({ ...s, [k]: v })} />
  return (
    <Workbench title="Track transmission over time" intro="Estimate how many people each case went on to infect, day by day, without assuming a full epidemic model."
      busy={run.busy} onRun={() => run.go({ dataset, ...s })} action="Estimate R" error={run.error}
      controls={<>
        <DatasetSelect value={dataset} onChange={setDataset} only="daily" />
        <fieldset><legend>Time between a case and those they infect</legend>
          {f('mean_serial_interval', 'Average', 0.5, 60, '8.4 is a published estimate for SARS (Lipsitch et al. 2003). Change it for other diseases.')}
          {f('sd_serial_interval', 'Standard deviation', 0.1, 60)}</fieldset>
        {f('window', 'Averaging window', 1, 60, 'Longer is smoother but slower to react.')}
      </>}>
      {run.result ? <><ResultView r={run.result} /><Save kind="rt" spec={run.spec} /></>
        : !run.busy && <p className="empty">The settings are ready to use. Choose <strong>Estimate R</strong> to start.</p>}
    </Workbench>)
}
