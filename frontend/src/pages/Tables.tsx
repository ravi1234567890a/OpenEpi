import { useState } from 'react'
import { Est, type J, Notes, numbers, p3, pc, Panel, Parse, useTool } from '../epi'
import { num } from '../format'
import { Facts, NumberField, Problem, Select } from '../ui'

type Cells = Record<'a' | 'b' | 'c' | 'd', number | null>
const BERKELEY = `# a b c d: men admitted, men refused, women admitted, women refused, one line per department
512 313 89 19
353 207 17 8
120 205 202 391
138 279 131 244
53 138 94 299
22 351 24 317`

export default function Tables() {
  const [cells, setCells] = useState<Cells>({ a: 43, b: 11, c: 3, d: 18 })
  const [design, setDesign] = useState('cohort')
  const [level, setLevel] = useState<number | null>(95)
  const one = useTool('table')
  const ve = useTool('vaccine-effectiveness')
  const ready = Object.values(cells).every((v) => v !== null && v >= 0 && Number.isInteger(v)) && level !== null && level > 50 && level < 100
  const body = { ...cells, design, level: (level ?? 95) / 100 }
  const cell = (k: keyof Cells, label: string) =>
    <NumberField label={label} integer min={0} max={1_000_000_000} value={cells[k]} onChange={(v) => setCells({ ...cells, [k]: v })} />
  const t = one.r as J
  return (
    <>
      <header className="head"><h1>Two-by-two tables</h1>
        <p>Risk ratios, odds ratios, exact and approximate tests, and vaccine effectiveness from the four counts. Then stratify to adjust for a confounder.</p></header>
      <div className="stack">
        <Panel title="One table">
          <form className="grid2" noValidate onSubmit={(e) => { e.preventDefault(); if (ready) void one.go(body) }}>
            <fieldset><legend>Counts</legend>
              <div className="grid2">{cell('a', 'Exposed, ill')}{cell('b', 'Exposed, well')}{cell('c', 'Not exposed, ill')}{cell('d', 'Not exposed, well')}</div>
            </fieldset>
            <fieldset><legend>Study</legend>
              <Select label="Design" value={design} onChange={setDesign} options={[['cohort', 'Cohort or outbreak: everyone followed'], ['case_control', 'Case-control: controls chosen']]} />
              <NumberField label="Confidence level" unit="%" min={51} max={99.9} value={level} onChange={setLevel} />
              <div className="actions"><button className="primary" disabled={!ready || one.busy}>Calculate</button>
                <button type="button" disabled={!ready || ve.busy} onClick={() => void ve.go(body)}>Vaccine effectiveness</button></div>
            </fieldset>
          </form>
          {(one.error || ve.error) && <Problem>{one.error ?? ve.error}</Problem>}
          {t && <Table t={t} />}
          {ve.r && <VE r={ve.r as J} />}
        </Panel>
        <MH />
      </div>
    </>)
}

function Table({ t }: { t: J }) {
  const cohort = t.design === 'cohort'
  return (
    <div className="stack">
      <Facts items={[
        ...(cohort ? [['Attack rate, exposed', <Est key="e" e={{ estimate: t.risk.exposed, ci: t.risk.exposed_ci }} pct />] as [string, J],
          ['Attack rate, not exposed', <Est key="u" e={{ estimate: t.risk.unexposed, ci: t.risk.unexposed_ci }} pct />] as [string, J],
          ['Risk ratio', <Est key="r" e={t.risk_ratio} />] as [string, J],
          ['Risk difference', <Est key="d" e={t.risk_difference} pct />] as [string, J]] : []),
        ['Odds ratio', <Est key="o" e={t.odds_ratio} />], ['Odds ratio, exact', <Est key="x" e={t.odds_ratio_exact} />]]} />
      <div className="scroll"><table><thead><tr><th>Test</th><th className="num">Statistic</th><th className="num">p</th></tr></thead><tbody>
        <tr><th scope="row">Chi-square</th><td className="num">{num(t.tests.chi_square.statistic)}</td><td className="num">{p3(t.tests.chi_square.p)}</td></tr>
        <tr><th scope="row">Chi-square, Yates correction</th><td className="num">{num(t.tests.chi_square_yates.statistic)}</td><td className="num">{p3(t.tests.chi_square_yates.p)}</td></tr>
        <tr><th scope="row">Fisher exact, two-sided</th><td className="num"></td><td className="num">{p3(t.tests.fisher_exact_p)}</td></tr>
        <tr><th scope="row">Mid-p exact</th><td className="num"></td><td className="num">{p3(t.tests.mid_p_exact_p)}</td></tr></tbody></table></div>
      {t.attributable && cohort && <p className="note">Among the exposed, {pc(t.attributable.fraction_among_exposed)} of illness is attributable to the exposure; in the whole group, {pc(t.attributable.population_fraction)}.
        {t.attributable.number_needed_to_harm > 0 ? ` One extra case for every ${num(t.attributable.number_needed_to_harm, 2)} people exposed.` : ''}</p>}
      <p className="note">Smallest expected count {num(t.tests.smallest_expected)}. {t.tests.smallest_expected < 5 ? 'It is under 5, so prefer the exact tests.' : 'The chi-square approximation is fine.'}</p>
      <Notes items={t.notes} />
    </div>)
}

function VE({ r }: { r: J }) {
  return (
    <div className="stack"><h3>Vaccine effectiveness</h3>
      <Facts items={[['Effectiveness', <Est key="v" e={r.effectiveness} pct />], ['Measured as', r.measure]]} />
      <p className="note">Effectiveness is one minus the {r.measure}. It describes how the vaccine worked in this group and setting, not its efficacy in a trial. A case-control odds ratio estimates the risk ratio only when the illness is uncommon.</p>
    </div>)
}

function MH() {
  const [text, setText] = useState(BERKELEY)
  const t = useTool('mantel-haenszel')
  const parse = () => {
    const lines = text.split('\n').map((l) => l.trim()).filter((l) => l && !l.startsWith('#'))
    const out: number[][] = []
    for (const l of lines) {
      const n = numbers(l)
      if (n.error) return { error: n.error }
      if (n.values.length !== 4) return { error: `Each line needs four counts (a b c d). "${l}" has ${n.values.length}.` }
      out.push(n.values)
    }
    return out.length < 2 ? { error: 'Enter at least two strata, one per line.' } : { tables: out }
  }
  const p = parse()
  const r = t.r as J
  return (
    <Panel title="Adjust for a confounder: Mantel-Haenszel" intro="Enter one two-by-two table for each level of the confounder (age group, department, hospital). The pooled estimate is compared with the crude one.">
      <Parse label="Strata, one per line: a b c d" text={text} onChange={setText} rows={8} hint="a is exposed and ill, b exposed and well, c not exposed and ill, d not exposed and well. Lines starting with # are ignored." />
      {'error' in p && <Problem>{p.error}</Problem>}
      <div className="actions"><button disabled={'error' in p || t.busy} onClick={() => 'tables' in p && void t.go({ tables: p.tables })}>Pool the strata</button></div>
      {t.error && <Problem>{t.error}</Problem>}
      {r && <div className="stack">
        <Facts items={[['Adjusted odds ratio', <Est key="a" e={r.odds_ratio} />], ['Crude odds ratio', <Est key="c" e={r.crude.odds_ratio} />],
          ['Adjusted risk ratio', <Est key="r" e={r.risk_ratio} />], ['Change from crude', `${num(r.percent_change_crude_to_adjusted, 3)}%`]]} />
        <div className="scroll"><table><thead><tr><th>Test</th><th className="num">Statistic</th><th className="num">p</th></tr></thead><tbody>
          <tr><th scope="row">Mantel-Haenszel, association</th><td className="num">{num(r.test_of_association.statistic)}</td><td className="num">{p3(r.test_of_association.p)}</td></tr>
          <tr><th scope="row">Same with continuity correction</th><td className="num">{num(r.test_of_association.statistic_corrected)}</td><td className="num">{p3(r.test_of_association.p_corrected)}</td></tr>
          <tr><th scope="row">Breslow-Day with Tarone correction, same odds ratio in every stratum</th><td className="num">{num(r.test_of_homogeneity.statistic)}</td><td className="num">{p3(r.test_of_homogeneity.p)}</td></tr></tbody></table></div>
        <div className="scroll"><table><thead><tr><th>Stratum</th><th className="num">a</th><th className="num">b</th><th className="num">c</th><th className="num">d</th><th className="num">Odds ratio</th></tr></thead>
          <tbody>{r.strata.map((s: J, i: number) => <tr key={i}><th scope="row">{i + 1}</th><td className="num">{s.cells.a}</td><td className="num">{s.cells.b}</td><td className="num">{s.cells.c}</td><td className="num">{s.cells.d}</td>
            <td className="num">{s.odds_ratio ? <Est e={s.odds_ratio} /> : 'none'}</td></tr>)}</tbody></table></div>
        <Notes items={r.notes} />
        {r.test_of_homogeneity.p < 0.05 && <p className="warn"><strong>Effect differs between strata.</strong> A single pooled odds ratio hides this. Report the stratum-specific ratios.</p>}
      </div>}
    </Panel>)
}
