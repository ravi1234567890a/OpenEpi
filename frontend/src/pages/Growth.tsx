import { useMemo, useState } from 'react'
import { once, useLoad } from '../api'
import { DatasetSelect } from '../DatasetSelect'
import { Est, type J, lines, Notes, numbers, p3, Panel, Parse, useTool, bars } from '../epi'
import { num } from '../format'
import { Plot } from '../Plot'
import type { Colors } from '../theme'
import type { Dataset } from '../types'
import { Facts, NumberField, Problem, Select } from '../ui'
import type { Data } from 'plotly.js'

export default function Growth({ query }: { query: URLSearchParams }) {
  const [tab, setTab] = useState(query.get('tab') ?? 'growth')
  const tabs: [string, string][] = [['growth', 'Growth rate and R'], ['delay', 'Incubation and delays'], ['nowcast', 'Nowcast']]
  return (
    <>
      <header className="head"><h1>Growth, delays and nowcasting</h1>
        <p>How fast an outbreak is growing, how long the incubation period and the time between cases are, and what recent counts will become once late reports arrive.</p></header>
      <div className="tabs" role="group" aria-label="Tool">{tabs.map(([k, n]) => <button key={k} aria-pressed={tab === k} onClick={() => setTab(k)}>{n}</button>)}</div>
      <div className="stack" style={{ marginTop: '1.25rem' }}>{tab === 'growth' ? <GrowthRate /> : tab === 'delay' ? <Delays /> : <Nowcast />}</div>
    </>)
}

function GrowthRate() {
  const [dataset, setDataset] = useState('sars_canada_2003')
  const d = useLoad(() => once<Dataset>(`/datasets/${encodeURIComponent(dataset)}`), [dataset]).data
  const [s, set] = useState<Record<string, number | null>>({ start: 1, end: 20, gi_mean: 8.4, gi_sd: 3.8 })
  const [method, setMethod] = useState<'quasi' | 'negbin'>('quasi')
  const g = useTool('growth')
  const counts = (d?.counts ?? []).map((c) => c ?? 0)
  const r = g.r as J
  const x = (d?.dates ?? []).map((v) => v)
  const f = (k: string, label: string, min: number, max: number, unit?: string, hint?: string) =>
    <NumberField label={label} min={min} max={max} unit={unit} hint={hint} value={s[k]} onChange={(v) => set({ ...s, [k]: v })} />
  const t = useMemo(() => (c: Colors) => r ? [bars(x, counts, 'Cases', c.grey, { opacity: 0.5 }),
    lines(x.slice(r.start, r.end), r.fitted, 'Exponential fit', c.orange, undefined, 3)] as Partial<Data>[] : [], [r, d]) // eslint-disable-line react-hooks/exhaustive-deps
  const ok = s.start !== null && s.end !== null && s.start >= 1 && s.end > s.start && s.end <= counts.length
  return (
    <Panel title="Growth rate, doubling time and R" intro="Fits exponential growth to a stretch of daily counts, allowing for noisier-than-chance data, and converts the rate to R using an assumed generation interval.">
      <div className="bench">
        <form className="controls" noValidate onSubmit={(e) => { e.preventDefault(); if (ok) void g.go({ counts, start: (s.start ?? 1) - 1, end: s.end, gi_mean: s.gi_mean, gi_sd: s.gi_sd, method }) }}>
          <DatasetSelect value={dataset} onChange={(k) => { setDataset(k); set({ ...s, start: 1, end: 20 }) }} only="daily" />
          <fieldset><legend>Days to fit</legend>{f('start', 'First day', 1, 3650)}{f('end', 'Last day', 2, 3650, undefined, d ? `The data has ${counts.length} days. Choose the stretch where growth looks steady.` : undefined)}</fieldset>
          <Select label="Method" value={method} onChange={setMethod} options={[['quasi', 'Quasi-Poisson (fast, approximate interval)'], ['negbin', 'Negative binomial (likelihood interval)']]} />
          <fieldset><legend>Time from one case to the cases it causes</legend>{f('gi_mean', 'Average', 0.5, 100, 'days')}{f('gi_sd', 'Standard deviation', 0.1, 100, 'days', 'R depends on this assumption, not only on the data.')}</fieldset>
          <div className="run"><button className="primary" disabled={!ok || g.busy}>Estimate</button></div>
        </form>
        <div className="results">
          {g.error && <Problem>{g.error}</Problem>}
          {r ? <>
            <Facts items={[['Growth per day', <Est key="g" e={{ estimate: r.growth_rate, ci: r.ci }} digits={3} />], ['Direction', r.direction],
              ...(r.doubling_time ? [['Doubling time', `${num(r.doubling_time)} days`] as [string, string]] : []),
              ...(r.halving_time ? [['Halving time', `${num(r.halving_time)} days`] as [string, string]] : []),
              ['Change per week', `${num(100 * r.weekly_change)}%`], ['R', <Est key="r" e={r.reproduction.gamma} />]]} />
            <Plot title="Cases and fitted growth" x="Date" y="Cases" traces={t} />
            <p className="note">Counts varied {num(r.dispersion)} times more than chance in this window, and the interval allows for that. {r.reproduction.note}</p></>
            : !g.busy && <p className="empty">Choose the days to fit, then <strong>Estimate</strong>.</p>}
        </div>
      </div>
    </Panel>)
}

function Delays() {
  const [mode, setMode] = useState('incubation')
  const [text, setText] = useState('')
  const [width, setWidth] = useState<number | null>(1)
  const t = useTool('delay')
  const ser = useTool('serial-interval')
  const n = numbers(text)
  const ok = !n.error && n.values.length >= 5 && width !== null
  const r = (mode === 'serial' ? ser.r : t.r) as J
  const tool = mode === 'serial' ? ser : t
  const curve = useMemo(() => (c: Colors) => {
    const r2 = t.r as J
    if (!r2 || mode === 'serial') return []
    const col = { lognormal: c.blue, gamma: c.orange, weibull: c.aqua } as Record<string, string>
    return Object.keys(r2.families).map((k) => lines(r2.curve.x, r2.curve[k], k, col[k]))
  }, [t.r, mode])
  return (
    <Panel title="Fit an incubation period or serial interval" intro="Enter the observed delays, one per person. Whole-day records are treated as a day wide, which matters when delays are short.">
      <div className="bench">
        <form className="controls" noValidate onSubmit={(e) => { e.preventDefault(); if (ok) void tool.go({ delays: n.values, width, family: 'all', bootstrap: 200 }) }}>
          <Select label="Measuring" value={mode} onChange={setMode} options={[['incubation', 'Incubation period or other delay (never negative)'], ['serial', 'Serial interval (can be negative)']]} />
          <Parse label="Delays in days" text={text} onChange={setText} rows={8} hint="At least 5 values, separated by spaces, commas or new lines." />
          <NumberField label="Recorded to the nearest" unit="days" min={0} max={30} value={width} onChange={setWidth} hint="1 for whole days, 0 for exact times." />
          {n.error && <Problem>{n.error}</Problem>}
          <div className="run"><button className="primary" disabled={!ok || tool.busy}>{tool.busy ? 'Fitting…' : 'Fit'}</button></div>
        </form>
        <div className="results">
          {tool.error && <Problem>{tool.error}</Problem>}
          {r && mode === 'serial' ? <>
            <Facts items={[['Observations', num(r.n)], ['Mean', <Est key="m" e={{ estimate: r.mean, ci: r.mean_ci }} />], ['Standard deviation', num(r.sd)], ['Median', num(r.median)], ['Negative', `${num(100 * r.share_negative)}%`]]} />
            {r.share_negative > 0 && <p className="note">{num(100 * r.share_negative)}% of serial intervals are negative: the person infected fell ill before their infector. Do not fit a distribution that cannot go below zero to these.</p>}</>
            : r ? <>
              <Facts items={[['Observations', num(r.n)], ['Best fit by AIC', r.best], ['Observed mean', num(r.empirical.mean)], ['Observed median', num(r.empirical.median)]]} />
              <div className="scroll"><table><thead><tr><th>Distribution</th><th className="num">Mean</th><th className="num">Median</th><th className="num">95th percentile</th><th className="num">99th percentile</th><th className="num">AIC</th></tr></thead>
                <tbody>{Object.entries(r.families as Record<string, J>).map(([k, v]) => <tr key={k} className={k === r.best ? 'hit' : ''}><th scope="row">{k}</th>
                  <td className="num"><Est e={{ estimate: v.mean, ci: v.ci?.mean }} /></td><td className="num">{num(v.median)}</td><td className="num">{num(v.q95)}</td><td className="num">{num(v.q99)}</td><td className="num">{num(v.aic, 5)}</td></tr>)}</tbody></table></div>
              <Plot title="Fitted distributions" x="Days" y="Density" traces={curve} />
              <p className="note">Intervals come from 200 bootstrap resamples. AIC differences under about 2 mean the families fit equally well; the percentiles can still differ a lot, so check the one you will use.</p></>
              : !tool.busy && <p className="empty">Paste the delays, then choose <strong>Fit</strong>.</p>}
        </div>
      </div>
    </Panel>)
}

function Nowcast() {
  const [text, setText] = useState('')
  const [p, set] = useState<Record<string, number | null>>({ p1: 0.7, p2: 0.5 })
  const [family, setFamily] = useState('lognormal')
  const t = useTool('nowcast')
  const n = numbers(text)
  const r = t.r as J
  const days = r ? r.reported.map((_: number, i: number) => i + 1) : []
  const tr = useMemo(() => (c: Colors) => r ? [bars(days, r.reported, 'Reported so far', c.grey),
    lines(days, r.estimate, 'Nowcast', c.orange, undefined, 3), lines(days, r.lower, 'Lower', c.orange, 'dot', 1), lines(days, r.upper, 'Upper', c.orange, 'dot', 1)] as Partial<Data>[] : [], [r]) // eslint-disable-line react-hooks/exhaustive-deps
  const ok = !n.error && n.values.length >= 3 && p.p1 !== null && p.p2 !== null && p.p2 > 0
  return (
    <Panel title="Nowcast recent counts" intro="The latest days look low because reports are still arriving. Given how long reports usually take, estimate what each day will end up at.">
      <div className="bench">
        <form className="controls" noValidate onSubmit={(e) => { e.preventDefault(); if (ok) void t.go({ counts: n.values, family, p1: p.p1, p2: p.p2 }) }}>
          <Parse label="Cases reported so far, by day of onset, oldest first" text={text} onChange={setText} rows={6} hint="The last number is today." />
          <Select label="Reporting delay follows" value={family} onChange={setFamily} options={[['lognormal', 'Lognormal'], ['gamma', 'Gamma'], ['weibull', 'Weibull']]} />
          <NumberField label={family === 'lognormal' ? 'Mean of log delay' : 'Shape'} min={-10} max={100} value={p.p1} onChange={(v) => set({ ...p, p1: v })} hint="Fit these on the Incubation and delays tab, using report-minus-onset delays." />
          <NumberField label={family === 'lognormal' ? 'Spread of log delay' : 'Scale'} min={0.001} max={100} value={p.p2} onChange={(v) => set({ ...p, p2: v })} />
          {n.error && <Problem>{n.error}</Problem>}
          <div className="run"><button className="primary" disabled={!ok || t.busy}>Nowcast</button></div>
        </form>
        <div className="results">
          {t.error && <Problem>{t.error}</Problem>}
          {r ? <><Plot title="Reported against nowcast" x="Day" y="Cases" traces={tr} />
            <Notes items={['The nowcast divides each day by the share of its cases expected to have been reported by now. The last days are divided by small shares, so their ranges are wide. This is only as good as the delay distribution you gave it.']} /></>
            : !t.busy && <p className="empty">Paste the counts and the delay, then choose <strong>Nowcast</strong>.</p>}
        </div>
      </div>
    </Panel>)
}
void p3
