import type { Data } from 'plotly.js'
import { useMemo } from 'react'
import { once, useLoad } from '../api'
import { day, num, pct, word } from '../format'
import { band, Plot } from '../Plot'
import { type Colors, methodColor } from '../theme'
import type { Study, StudyRow } from '../types'
import { Problem } from '../ui'

const verdict = (r: StudyRow) => (r.high < 1 ? 'better' : r.low > 1 ? 'worse' : 'no clear difference')
const list = (x: string[]) => (x.length < 2 ? x.join('') : `${x.slice(0, -1).join(', ')} and ${x[x.length - 1]}`)

function Ranges({ rows }: { rows: StudyRow[] }) {
  const t = useMemo(() => (c: Colors) => {
    const g = rows.filter((r) => r.method !== 'persistence').sort((a, b) => b.relative_wis - a.relative_wis)
    return [{ x: g.map((r) => r.relative_wis), y: g.map((r) => word(r.method)), name: 'Relative error', mode: 'markers', type: 'scatter',
      marker: { color: g.map((r) => methodColor(c, r.method)), size: 12 },
      error_x: { type: 'data', symmetric: false, array: g.map((r) => r.high - r.relative_wis), arrayminus: g.map((r) => r.relative_wis - r.low), color: c.soft, thickness: 2, width: 0 } } as Partial<Data>]
  }, [rows])
  const lay = useMemo(() => (c: Colors) => ({ hovermode: 'closest' as const, margin: { l: 120, r: 20, t: 8, b: 44 },
    shapes: [{ type: 'line' as const, x0: 1, x1: 1, y0: 0, y1: 1, yref: 'paper' as const, line: { color: c.ink, width: 1.5 } }],
    yaxis: { type: 'category' as const, showgrid: false } }), [])
  return <Plot title="Forecast error relative to “next week will look like this week”" x="Relative error (1 = same as persistence)" y="" traces={t} layout={lay} legend={false} height={280}
    note="Left of the line is better than persistence, right is worse. Lines show 95% intervals across countries." />
}

function Table({ rows }: { rows: StudyRow[] }) {
  return <div className="scroll" tabIndex={0}><table>
    <thead><tr><th>Method</th><th>Relative error</th><th>95% interval</th><th>Against persistence</th><th>Better in</th><th>In 50% range</th><th>In 95% range</th></tr></thead>
    <tbody>{rows.map((r) => <tr key={r.method}><th scope="row">{word(r.method)}</th>{r.method === 'persistence'
      ? <><td>1</td><td /><td>baseline</td><td /></>
      : <><td>{r.relative_wis.toFixed(2)}</td><td>{r.low.toFixed(2)} to {r.high.toFixed(2)}</td><td>{verdict(r)}</td><td>{pct(r.better_in)} of countries</td></>}
      <td>{pct(r.cover50)}</td><td>{pct(r.cover95)}</td></tr>)}</tbody></table></div>
}

function Horizons({ by }: { by: Record<string, StudyRow[]> }) {
  const t = useMemo(() => (c: Colors) => by['1'].filter((r) => r.method !== 'persistence').map(({ method }) => {
    const y = Object.values(by).map((g) => g.find((r) => r.method === method)!.relative_wis)
    return { x: Object.keys(by).map(Number), y, name: word(method), mode: 'lines+markers', line: { color: methodColor(c, method), width: 2 }, marker: { size: 8 } } as Partial<Data>
  }), [by])
  const lay = useMemo(() => (c: Colors) => ({ xaxis: { dtick: 1 }, yaxis: { rangemode: 'normal' as const },
    shapes: [{ type: 'line' as const, x0: 0, x1: 1, xref: 'paper' as const, y0: 1, y1: 1, line: { color: c.ink, width: 1.5 } }] }), [])
  return <Plot title="Error by weeks ahead" x="Weeks ahead" y="Relative error" traces={t} layout={lay} height={300} />
}

function Example({ e, m }: { e: Study['forecasting']['example']; m: string }) {
  const t = useMemo(() => (c: Colors) => {
    const at = Object.keys(e.forecasts).map(Number), from = at[0] - 12
    return [{ x: e.weeks.slice(from, at[at.length - 1] + 5), y: e.observed.slice(from, at[at.length - 1] + 5), name: 'Reported', mode: 'lines', line: { color: c.ink, width: 1.5 } },
      ...at.flatMap((o) => { const q = e.forecasts[o][m], x = e.weeks.slice(o, o + q.length)
        return [...band(x, q.map((v) => v[0]), q.map((v) => v[2]), methodColor(c, m), '95% range', 0.28),
          { x, y: q.map((v) => v[1]), name: 'Forecast', mode: 'lines', line: { color: methodColor(c, m), width: 2 } }] })] as Partial<Data>[]
  }, [e, m])
  const lay = useMemo(() => () => ({ yaxis: { range: [0, 3e6] }, hovermode: 'closest' as const }), [])
  return <Plot title={`${word(m)}, ${e.country}`} x="Week ending" y="Weekly cases" traces={t} layout={lay} height={260} legend={false} />
}

export default function StudyPage() {
  const { data: s, error } = useLoad(() => once<Study>('/study'), [])
  if (error) return <Problem>{error}</Problem>
  if (!s) return <p>Loading…</p>
  const f = s.forecasting
  const rest = f.overall.filter((r) => r.method !== 'persistence')
  const names = (v: string) => list(rest.filter((r) => verdict(r) === v).map((r) => word(r.method)))
  const fair = f.fairer_baseline.filter((r) => r.method !== 'persistence_ratio')
  const ways = (m: string) => { const a = f.overall.find((r) => r.method === m)!, b = fair.find((r) => r.method === m)!
    return [a.relative_wis, a.relative_wis_natural, b.relative_wis, b.relative_wis_natural] }
  const always = (m: string) => ways(m).every((v) => v < 1)
  const phase = (p: string, m: string) => f.by_phase[p]?.find((r) => r.method === m)?.relative_wis
  return (
    <div className="study">
      <header className="head"><h1>Do epidemic models beat simple guesses?</h1></header>
      <p className="lead">{always('neural') ? 'Not reliably. ' : 'The results are mixed. '}{!always('sir') && !always('seir') && 'Whether SIR and SEIR beat a simple guess about COVID-19 depended on which simple guess they were compared with. '}
        {always('neural') && 'A small neural network, trained only on earlier data, beat both simple guesses however it was scored.'}</p>
      <p>Each method forecast weekly cases 1 to 4 weeks ahead in {f.countries} countries, from {f.origins} dates between {day(f.first_origin)} and
        late 2022, using only earlier data. That is {num(f.forecasts_per_method)} scored forecasts per method.</p>
      <Ranges rows={f.overall} />
      <Table rows={f.overall} />
      <p>{names('better') && `Better than persistence: ${names('better')}. `}{names('worse') && `Worse: ${names('worse')}. `}{names('no clear difference') && `No clear difference: ${names('no clear difference')}. `}
        A good 95% range should hold 95% of outcomes; {f.overall.every((r) => r.cover95 < 0.93) ? 'every method fell short, so all of them were overconfident' : 'compare the last column'}.</p>
      <h2>A fairer baseline changes the answer</h2>
      <p>The standard baseline sets its ranges from past absolute changes, so after a huge wave they stretch down to zero and score badly on a log scale. That makes everything else look good.
        This second baseline, scaled persistence, sets them from recent percentage changes. It was added after the first results were seen, so treat it as a check and not as part of the original plan.</p>
      <div className="scroll" tabIndex={0}><table><thead><tr><th rowSpan={2}>Method</th><th colSpan={2}>Against persistence</th><th colSpan={2}>Against scaled persistence</th></tr>
        <tr><th>Log scale</th><th>Case counts</th><th>Log scale</th><th>Case counts</th></tr></thead>
        <tbody>{rest.map((r) => <tr key={r.method}><th scope="row">{word(r.method)}</th>{ways(r.method).map((v, i) => <td key={i}>{v.toFixed(2)}</td>)}</tr>)}</tbody></table></div>
      <p className="note">Relative error; below 1 beats that baseline. The log scale was the planned score, because it treats a doubling the same in any country. Scoring raw counts gives most weight to the biggest waves, where a few runaway trend forecasts dominate.</p>
      <div className="pair"><Horizons by={f.by_horizon} />
        <div><h3>Rising and falling epidemics</h3>
          <p className="note">Relative error, split by whether cases were rising or falling when the forecast was made.</p>
          <table><thead><tr><th>Method</th><th>Rising</th><th>Falling</th></tr></thead><tbody>{rest.map((r) =>
            <tr key={r.method}><th scope="row">{word(r.method)}</th><td>{phase('rising', r.method)?.toFixed(2)}</td><td>{phase('falling', r.method)?.toFixed(2)}</td></tr>)}</tbody></table></div></div>
      <div className="pair">{['persistence', 'sir', 'neural', 'ensemble'].map((m) => <Example key={m} e={f.example} m={m} />)}</div>

      <section><h2>The model you choose changes the R0 you get</h2>
        <p>The same outbreaks were fitted with SIR and with SEIR, which only adds a delay before people become infectious. A lower AICc means a better fit for the number of quantities estimated; differences under 2 are ties.</p>
        <div className="scroll" tabIndex={0}><table><thead><tr><th>Outbreak</th><th>R0 from SIR</th><th>R0 from SEIR</th><th>Which fits better</th><th>Cautions</th></tr></thead>
          <tbody>{s.structure.map((o) => { const [a, b] = o.models, d = o.delta_aicc_seir
            const notes = o.models.flatMap((m) => [...(m.at_bounds.length ? [`${word(m.model)}: ${list(m.at_bounds.map((k) => word(k).toLowerCase()))} at the edge of its range`] : []), ...(m.converged ? [] : [`${word(m.model)}: sampler did not converge`])])
            return <tr key={o.dataset}><th scope="row">{o.name}</th>{[a, b].map((m) => <td key={m.model}>{num(m.r0[1])} <span className="range">{num(m.r0[0])} to {num(m.r0[2])}</span></td>)}
              <td>{Math.abs(d) < 2 ? 'tie' : d < 0 ? 'SEIR' : 'SIR'} <span className="range">({d > 0 ? '+' : ''}{d.toFixed(1)} for SEIR)</span></td><td>{notes.join('; ') || 'none'}</td></tr> })}</tbody></table></div>
        <p className="note">Ranges are 95% intervals. They cover uncertainty within a model, not the uncertainty about which model is right.</p></section>

      <section><h2>Checking the method on known answers</h2>
        <p>{s.recovery.runs} outbreaks were simulated with known settings and then fitted. The 95% intervals should contain the truth about 95% of the time.</p>
        <table><thead><tr><th>Quantity</th><th>True value</th><th>Typical estimate</th><th>Intervals containing the truth</th></tr></thead>
          <tbody>{Object.entries(s.recovery.parameters).map(([k, v]) => <tr key={k}><th scope="row">{word(k)}</th><td>{num(s.recovery.truth[k])}</td><td>{num(v.median_estimate)}</td><td>{pct(v.coverage, 1)}</td></tr>)}</tbody></table></section>

      <section><h2>What this does not show</h2>
        <ul><li>These are simple models refitted to eight weeks of cases. Research groups use richer models with mobility, vaccination and hospital data.</li>
          <li>Countries were hit by the same variants at the same time, so they are not independent and the intervals are too narrow.</li>
          <li>Reported cases reflect testing as well as infection. A change in testing looks like a change in the epidemic.</li>
          <li>The counts are the final revised ones, which forecasters at the time did not have.</li>
          <li>This has not been peer reviewed.</li></ul>
        <p>The rules were written down before the test forecasts were scored, apart from the second baseline described above. See <code>research/PROTOCOL.md</code>, and run <code>research/run_study.py</code> to repeat it.</p></section>
    </div>)
}
