import type { Data } from 'plotly.js'
import { useMemo } from 'react'
import { bars, lines } from './epi'
import { day, num, pct, word } from './format'
import { band, Plot } from './Plot'
import type { Colors } from './theme'
import type { ScenarioResult } from './types'
import { Facts } from './ui'

const rng = (d: { median: number; lo: number; hi: number }) => <>{num(d.median)} <span className="range">({num(d.lo)} to {num(d.hi)})</span></>
const pal = (c: Colors) => [c.grey, c.blue, c.orange, c.aqua, c.magenta, c.violet, c.green, c.yellow, c.red]

export function ScenarioView({ r }: { r: ScenarioResult }) {
  const base = r.scenarios[0]
  const dates = r.dates
  const infections = useMemo(() => (c: Colors) => [
    ...band(dates, base.series.infections.p025, base.series.infections.p975, c.grey, 'Baseline, 95% of draws', 0.2),
    ...r.scenarios.map((s, i) => lines(dates, s.series.infections.median, i ? s.name : 'Baseline, median', pal(c)[i % 9], undefined, i ? 2.5 : 2))] as Partial<Data>[], [r]) // eslint-disable-line react-hooks/exhaustive-deps
  const hospital = useMemo(() => (c: Colors) => [
    ...r.scenarios.map((s, i) => lines(dates, s.series.hospital.median, i ? s.name : 'Baseline', pal(c)[i % 9])),
    ...(r.capacity ? [lines([dates[0], dates[dates.length - 1]], [r.capacity, r.capacity], 'Capacity', c.red, 'dash', 1.5)] : [])] as Partial<Data>[], [r]) // eslint-disable-line react-hooks/exhaustive-deps
  const avert = useMemo(() => (c: Colors) => [bars(r.scenarios.slice(1).map((s) => s.name),
    r.scenarios.slice(1).map((s) => s.versus_baseline!.deaths_averted.median), 'Deaths averted, median', c.blue, {
      error_y: { type: 'data', symmetric: false, array: r.scenarios.slice(1).map((s) => s.versus_baseline!.deaths_averted.hi - s.versus_baseline!.deaths_averted.median),
        arrayminus: r.scenarios.slice(1).map((s) => s.versus_baseline!.deaths_averted.median - s.versus_baseline!.deaths_averted.lo), color: c.soft } } as Partial<Data>)], [r])
  const prcc = r.sensitivity?.prcc?.deaths
  const sens = useMemo(() => (c: Colors) => prcc ? [bars(Object.keys(prcc).map(word), Object.values(prcc), 'Rank correlation with deaths', c.violet)] : [], [prcc])
  const lay = useMemo(() => () => ({ hovermode: 'closest' as const, yaxis: { rangemode: 'normal' as const } }), [])
  const tor = r.sensitivity?.tornado
  const swing = (x: NonNullable<typeof tor>['rows'][number]) => Math.abs(x.high.deaths - x.low.deaths)
  const biggest = tor ? Math.max(...tor.rows.map(swing), 1) : 1
  return (
    <>
      <p className="origin sim">Simulated. {r.disease.name} in {r.country_name}, {num(r.population)} people, {num(r.samples)} draws of the uncertain inputs. {r.assumptions.paired}</p>
      <Facts items={[['Baseline deaths', rng(base.summary.deaths)], ['Baseline infections', rng(base.summary.infections)], ['Peak hospital demand', rng(base.summary.peak_hospital)],
        ...(r.capacity ? [['Beds', num(r.capacity)] as [string, string]] : [])]} />
      <Plot title="New infections per day" x="Date" y="Infections" traces={infections}
        note="Lines are the middle run at each day. The shaded band is where 95% of baseline runs fall." />
      <Plot title="People in hospital" x="Date" y="Occupied beds" traces={hospital}
        note={`Assumes ${pct(r.assumptions.hospital.fraction)} of infections are admitted after ${r.assumptions.hospital.delay_days} days, for ${r.assumptions.hospital.stay_days} days. These are the user's assumptions, not catalogue values.`} />
      <section><h3>Outcomes</h3>
        <div className="scroll" tabIndex={0}><table><thead><tr><th>Scenario</th><th className="num">Infections</th><th className="num">Deaths</th><th className="num">Peak infections per day</th><th className="num">Peak in hospital</th>
          {r.capacity && <th className="num">Over capacity in</th>}</tr></thead>
          <tbody>{r.scenarios.map((s) => <tr key={s.name}><th scope="row">{s.name}</th><td className="num">{rng(s.summary.infections)}</td><td className="num">{rng(s.summary.deaths)}</td>
            <td className="num">{rng(s.summary.peak_infections)}</td><td className="num">{rng(s.summary.peak_hospital)}</td>
            {r.capacity && <td className="num">{pct(s.probability_capacity_exceeded ?? 0)} of draws</td>}</tr>)}</tbody></table></div>
        <p className="note">Each cell is the median with the range holding 95% of draws.</p></section>
      {r.scenarios.length > 1 && <>
        <Plot title="Deaths averted compared with the baseline" x="Scenario" y="Deaths averted" traces={avert} legend={false} layout={lay}
          note="The bar is the median; the whisker spans 95% of draws. Negative means more deaths than the baseline in that draw." />
        <div className="scroll" tabIndex={0}><table><thead><tr><th>Scenario</th><th className="num">Infections averted</th><th className="num">Deaths averted</th><th className="num">Share of draws that help</th><th className="num">Hospital peak lowered</th></tr></thead>
          <tbody>{r.scenarios.slice(1).map((s) => { const v = s.versus_baseline!; return <tr key={s.name}><th scope="row">{s.name}</th>
            <td className="num">{rng(v.infections_averted)}</td><td className="num">{rng(v.deaths_averted)} <span className="range">{num(v.deaths_averted.percent_median)}%</span></td>
            <td className="num">{pct(v.deaths_averted.probability_positive)}</td><td className="num">{rng(v.peak_hospital_averted)}</td></tr> })}</tbody></table></div></>}
      {r.sensitivity?.prcc && <section><h3>What the answer depends on</h3>
        <Plot title="Which uncertain inputs drive deaths" x="Input" y="Partial rank correlation" traces={sens} legend={false} layout={lay} height={260}
          note="Near +1 or -1 means the input moves deaths strongly with the others held fixed. Near 0 means it barely matters within its range. Worth narrowing first: the inputs with the tallest bars." />
        {tor && <div className="scroll" tabIndex={0}><table><thead><tr><th>Input</th><th className="num">Low value</th><th className="num">Most likely</th><th className="num">High value</th><th className="num">Deaths at low</th><th className="num">Deaths at high</th></tr></thead>
          <tbody>{[...tor.rows].sort((a, b) => swing(b) - swing(a)).map((x) => <tr key={x.input}><th scope="row">{word(x.input)}</th><td className="num">{num(x.low.value)}</td><td className="num">{num(x.most_likely)}</td>
            <td className="num">{num(x.high.value)}</td><td className="num">{num(x.low.deaths)}</td>
            <td className="num">{num(x.high.deaths)} <span style={{ display: 'inline-block', height: '.5rem', width: `${Math.max(2, 5 * swing(x) / biggest)}rem`, background: 'var(--sim)', marginLeft: '.4rem' }} aria-hidden /></td></tr>)}</tbody></table>
          <p className="note">One input at a time moved to the ends of its range, the rest at their most likely values. With all at most likely values, deaths are {num(tor.deaths_at_most_likely)}. The bar shows the swing.</p></div>}
      </section>}
      <section><h3>Inputs used</h3>
        <div className="scroll"><table><thead><tr><th>Input</th><th className="num">Most likely</th><th className="num">Range drawn from</th><th>Evidence in the catalogue</th></tr></thead>
          <tbody>{Object.entries(r.ranges).map(([k, v]) => <tr key={k}><th scope="row">{word(k)}</th><td className="num">{num(r.disease.values[k])}</td><td className="num">{num(v[0])} to {num(v[1])}</td><td className="source">{r.disease.evidence[k]}</td></tr>)}</tbody></table></div>
        <p className="note">{r.assumptions.note} Dates run from {day(r.dates[0])}.</p></section>
    </>)
}
