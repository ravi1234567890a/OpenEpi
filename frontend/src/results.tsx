import type { Data } from 'plotly.js'
import { useMemo } from 'react'
import { day, num, pct, word } from './format'
import { band, Plot } from './Plot'
import { type Colors, colors, fade, methodColor, stateColor, useDark } from './theme'
import type { FitResult, ForecastResult, NetResult, PandemicResult, PopulationResult, Result, RtResult, SimResult } from './types'
import { ScenarioView } from './ScenarioView'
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
      {r.hospital && <Plot title="Hospital patients against beds" x="Day" y="Patients" traces={(c: Colors) => [
        line(r.t, r.hospital!.ward, 'On wards', c.orange), line(r.t, r.t.map(() => r.hospital!.ward_beds), 'Ward beds', c.orange, { line: { dash: 'dash', color: c.orange, width: 1.5 } }),
        line(r.t, r.hospital!.icu, 'In intensive care', c.violet), line(r.t, r.t.map(() => r.hospital!.icu_beds), 'Intensive care beds', c.violet, { line: { dash: 'dash', color: c.violet, width: 1.5 } })]}
        note={`${num(r.hospital.admissions)} admissions and ${num(r.hospital.deaths)} deaths in hospital. Wards were over capacity on ${r.hospital.days_over_ward_beds} days and intensive care on ${r.hospital.days_over_icu_beds}. The hospital values are assumptions you set.`} />}
      {r.by_group && <section>
        <h3>By group</h3>
        <div className="scroll" tabIndex={0}><table>
          <thead><tr><th>Group</th><th>People</th><th>Ever infected</th><th>Most ill on day</th></tr></thead>
          <tbody>{r.by_group.map((g) => <tr key={g.label}><th scope="row">{g.label}</th>
            <td className="num">{num(g.people)}</td><td className="num">{pct(g.attack_rate, 1)}</td>
            <td className="num">{g.peak_day + 1}</td></tr>)}</tbody>
        </table></div>
      </section>}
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

function Pop({ r }: { r: PopulationResult }) {
  const p = r.population
  const states = useMemo(() => (c: Colors) => Object.entries(r.compartments)
    .map(([k, y]) => line(r.days, y, k, stateColor(c, k[0]))), [r])
  const daily = useMemo(() => (c: Colors) => [
    ...(r.runs ?? []).slice(1).map((y, i) => line(r.days, y, `Run ${i + 2}`, fade(c.blue, 0.4),
      { line: { width: 1, color: fade(c.blue, 0.4) }, showlegend: i === 0, hoverinfo: 'skip' })),
    line(r.days, r.infections, 'New infections', c.blue),
    ...(r.vaccinated.some((v) => v > 0) ? [line(r.days, r.vaccinated, 'Vaccinated', c.aqua, { yaxis: 'y2' })] : [])], [r])
  const lay = useMemo(() => (c: Colors) => (r.vaccinated.some((v) => v > 0)
    ? { yaxis2: { overlaying: 'y' as const, side: 'right' as const, title: { text: 'Vaccinated', font: { color: c.soft, size: 13 } }, showgrid: false, rangemode: 'tozero' as const } } : {}), [r])
  const setting = useMemo(() => (c: Colors) => Object.entries(r.by_setting).map(([k, y], i) =>
    ({ x: r.days, y, name: word(k), stackgroup: 'one', mode: 'lines', line: { width: 0 },
      fillcolor: fade([c.blue, c.orange, c.aqua, c.yellow, c.magenta][i % 5], 0.75) }) as Partial<Data>), [r])
  const ages = useMemo(() => (c: Colors) => {
    const labels = r.infections_by_age.map((_, i) => (i === 20 ? '100+' : `${i * 5}-${i * 5 + 4}`))
    const per = (v: number[], k: number) => v[k] / Math.max(p.age_counts[k], 1)
    return [{ x: labels, y: r.infections_by_age.map((_, k) => per(r.infections_by_age, k)), type: 'bar', name: 'Infected', marker: { color: c.blue } },
      { x: labels, y: r.deaths_by_age.map((_, k) => per(r.deaths_by_age, k)), type: 'bar', name: 'Died', marker: { color: c.red }, yaxis: 'y2' }] as Partial<Data>[]
  }, [r, p])
  const ageLay = useMemo(() => (c: Colors) => ({ barmode: 'group' as const, yaxis: { tickformat: '.1%' },
    yaxis2: { overlaying: 'y' as const, side: 'right' as const, tickformat: '.2%', showgrid: false, title: { text: 'Died', font: { color: c.soft, size: 13 } } } }), [])
  const off = useMemo(() => (c: Colors) => [{ x: r.offspring_counts.map((_, i) => (i === 10 ? '10+' : String(i))),
    y: r.offspring_counts.map((v) => v / Math.max(r.offspring_counts.reduce((a, b) => a + b, 0), 1)),
    type: 'bar', name: 'Share of cases', marker: { color: c.orange } } as Partial<Data>], [r])
  return (
    <>
      <Origin simulated />
      <Facts items={[
        ['People', num(p.people)], ['Ever infected', pct(r.totals.attack_rate, 1)],
        ['Deaths', num(r.totals.deaths)], ['Deaths per 100,000', num(r.totals.deaths_per_100k)],
        ['Peak day', num(r.totals.peak_day)], ['R0 checked', num(r.calibration.measured_r0)]]} />
      {r.note && <p className="warn"><strong>Note.</strong> {r.note}</p>}
      {r.disease.changed.length > 0 && <p className="note">Changed from the catalogue: {r.disease.changed.map(word).join(', ')}.</p>}
      {r.runs && <p className="note">Charts show {r.run_shown}; the pale lines are the others.</p>}
      <Plot title="New infections each day" x="Day" y="People" traces={daily} layout={lay} />
      {r.by_city && <Plot title="New infections in each city" x="Day" y="People" traces={(c: Colors) => r.by_city!.map((city, i) =>
        line(r.days, city.infections, `${city.name} (${pct(city.attack_rate, 0)} infected)`, [c.blue, c.orange, c.aqua, c.yellow, c.magenta, c.green, c.violet, c.red][i % 8]))}
        note="Infection reaches other cities through people who study or work there." />}
      <Plot title="Where infections happened" x="Day" y="Infections" traces={setting}
        note="Closing a setting moves infections elsewhere as well as preventing them." />
      <div className="pair">
        <Plot title="Who was infected, by age" x="Age" y="Share of that age group" traces={ages} layout={ageLay} height={300} />
        <Plot title="How many people each case infected" x="People infected by one case" y="Share of cases" traces={off} height={300} legend={false}
          note={`The most infectious fifth of cases caused ${pct(r.top_fifth_share)} of all infections.`} />
      </div>
      <Plot title="Everyone's state" x="Day" y="People" traces={states} />
      <section><h3>The population</h3>
        <Facts items={[['Households', num(p.households)], ['Average household', num(p.mean_household_size)],
          ['Schools', num(p.schools)], ['Classes', num(p.classes)], ['Workplaces', num(p.workplaces)],
          ['Average age', num(p.mean_age)]]} />
        <p className="note">{p.country} in {p.year}, with ages and household sizes from UN data for that country and year.</p>
      </section>
    </>)
}

function Pan({ r }: { r: PandemicResult }) {
  const daily = useMemo(() => (c: Colors) => [
    line(r.dates, r.infections, 'New infections', c.blue),
    line(r.dates, r.deaths, 'Deaths', c.red, { yaxis: 'y2' })], [r])
  const lay = useMemo(() => (c: Colors) => ({ margin: { l: 56, r: 64, t: 8, b: 44 }, yaxis2: { overlaying: 'y' as const, side: 'right' as const, showgrid: false,
    rangemode: 'tozero' as const, title: { text: 'Deaths', font: { color: c.soft, size: 13 } } } }), [])
  const curves = useMemo(() => (c: Colors) => Object.entries(r.daily_by_country).slice(0, 8).map(([code, y], i) =>
    line(r.dates, y, code, [c.blue, c.orange, c.aqua, c.yellow, c.magenta, c.green, c.violet, c.red][i % 8])), [r])
  const protect = useMemo(() => (c: Colors) => [
    line(r.dates, r.immune_share, 'Share immune', c.aqua),
    line(r.dates, r.measures_on, r.places.length ? 'Countries with measures on (split ones by share of people)' : 'Countries with measures on', c.violet)], [r])
  // The slim Plotly build has no histogram, so the countries are counted into ten-day bins here.
  const arrive = useMemo(() => (c: Colors) => {
    const days = r.countries.filter((x) => x.arrival_day >= 0).map((x) => x.arrival_day)
    const width = 10
    const bins = Array.from({ length: Math.floor(Math.max(0, ...days) / width) + 1 }, () => 0)
    days.forEach((d) => { bins[Math.floor(d / width)] += 1 })
    return [{ x: bins.map((_, i) => i * width + width / 2), y: bins, width: width * 0.9, type: 'bar',
      name: 'Countries', marker: { color: c.blue },
      hovertemplate: `Days %{customdata} <br>%{y} countries<extra></extra>`,
      customdata: bins.map((_, i) => `${i * width} to ${i * width + width - 1}`) } as Partial<Data>]
  }, [r])
  return (
    <>
      <Origin simulated />
      <Facts items={[
        ['Deaths', num(r.totals.deaths)], ['Infections', num(r.totals.infections)],
        ['Infections per person', num(r.totals.infections_per_person)],
        ['Countries reached', num(r.totals.countries_reached)],
        ['Peak day', num(r.totals.peak_day)],
        ['Half the world reached by day', num(r.totals.days_to_half_the_world)]]} />
      <p className="note">{r.note}</p>
      <Plot title="The world, day by day" x="Date" y="New infections" traces={daily} layout={lay} />
      <div className="pair">
        <Plot title="The worst-hit countries" x="Date" y="New infections" traces={curves} height={300} />
        <Plot title="Immunity and measures" x="Date" y="Share" traces={protect} height={300} />
      </div>
      {r.places.length > 0 && <Plot title="Cities and the rest of each split country" x="Date" y="New infections"
        traces={(c: Colors) => r.places.map((p, i) => line(r.dates, p.infections, `${p.name}, ${p.country}`, [c.blue, c.orange, c.aqua, c.yellow, c.magenta, c.green, c.violet, c.red][i % 8]))}
        note={`Measures were on for ${r.places.map((p) => `${p.name} ${p.measure_days} days`).join(', ')}.`} />}
      <div className="pair">
        <Plot title="When each country was reached" x="Day the country passed 100 infections" y="Countries" traces={arrive} height={280} legend={false} />
        <section><h3>Most deaths</h3>
          <div className="scroll" tabIndex={0}><table><thead><tr><th>Country</th><th>Deaths</th><th>Reached on day</th><th>Immune at the end</th></tr></thead>
            <tbody>{r.worst.map((w) => { const c = r.countries.find((x) => x.code === w.code)!
              return <tr key={w.code}><th scope="row">{w.name}</th><td>{num(w.deaths)}</td><td>{c.arrival_day < 0 ? 'never' : num(c.arrival_day)}</td><td>{pct(c.immune_share)}</td></tr> })}</tbody></table></div>
        </section>
      </div>
    </>)
}

export function ResultView({ r }: { r: Result }) {
  if (r.kind === 'simulate') return <Sim r={r} />
  if (r.kind === 'fit') return <Fit r={r} />
  if (r.kind === 'network') return <Net r={r} />
  if (r.kind === 'forecast') return <Fore r={r} />
  if (r.kind === 'rt') return <Rt r={r} />
  if (r.kind === 'population') return <Pop r={r} />
  if (r.kind === 'pandemic') return <Pan r={r} />
  if (r.kind === 'scenarios') return <ScenarioView r={r} />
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
    case 'population': return [['Disease', r.disease.name], ['People', num(r.totals.people)], ['Ever infected', pct(r.totals.attack_rate, 1)], ['Deaths', num(r.totals.deaths)], ['Peak day', num(r.totals.peak_day)]]
    case 'scenarios': return [['Disease', r.disease.name], ['Country', r.country_name], ['Scenarios', num(r.scenarios.length - 1)], ['Draws', num(r.samples)]]
    case 'pandemic': return [['Disease', r.disease.name], ['Deaths', num(r.totals.deaths)], ['Infections per person', num(r.totals.infections_per_person)], ['Countries reached', num(r.totals.countries_reached)], ['Peak day', num(r.totals.peak_day)]]
  }
}
