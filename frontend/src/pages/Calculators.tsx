import { useMemo, useState } from 'react'
import { type J, lines, Est, numbers, p3, pc, Panel, Parse, useTool, Notes } from '../epi'
import { num } from '../format'
import { Plot } from '../Plot'
import type { Colors } from '../theme'
import { Facts, NumberField, Problem, Select } from '../ui'
import type { Data } from 'plotly.js'

const TABS: [string, string][] = [['size', 'Sample size'], ['immunity', 'Herd immunity'], ['test', 'Screening test'], ['rates', 'Standardised rates']]
export default function Calculators({ query }: { query: URLSearchParams }) {
  const [tab, setTab] = useState(query.get('tab') ?? 'size')
  return (
    <>
      <header className="head"><h1>Calculators</h1><p>The routine calculations of field epidemiology, with intervals and the assumptions stated.</p></header>
      <div className="tabs" role="group" aria-label="Calculator">{TABS.map(([k, n]) => <button key={k} aria-pressed={tab === k} onClick={() => setTab(k)}>{n}</button>)}</div>
      <div className="stack" style={{ marginTop: '1.25rem' }}>{tab === 'size' ? <Size /> : tab === 'immunity' ? <Immunity /> : tab === 'test' ? <Test /> : <Rates />}</div>
    </>)
}

type State = Record<string, number | null>
function useFields(init: State) {
  const [s, set] = useState<State>(init)
  const f = (k: string, label: string, min: number, max: number, unit?: string, hint?: string, integer?: boolean) =>
    <NumberField key={k} label={label} unit={unit} hint={hint} min={min} max={max} integer={integer} value={s[k]} onChange={(v) => set({ ...s, [k]: v })} />
  return { s, set, f }
}
const frac = (x: number | null) => (x === null ? null : x / 100)

function Size() {
  const [kind, setKind] = useState('survey')
  const { s, f } = useFields({ p: 50, margin: 5, level: 95, deff: 1, pop: null, p1: 50, p2: 75, power: 80, alpha: 5, ratio: 1, rr: 2, or: 3, n: 77 })
  const t = useTool('samplesize')
  const body = () => {
    const base = { kind, power: (frac(s.power) ?? 0.8), alpha: frac(s.alpha) ?? 0.05, ratio: s.ratio ?? 1 }
    if (kind === 'survey') return { ...base, p: frac(s.p), margin: frac(s.margin), level: frac(s.level), design_effect: s.deff, population: s.pop || undefined }
    if (kind === 'two_proportions') return { ...base, p1: frac(s.p1), p2: frac(s.p2) }
    if (kind === 'cohort') return { ...base, p: frac(s.p), risk_ratio: s.rr }
    if (kind === 'case_control') return { ...base, p: frac(s.p), odds_ratio: s.or }
    return { ...base, p1: frac(s.p1), p2: frac(s.p2), n_per_group: s.n }
  }
  const r = t.r as J
  return (
    <Panel title="Sample size and power">
      <form className="controls" noValidate onSubmit={(e) => { e.preventDefault(); void t.go(body()) }}>
        <Select label="Question" value={kind} onChange={setKind} options={[['survey', 'How many to survey to estimate a proportion?'], ['two_proportions', 'How many per group to compare two proportions?'], ['cohort', 'Cohort: how many to detect a risk ratio?'], ['case_control', 'Case-control: how many cases to detect an odds ratio?'], ['power', 'What power does a sample have?']]} />
        {kind === 'survey' && <>{f('p', 'Expected proportion', 0.1, 99.9, '%', '50 gives the largest sample and is the safe choice when unknown.')}{f('margin', 'Margin of error, plus or minus', 0.1, 50, '%')}{f('level', 'Confidence', 51, 99.9, '%')}
          {f('deff', 'Design effect', 1, 20, undefined, '1 for simple random sampling; 1.5 to 2 is typical for cluster surveys.')}{f('pop', 'Population size', 2, 10_000_000_000, 'people', 'Optional. A small population needs fewer.')}</>}
        {(kind === 'two_proportions' || kind === 'power') && <>{f('p1', 'Proportion in group 1', 0.1, 99.9, '%')}{f('p2', 'Proportion in group 2', 0.1, 99.9, '%')}</>}
        {kind === 'power' && f('n', 'People per group', 2, 1_000_000_000, undefined, undefined, true)}
        {kind === 'cohort' && <>{f('p', 'Risk in the unexposed', 0.1, 99.9, '%')}{f('rr', 'Risk ratio to detect', 0.05, 100)}</>}
        {kind === 'case_control' && <>{f('p', 'Exposure among controls', 0.1, 99.9, '%')}{f('or', 'Odds ratio to detect', 0.05, 1000)}</>}
        {kind !== 'survey' && kind !== 'power' && f('power', 'Power', 11, 99.8, '%', '80 or 90 is usual.')}
        {kind !== 'survey' && f('alpha', 'Significance level, two-sided', 0.1, 49, '%')}
        {(kind === 'two_proportions' || kind === 'cohort' || kind === 'case_control') && f('ratio', kind === 'case_control' ? 'Controls per case' : 'Group 2 size relative to group 1', 0.05, 20)}
        <div className="actions"><button className="primary" disabled={t.busy}>Calculate</button></div>
      </form>
      {t.error && <Problem>{t.error}</Problem>}
      {r && (kind === 'survey' ? <><Facts items={[['People to survey', num(r.n)]]} /><p className="note">{r.note} Unrounded: {num(r.n_exact)}.</p></>
        : kind === 'power' ? <Facts items={[['Power', pc(r.power, 1)]]} />
        : kind === 'case_control' ? <><Facts items={[['Cases', num(r.cases)], ['Controls', num(r.controls)], ['Total', num(r.total)], ['Exposure among cases', pc(r.exposure_among_cases)]]} /></>
        : <Facts items={[['Group 1', num(r.group1)], ['Group 2', num(r.group2)], ['Total', num(r.total)], ...(r.exposed_risk ? [['Risk in the exposed', pc(r.exposed_risk)] as [string, string]] : [])]} />)}
      <p className="note">These are the usual normal-approximation formulas. They assume simple random sampling and do not allow for losses to follow-up; add 10 to 20% for those.</p>
    </Panel>)
}

function Immunity() {
  const { s, f } = useFields({ r0: 3, ve: 90 })
  const t = useTool('samplesize')
  const r = t.r as J
  return (
    <Panel title="Herd immunity threshold and final size" intro="From R0 alone, in a population that mixes evenly. Real populations mix unevenly, so treat these as reference points.">
      <form className="controls" noValidate onSubmit={(e) => { e.preventDefault(); void t.go({ kind: 'herd_immunity', r0: s.r0, efficacy: (s.ve ?? 100) / 100 }) }}>
        {f('r0', 'R0', 0.1, 50)}{f('ve', 'Vaccine protection', 1, 100, '%', 'Share of vaccinated people fully protected.')}
        <button className="primary" disabled={t.busy}>Calculate</button>
      </form>
      {t.error && <Problem>{t.error}</Problem>}
      {r && <><Facts items={[['Immune share needed', pc(r.immune_fraction_needed)], ['Coverage needed with this vaccine', pc(r.coverage_needed)], ['Ever infected if unchecked', pc(r.final_size)]]} />
        {!r.achievable && <p className="warn"><strong>Not reachable.</strong> {r.note}</p>}</>}
    </Panel>)
}

function Test() {
  const [mode, setMode] = useState('counts')
  const { s, f } = useFields({ tp: 90, fp: 40, fn: 10, tn: 860, se: 90, sp: 95, prev: 1, app: 10 })
  const ev = useTool('screening/evaluate'); const pv = useTool('screening/predictive'); const rg = useTool('screening/rogan-gladen')
  const e = ev.r as J, p = pv.r as J, g = rg.r as J
  const curve = useMemo(() => (c: Colors) => p ? [lines(p.curve.map((x: J) => 100 * x.prevalence), p.curve.map((x: J) => (x.ppv === null ? null : 100 * x.ppv)), 'Positive predictive value', c.orange),
    lines(p.curve.map((x: J) => 100 * x.prevalence), p.curve.map((x: J) => (x.npv === null ? null : 100 * x.npv)), 'Negative predictive value', c.blue)] as Partial<Data>[] : [], [p])
  return (
    <Panel title="Screening and diagnostic tests">
      <Select label="I have" value={mode} onChange={setMode} options={[['counts', 'Test results against a reference standard'], ['bayes', 'Sensitivity and specificity, and want predictive values'], ['rg', 'Share testing positive, and want true prevalence']]} />
      {mode === 'counts' && <><form className="grid2" noValidate onSubmit={(x) => { x.preventDefault(); void ev.go({ tp: s.tp, fp: s.fp, fn: s.fn, tn: s.tn }) }}>
        {f('tp', 'Test positive, has disease', 0, 1e9, undefined, undefined, true)}{f('fp', 'Test positive, no disease', 0, 1e9, undefined, undefined, true)}{f('fn', 'Test negative, has disease', 0, 1e9, undefined, undefined, true)}{f('tn', 'Test negative, no disease', 0, 1e9, undefined, undefined, true)}
        <button className="primary" disabled={ev.busy}>Evaluate</button></form>
        {ev.error && <Problem>{ev.error}</Problem>}
        {e && <div className="scroll"><table><thead><tr><th>Measure</th><th className="num">Estimate</th></tr></thead><tbody>
          {([['Sensitivity', e.sensitivity], ['Specificity', e.specificity], ['Positive predictive value', e.ppv], ['Negative predictive value', e.npv], ['Accuracy', e.accuracy]] as [string, J][]).map(([n, v]) =>
            <tr key={n}><th scope="row">{n}</th><td className="num">{v ? <Est e={v} pct /> : 'none'}</td></tr>)}
          {e.lr_positive && <tr><th scope="row">Likelihood ratio, positive</th><td className="num"><Est e={e.lr_positive} /></td></tr>}
          {e.lr_negative && <tr><th scope="row">Likelihood ratio, negative</th><td className="num"><Est e={e.lr_negative} /></td></tr>}
          {e.youden_j !== undefined && <tr><th scope="row">Youden's J</th><td className="num">{num(e.youden_j)}</td></tr>}</tbody></table><Notes items={e.notes} /></div>}</>}
      {mode === 'bayes' && <><form className="grid2" noValidate onSubmit={(x) => { x.preventDefault(); void pv.go({ sensitivity: (s.se ?? 0) / 100, specificity: (s.sp ?? 0) / 100, prevalence: (s.prev ?? 0) / 100 }) }}>
        {f('se', 'Sensitivity', 0, 100, '%')}{f('sp', 'Specificity', 0, 100, '%')}{f('prev', 'Prevalence among those tested', 0, 100, '%')}<button className="primary" disabled={pv.busy}>Calculate</button></form>
        {pv.error && <Problem>{pv.error}</Problem>}
        {p && <><Facts items={[['Positive predictive value', pc(p.ppv)], ['Negative predictive value', pc(p.npv)]]} />
          <p className="note">Of 10,000 people tested: {num(p.per_10000.true_positive)} true positives, {num(p.per_10000.false_positive)} false positives, {num(p.per_10000.false_negative)} missed, {num(p.per_10000.true_negative)} correctly cleared.</p>
          <Plot title="Predictive values change with prevalence" x="Prevalence (%)" y="Predictive value (%)" traces={curve} />
          <p className="note">The same test is much less reliable when positive results are mostly false alarms. Screening a low-prevalence group is the usual way this happens.</p></>}</>}
      {mode === 'rg' && <><form className="grid2" noValidate onSubmit={(x) => { x.preventDefault(); void rg.go({ apparent: (s.app ?? 0) / 100, sensitivity: (s.se ?? 0) / 100, specificity: (s.sp ?? 0) / 100, n: s.n || undefined }) }}>
        {f('app', 'Testing positive', 0, 100, '%')}{f('se', 'Sensitivity', 0, 100, '%')}{f('sp', 'Specificity', 0, 100, '%')}{f('n', 'People tested', 1, 1e9, undefined, 'Optional, for an interval.', true)}<button className="primary" disabled={rg.busy}>Correct</button></form>
        {rg.error && <Problem>{rg.error}</Problem>}
        {g && <><Facts items={[['True prevalence', g.ci ? <Est key="t" e={{ estimate: g.true_prevalence, ci: g.ci }} pct /> : pc(g.true_prevalence)]]} />
          <Notes items={[g.note, g.ci_note].filter(Boolean)} /></>}</>}
    </Panel>)
}

const EX = `# age group, events, population (Segi groups: 0-4 ... 75-79, 80+)
0-4 20 900000
5-9 14 880000
10-14 18 870000
15-19 30 860000
20-24 60 850000
25-29 90 840000
30-34 130 830000
35-39 210 820000
40-44 320 800000
45-49 540 780000
50-54 880 750000
55-59 1400 700000
60-64 2200 650000
65-69 3300 560000
70-74 4700 450000
75-79 6000 330000
80+ 9000 260000`

function Rates() {
  const [text, setText] = useState(EX)
  const [b, setB] = useState('')
  const d = useTool('standardize/direct')
  const parse = (t: string) => {
    const events: number[] = [], population: number[] = [], labels: string[] = []
    for (const line of t.split('\n').map((l) => l.trim()).filter((l) => l && !l.startsWith('#'))) {
      const parts = line.split(/[\s,;]+/)
      const n = numbers(parts.slice(-2).join(' '))
      if (parts.length < 3 || n.error || n.values.length !== 2) return { error: `"${line}" should be: age group, events, population.` }
      labels.push(parts.slice(0, -2).join(' ')); events.push(n.values[0]); population.push(n.values[1])
    }
    return events.length < 2 ? { error: 'Enter at least two age groups.' } : { events, population, labels }
  }
  const a = parse(text), bb = b.trim() ? parse(b) : undefined
  const cmp = useTool('standardize/compare')
  const r = d.r as J, c = cmp.r as J
  return (
    <Panel title="Age-standardised rates" intro="Crude rates mislead when populations differ in age. Directly standardised rates apply each population's age-specific rates to one standard age structure (Segi 1960, 17 age groups), with the Fay-Feuer interval.">
      <Parse label="Population A: age group, events, population, one line per group" text={text} onChange={setText} rows={10} />
      <Parse label="Population B to compare (optional, same age groups)" text={b} onChange={setB} rows={4} />
      {'error' in a && <Problem>{a.error}</Problem>}
      {bb && 'error' in bb && <Problem>{bb.error}</Problem>}
      <div className="actions"><button className="primary" disabled={'error' in a || d.busy || (!!bb && 'error' in bb)}
        onClick={() => { if ('events' in a) { if (bb && 'events' in bb) void cmp.go({ events: a.events, population: a.population, events_b: bb.events, population_b: bb.population }); else void d.go({ events: a.events, population: a.population }) } }}>Standardise</button></div>
      {(d.error || cmp.error) && <Problem>{d.error ?? cmp.error}</Problem>}
      {r && !(bb && 'events' in bb) && <Facts items={[['Crude rate per 100,000', num(r.crude_rate)], ['Age-standardised rate per 100,000', <Est key="s" e={{ estimate: r.standardised_rate, ci: r.ci }} />]]} />}
      {c && bb && 'events' in bb && <><Facts items={[['A, standardised', <Est key="a" e={{ estimate: c.a.standardised_rate, ci: c.a.ci }} />], ['B, standardised', <Est key="b" e={{ estimate: c.b.standardised_rate, ci: c.b.ci }} />],
        ['Crude rate ratio, A to B', c.crude_ratio === null ? 'none' : num(c.crude_ratio)], ['Standardised rate ratio', c.rate_ratio ? <Est key="r" e={c.rate_ratio} /> : 'none'], ['Rate difference', <Est key="d" e={c.rate_difference} />], ['p', p3(c.p)]]} />
        <p className="note">If the crude and standardised ratios differ a lot, the age structures differ enough to change the story.</p></>}
    </Panel>)
}
