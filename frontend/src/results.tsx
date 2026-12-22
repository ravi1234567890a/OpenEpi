import type { Data } from 'plotly.js'
import { useMemo } from 'react'
import { day, num, pct, word } from './format'
import { band, Plot } from './Plot'
import { type Colors, colors, fade, methodColor, stateColor, useDark } from './theme'
import type { FitResult, ForecastResult, NetResult, Result, RtResult, SimResult } from './types'
import { Facts, Problem } from './ui'

const line = (x: unknown[], y: unknown[], name: string, color: string, extra: object = {}) =>
  ({ x, y, name, mode: 'lines', line: { color, width: 2 }, ...extra }) as Partial<Data>
const dots = (x: unknown[], y: unknown[], name: string, color: string) =>
  ({ x, y, name, mode: 'markers', marker: { color, size: 7 } }) as Partial<Data>

export const Origin = ({ simulated }: { simulated: boolean }) => (
  <p className={`origin ${simulated ? 'sim' : 'real'}`}>
    {simulated
      ? 'Simulated. This shows what the assumptions imply, not what happened in a real outbreak.'
      : 'Real data. Conclusions still depend on the model being a fair description of the outbreak.'}
  </p>)

function Sim({ r }: { r: SimResult }) {
  const st = r.stochastic
  const states = useMemo(() => (c: Colors) => Object.entries(r.compartments)
    .map(([k, y]) => line(r.t, y, word(k), stateColor(c, k))), [r])
  const days = useMemo(() => r.new_cases.map((_, i) => i + 1), [r])
  const cases = useMemo(() => (c: Colors) => [
    ...(st ? [
      ...band(days, st.new_cases.low, st.new_cases.high, c.blue, '95% of random runs'),
      ...st.examples.slice(0, 6).map((y, i) => line(days, y, `Run ${i + 1}`, fade(c.blue, 0.45),
        { line: { width: 1, color: fade(c.blue, 0.45) }, showlegend: false, hoverinfo: 'skip' }))] : []),
    line(days, r.new_cases, 'Equations', c.orange)], [r, st, days])
  const a = r.analysis
  return (
    <>
      <Origin simulated />
      <Facts items={[
        ['R0', num(a.r0)],
        ['Early doubling time', a.doubling_time ? `${num(a.doubling_time)} days` : 'does not grow'],
        ['Ever infected', pct(r.totals.attack_rate, 1)],
        ['Peak', `day ${r.totals.peak_day + 1}, ${num(r.totals.peak_new_cases)} new cases`],
        ...(r.totals.deaths !== null ? [['Deaths', num(r.totals.deaths)] as [string, string]] : []),
        ...(a.herd_immunity_threshold !== null ? [['Herd immunity threshold', pct(a.herd_immunity_threshold)] as [string, string]] : []),
      ]} />
      <Plot title="People in each state" x="Day" y="People" traces={states} />
      <Plot title="New cases per day" x="Day" y="New cases" traces={cases}
        note={st && `In ${pct(st.died_out)} of ${st.runs} random runs the outbreak stayed under a tenth of the predicted size. The equations cannot show that, because they only describe the average of a large outbreak.`} />
    </>)
}

function Fit({ r }: { r: FitResult }) {
  const p = r.posterior
  const main = useMemo(() => (c: Colors) => [
    ...(p ? [...band(r.dates, p.predictive.low, p.predictive.high, c.blue, '95% of new observations', 0.14),
      ...band(r.dates, p.predictive.q25, p.predictive.q75, c.blue, 'Middle 50%', 0.24)] : []),
    line(r.dates, r.fitted, 'Best fit', c.blue), dots(r.dates, r.observed, 'Observed', c.orange)], [r, p])
  return (
    <>
      <Origin simulated={false} />
      <Facts items={[
        ['R0', p ? <>{num(p.r0.median)} <span className="range">{num(p.r0.low)} to {num(p.r0.high)}</span></> : num(r.r0)],
        ['AICc', num(r.aicc, 5)], ['Typical error (RMSE)', num(r.rmse)]]} />
      {r.warnings.map((w) => <p className="warn" key={w}><strong>Caution.</strong> {w}</p>)}
      <Plot title="Model against data" x="Date" y={r.dataset.kind === 'prevalence' ? 'People ill' : 'New cases'} traces={main}
        note={p ? 'The bands show where new observations would fall if the model were right.' : undefined} />
      <section>
        <h3>Estimates</h3>
        <div className="scroll" tabIndex={0}><table>
          <thead><tr><th>Quantity</th><th>Best fit</th><th>95% profile interval</th>
            {p && <><th>Posterior median</th><th>95% interval</th><th>R-hat</th><th>Effective draws</th></>}</tr></thead>
          <tbody>{Object.entries(r.estimates).map(([k, v]) => {
            const pr = r.profiles.find((x) => x.name === k), s = p?.summary[k]
            return <tr key={k}><th scope="row">{word(k)}</th><td>{num(v)}</td>
              <td>{pr ? `${pr.low === null ? 'no limit' : num(pr.low)} to ${pr.high === null ? 'no limit' : num(pr.high)}` : 'not computed'}</td>
              {s && <><td>{num(s.median)}</td><td>{num(s.low)} to {num(s.high)}</td><td>{s.rhat.toFixed(3)}</td><td>{num(s.ess)}</td></>}</tr>
          })}</tbody>
        </table></div>
        <p className="note">Held fixed: {Object.entries(r.fixed).map(([k, v]) => `${word(k).toLowerCase()} ${num(v)}`).join(', ')}.
          {p && ' R-hat should be below 1.05.'}</p>
      </section>
      <div className="pair">{r.profiles.map((x) => <ProfilePlot key={x.name} x={x} />)}</div>
      {p && <Pairs draws={p.draws} />}
    </>)
}

function ProfilePlot({ x }: { x: FitResult['profiles'][number] }) {
  const top = Math.max(...x.log_likelihood)
  const t = useMemo(() => (c: Colors) => [
    line(x.values, x.log_likelihood.map((v) => v - top), 'Fit quality', c.blue, { mode: 'lines+markers', marker: { size: 6 } }),
    line([x.values[0], x.values[x.values.length - 1]], [x.threshold - top, x.threshold - top], '95% cut-off', c.grey,
      { line: { color: c.grey, width: 1, dash: 'dash' } })], [x, top])
  const lay = useMemo(() => () => ({ yaxis: { range: [x.threshold - top - 1.5, 0.3] }, hovermode: 'closest' as const }), [x, top])
  return <Plot title={`${word(x.name)}: how well each value fits`} x={word(x.name)} y="Relative log-likelihood"
    traces={t} layout={lay} height={240} legend={false} />
}

function Pairs({ draws }: { draws: Record<string, number[]> }) {
  const [a, b] = Object.keys(draws)
  const t = useMemo(() => (c: Colors) => a && b ? [{ x: draws[a], y: draws[b], name: word(b), mode: 'markers',
    marker: { color: fade(c.blue, 0.4), size: 6 } } as Partial<Data>] : [], [draws, a, b])
  const lay = useMemo(() => () => ({ hovermode: 'closest' as const, yaxis: { rangemode: 'normal' as const } }), [])
  if (!a || !b) return null
  return <Plot title={`${word(a)} and ${word(b).toLowerCase()} together`} x={word(a)} y={word(b)} traces={t} layout={lay} legend={false}
    note="Each dot is a pair of values the data support. A narrow slanted cloud means the data fix a combination of the two better than either alone." />
}

function Net({ r }: { r: NetResult }) {
  const main = useMemo(() => (c: Colors) => [
    ...band(r.t, r.infectious.low, r.infectious.high, c.blue, '95% of network runs'),
    line(r.t, r.infectious.median, 'Network, median run', c.blue),
    line(r.t, r.well_mixed, 'Same contacts, evenly mixed', c.orange)], [r])
  const n = r.network.people
  const deg = useMemo(() => (c: Colors) => [{ x: r.degree_distribution.degree, y: r.degree_distribution.people.map((k) => k / n),
    name: 'Share of people', mode: 'markers', marker: { color: c.blue, size: 7 } } as Partial<Data>], [r, n])
  const lay = useMemo(() => () => ({ xaxis: { type: 'log' as const }, yaxis: { type: 'log' as const, rangemode: 'normal' as const }, hovermode: 'closest' as const }), [])
  const s = [...r.attack_rate.network].sort((x, y) => x - y)
  return (
    <>
      <Origin simulated />
      <Facts items={[
        ['R0 on the network', num(r.r0.network)], ['R0 if evenly mixed', num(r.r0.well_mixed)],
        ['Ever infected on the network', <>{pct(s[Math.floor(s.length / 2)])} <span className="range">{pct(s[0])} to {pct(s[s.length - 1])}</span></>],
        ['Ever infected if evenly mixed', pct(r.attack_rate.well_mixed)]]} />
      <Plot title="People infectious at once" x="Day" y="People" traces={main} />
      <Graph s={r.sample} people={n} />
      <Plot title="How many contacts people have" x="Contacts" y="Share of people" traces={deg} layout={lay} legend={false}
        note={`On average ${num(r.network.mean_degree)}; the most is ${r.network.max_degree}. Both axes are logarithmic.`} />
    </>)
}

/** The neighbourhood of the best-connected person, laid out in rings by distance from them. */
function Graph({ s, people }: { s: NetResult['sample']; people: number }) {
  const c = colors(useDark())
  const { pos, last } = useMemo(() => {
    const n = s.degree.length, nb: number[][] = Array.from({ length: n }, () => [])
    s.edges.forEach(([a, b]) => { nb[a].push(b); nb[b].push(a) })
    const ring = new Array<number>(n).fill(-1), ang = new Array<number>(n).fill(0)
    ring[0] = 0
    let layer = [0]
    const rings: number[][] = [[0]]
    while (layer.length) {
      const next: number[] = []
      layer.forEach((a) => nb[a].forEach((b) => { if (ring[b] < 0) { ring[b] = rings.length; next.push(b) } }))
      if (next.length) rings.push(next)
      layer = next
    }
    rings.forEach((g) => g.forEach((i, k) => { ang[i] = (2 * Math.PI * ((k * 0.618034) % 1)) }))
    const step = 235 / Math.max(1, rings.length - 1)
    return {
      pos: s.degree.map((_, i) => {
        // Alternate the radius a little so crowded rings do not overlap.
        const rad = ring[i] <= 0 ? 0 : ring[i] * step - (i % 4) * Math.min(24, step / 4)
        return [Math.cos(ang[i]) * rad, Math.sin(ang[i]) * rad]
      }),
      last: Math.max(1, ...s.infected_on),
    }
  }, [s])
  return (
    <figure className="plot">
      <figcaption><h3>One neighbourhood of the network</h3></figcaption>
      <p className="note">The best-connected person is in the middle, with {s.degree.length - 1} of the {num(people - 1)} others around them.
        Strong orange means infected early in one run, pale orange late, grey never.</p>
      <svg className="graph" viewBox="-250 -250 500 500" role="img" aria-label="Part of the contact network, coloured by when each person was infected">
        <g stroke={c.grey} strokeOpacity={0.22} strokeWidth={0.6}>{s.edges.map(([a, b], i) =>
          <line key={i} x1={pos[a][0]} y1={pos[a][1]} x2={pos[b][0]} y2={pos[b][1]} />)}</g>
        {pos.map(([x, y], i) => {
          const t = s.infected_on[i]
          return <circle key={i} cx={x} cy={y} r={2.5 + Math.min(9, Math.sqrt(s.degree[i]) * 0.8)} stroke={c.surface} strokeWidth={1}
            fill={t < 0 ? c.grey : c.orange} fillOpacity={t < 0 ? 0.55 : 1 - 0.7 * (t / last)}>
            <title>{s.degree[i]} contacts, {t < 0 ? 'not infected' : t === 0 ? 'infected at the start' : `infected on day ${Math.ceil(t)}`}</title></circle>
        })}
      </svg>
    </figure>)
}

function Fore({ r }: { r: ForecastResult }) {
  const names = r.scores.map((s) => s.method)
  const best = [...r.scores].sort((a, b) => a.wis - b.wis)[0]
  const unit = r.dataset.interval === 7 ? 'week' : 'day'
  const skill = useMemo(() => (c: Colors) => names.map((m) => {
    const g = r.by_horizon.filter((s) => s.method === m)
    return line(g.map((s) => s.horizon), g.map((s) => s.relative_wis ?? s.wis), word(m), methodColor(c, m), { mode: 'lines+markers', marker: { size: 8 } })
  }), [r])
  const lay = useMemo(() => () => ({ xaxis: { dtick: 1 } }), [])
  const rel = r.scores.some((s) => s.relative_wis !== null)
  return (
    <>
      <Origin simulated={false} />
      <section>
        <h3>Scores</h3>
        <p className="note">Best here: {word(best.method)}. The error score (WIS) penalises both wide and wrong forecasts; lower is better.
          A 95% range should contain about 95% of outcomes.</p>
        <div className="scroll" tabIndex={0}><table>
          <thead><tr><th>Method</th><th>Error score</th>{rel && <th>Relative to persistence</th>}<th>Typical miss</th><th>In 50% range</th><th>In 95% range</th></tr></thead>
          <tbody>{r.scores.map((s) => <tr key={s.method}><th scope="row">{word(s.method)}</th><td>{num(s.wis)}</td>
            {rel && <td>{num(s.relative_wis)}</td>}<td>{num(s.mae)}</td><td>{pct(s.cover50)}</td><td>{pct(s.cover95)}</td></tr>)}</tbody>
        </table></div>
      </section>
      <Plot title={rel ? 'Error by how far ahead, relative to persistence' : 'Error by how far ahead'} x={`${unit[0].toUpperCase()}${unit.slice(1)}s ahead`}
        y={rel ? 'Relative error' : 'Error score'} traces={skill} layout={lay} height={280} />
      <div className="pair">{names.map((m) => <Fan key={m} r={r} m={m} />)}</div>
    </>)
}

function Fan({ r, m }: { r: ForecastResult; m: string }) {
  const t = useMemo(() => (c: Colors) => {
    const col = methodColor(c, m)
    return [
      line(r.dates, r.observed, 'Observed', c.ink, { line: { color: c.ink, width: 1.5 } }),
      ...r.origins.flatMap((o) => {
        const g = r.forecasts.filter((f) => f.method === m && f.origin === o).sort((a, b) => a.horizon - b.horizon)
        const x = g.map((f) => r.dates[o + f.horizon - 1])
        return [...band(x, g.map((f) => f.low), g.map((f) => f.high), col, '95% range', 0.25).map((b) => ({ ...b, showlegend: false })),
          line(x, g.map((f) => f.median), 'Forecast', col, { showlegend: false })]
      })] as Partial<Data>[]
  }, [r, m])
  // A few wild forecasts would otherwise squash everything else flat.
  const top = 2 * Math.max(...r.observed.map((v) => v ?? 0))
  const lay = useMemo(() => () => ({ yaxis: { range: [0, top] }, hovermode: 'closest' as const }), [top])
  return <Plot title={word(m)} x="Date" y="New cases" traces={t} layout={lay} height={240} legend={false}
    note={r.forecasts.some((f) => f.method === m && f.high > top) ? 'Some ranges extend beyond the top of the chart.' : undefined} />
}

function Rt({ r }: { r: RtResult }) {
  const t = useMemo(() => (c: Colors) => [...band(r.dates, r.low, r.high, c.blue, '95% interval'), line(r.dates, r.median, 'R', c.blue),
    line([r.dates[0], r.dates[r.dates.length - 1]], [1, 1], 'Threshold (R = 1)', c.grey, { line: { color: c.grey, width: 1, dash: 'dash' } })], [r])
  const cases = useMemo(() => (c: Colors) => [{ x: r.observed_dates, y: r.observed, type: 'bar', name: 'Cases', marker: { color: c.orange } } as Partial<Data>], [r])
  const top = Math.min(10, 1.1 * Math.max(...r.median) + 1)
  const lay = useMemo(() => () => ({ yaxis: { range: [0, top] } }), [top])
  return (
    <>
      <Origin simulated={false} />
      <Plot title="Reproduction number over time" x="Date" y="R" traces={t} layout={lay}
        note="Above 1 the outbreak grows, below 1 it shrinks. Early values rest on very few cases." />
      <Plot title="Daily cases" x="Date" y="Cases" traces={cases} height={220} legend={false} />
    </>)
}

export function ResultView({ r }: { r: Result }) {
  if (r.kind === 'simulate') return <Sim r={r} />
  if (r.kind === 'fit') return <Fit r={r} />
  if (r.kind === 'network') return <Net r={r} />
  if (r.kind === 'forecast') return <Fore r={r} />
  if (r.kind === 'rt') return <Rt r={r} />
  return <Problem>This result type is not supported by this version.</Problem>
}

/** The few numbers that matter for comparing experiments of one kind. */
export function headline(r: Result): [string, string][] {
  switch (r.kind) {
    case 'simulate': return [['R0', num(r.analysis.r0)], ['Ever infected', pct(r.totals.attack_rate, 1)], ['Peak day', num(r.totals.peak_day + 1)], ['Peak new cases', num(r.totals.peak_new_cases)]]
    case 'fit': return [['Data', r.dataset.name], ['R0', num(r.posterior?.r0.median ?? r.r0)], ['AICc', num(r.aicc, 5)], ['Typical error', num(r.rmse)]]
    case 'network': { const s = [...r.attack_rate.network].sort((a, b) => a - b); return [['R0', num(r.r0.network)], ['Ever infected', pct(s[Math.floor(s.length / 2)])], ['If evenly mixed', pct(r.attack_rate.well_mixed)]] }
    case 'forecast': return [['Data', r.dataset.name], ...r.scores.map((s) => [`${word(s.method)} error`, num(s.wis)] as [string, string])]
    case 'rt': return [['Data', r.dataset.name], ['Highest R', num(Math.max(...r.median))], ['Period', `${day(r.dates[0])} to ${day(r.dates[r.dates.length - 1])}`]]
  }
}
