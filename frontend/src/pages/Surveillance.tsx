import { useMemo, useState } from 'react'
import { once, useLoad } from '../api'
import { DatasetSelect } from '../DatasetSelect'
import { bars, type J, lines, numbers, Panel, Parse, useTool } from '../epi'
import { num } from '../format'
import { Plot } from '../Plot'
import type { Colors } from '../theme'
import type { Dataset } from '../types'
import { NumberField, Problem, Select } from '../ui'
import type { Data } from 'plotly.js'

const METHODS: [string, string][] = [
  ['ears_c1', 'EARS C1: today against the last 7 periods'], ['ears_c2', 'EARS C2: same, skipping the last 2 periods'],
  ['ears_c3', 'EARS C3: C2 summed over 3 periods, for slow rises'], ['cusum', 'CUSUM: builds up small sustained excesses'],
  ['farrington', 'Farrington-style: seasonal baseline from past years, simplified (needs 2+ years)'],
  ['farrington_1996', 'Farrington (1996): the published algorithm (needs 5 years and a month)']]

export default function Surveillance({ query }: { query: URLSearchParams }) {
  const [mode, setMode] = useState<'dataset' | 'paste'>('dataset')
  const [dataset, setDataset] = useState(query.get('dataset') ?? 'sars_canada_2003')
  const [text, setText] = useState('')
  const [method, setMethod] = useState('ears_c2')
  const [period, setPeriod] = useState<number | null>(52)
  const d = useLoad(() => (mode === 'dataset' ? once<Dataset>(`/datasets/${encodeURIComponent(dataset)}`) : Promise.resolve(undefined)), [dataset, mode]).data
  const det = useTool('surveillance/detect')

  const input = useMemo(() => {
    if (mode === 'paste') { const n = numbers(text); return n.error ? { error: n.error } : { counts: n.values, labels: n.values.map((_, i) => i + 1) } }
    if (!d) return { error: undefined, counts: undefined, labels: undefined }
    if (d.counts.some((c) => c === null)) return { error: 'This dataset has missing counts. Choose another or paste your own.' }
    return { counts: d.counts as number[], labels: d.dates as unknown[] }
  }, [mode, text, d]) as { error?: string; counts?: number[]; labels?: unknown[] }
  const r = det.r as J
  const run = () => input.counts && det.go({ counts: input.counts, method, period: period ?? 52 })

  const t = useMemo(() => (c: Colors) => {
    if (!r || !input.labels) return []
    const x = input.labels
    const alarm = r.alarms as number[]
    return [bars(x, r.counts, 'Count', c.blue, { opacity: 0.55 }), lines(x, r.expected, 'Expected', c.grey, 'dot'),
      { type: 'scatter', mode: 'markers', x: alarm.map((i) => x[i]), y: alarm.map((i) => r.counts[i]), name: 'Alarm',
        marker: { color: c.red, size: 10, symbol: 'diamond' } } as Partial<Data>]
  }, [r, input.labels])
  const stat = useMemo(() => (c: Colors) => r && input.labels ? [lines(input.labels, r.statistic, 'Statistic', c.blue),
    lines([input.labels[0], input.labels[input.labels.length - 1]], [r.threshold, r.threshold], 'Alarm threshold', c.red, 'dash', 1)] : [], [r, input.labels])
  return (
    <>
      <header className="head"><h1>Surveillance: flag unusual counts</h1>
        <p>Run the detection methods health departments use on a series of counts, then test how well each would work on data like yours.</p></header>
      <div className="stack">
        <Panel title="Detect">
          <div className="bench">
            <form className="controls" noValidate onSubmit={(e) => { e.preventDefault(); void run() }}>
              <Select label="Counts from" value={mode} onChange={setMode} options={[['dataset', 'An outbreak dataset'], ['paste', 'Numbers I paste']]} />
              {mode === 'dataset' ? <DatasetSelect value={dataset} onChange={setDataset} only="incidence" />
                : <Parse label="Counts in order, one per period" text={text} onChange={setText} rows={6} hint="Separated by spaces, commas or new lines." />}
              <Select label="Method" value={method} onChange={setMethod} options={METHODS} />
              {method.startsWith('farrington') && <NumberField label="Periods in a year" integer min={2} max={366} value={period} onChange={setPeriod} hint="52 for weekly counts, 12 for monthly." />}
              <div className="run"><button className="primary" disabled={!input.counts || det.busy}>Detect</button></div>
            </form>
            <div className="results">
              {(input.error || det.error) && <Problem>{input.error ?? det.error}</Problem>}
              {r ? <>
                <p className="origin real">{r.alarms.length ? `${r.alarms.length} alarm${r.alarms.length > 1 ? 's' : ''}, first at ${String(input.labels?.[r.alarms[0]] ?? r.alarms[0] + 1)}.` : 'No alarms.'}</p>
                <Plot title="Counts and alarms" x="Period" y="Count" traces={t} />
                <Plot title="Detection statistic" x="Period" y={method.startsWith('ears') ? 'Standard deviations above expected' : 'Value'} traces={stat} />
                <p className="note">An alarm is a reason to look, not a finding. Every method also raises false alarms; the next section shows how often.</p></>
                : !det.busy && <p className="empty">Choose <strong>Detect</strong> to run the method.</p>}
            </div>
          </div>
        </Panel>
        <Evaluate />
      </div>
    </>)
}

function Evaluate() {
  const [s, set] = useState<Record<string, number | null>>({ base: 20, season_amp: 30, outbreak_size: 60, outbreak_length: 6, dispersion: 0.1, trials: 200 })
  const [sel, setSel] = useState(['ears_c1', 'ears_c2', 'ears_c3', 'cusum'])
  const ev = useTool('surveillance/evaluate')
  const f = (k: string, label: string, min: number, max: number, hint?: string, u?: string) =>
    <NumberField label={label} min={min} max={max} unit={u} hint={hint} value={s[k]} onChange={(v) => set({ ...s, [k]: v })} />
  const ok = Object.values(s).every((v) => v !== null)
  const rows = (ev.r as J[] | undefined) ?? []
  return (
    <Panel title="How well would each method work?" intro="Simulates weekly counts like yours, adds an outbreak of known size at a random time, and counts how often each method catches it and how often it cries wolf.">
      <form className="grid2" noValidate onSubmit={(e) => { e.preventDefault(); if (ok) void ev.go({ methods: sel, base: s.base, season_amp: (s.season_amp ?? 0) / 100, outbreak_size: s.outbreak_size, outbreak_length: s.outbreak_length, dispersion: s.dispersion, trials: s.trials }) }}>
        <fieldset><legend>Your usual counts</legend>{f('base', 'Average per period', 0.5, 10000)}{f('season_amp', 'Seasonal swing', 0, 95, 'Peak above the average.', '%')}{f('dispersion', 'Extra variation', 0, 5, '0 is pure chance. 0.1 means counts vary about 30% more than chance at 20 per period.')}</fieldset>
        <fieldset><legend>The outbreak to find</legend>{f('outbreak_size', 'Extra cases in total', 1, 100000)}{f('outbreak_length', 'Spread over', 1, 52, undefined, 'periods')}{f('trials', 'Simulations', 10, 1000, 'More is steadier but slower.')}</fieldset>
        <fieldset><legend>Methods</legend>{METHODS.map(([k]) => <label className="check" key={k}><input type="checkbox" checked={sel.includes(k)} onChange={(e) => setSel(e.target.checked ? [...sel, k] : sel.filter((x) => x !== k))} />{k.replace('_', ' ').toUpperCase().replace('EARS', 'EARS ').replace('  ', ' ')}</label>)}
          <button className="primary" disabled={!ok || !sel.length || ev.busy}>{ev.busy ? 'Simulating…' : 'Test the methods'}</button></fieldset>
      </form>
      {ev.error && <Problem>{ev.error}</Problem>}
      {rows.length > 0 && <div className="scroll"><table><thead><tr><th>Method</th><th className="num">Outbreaks caught</th><th className="num">False alarms per 100 periods</th><th className="num">Typical delay (periods)</th></tr></thead>
        <tbody>{rows.map((x) => <tr key={x.method}><th scope="row">{METHODS.find((m) => m[0] === x.method)?.[1].split(':')[0]}</th><td className="num">{(100 * x.sensitivity).toFixed(0)}%</td>
          <td className="num">{(100 * x.false_alarm_rate).toFixed(1)}</td><td className="num">{x.median_delay_periods === null ? 'never caught' : num(x.median_delay_periods)}</td></tr>)}</tbody></table></div>}
      {rows.length > 0 && <p className="note">Catching more outbreaks usually means more false alarms; the right balance depends on how costly each is. Results are for these simulated conditions, so check them against your own surveillance data before relying on them.</p>}
    </Panel>)
}
