import { useEffect, useMemo, useState } from 'react'
import { call, once, useLoad } from '../api'
import { Est, type J, Notes, p3, pc, Panel, Parse, useTool } from '../epi'
import { num } from '../format'
import { Plot } from '../Plot'
import type { Colors } from '../theme'
import { Check, Facts, Problem, Select } from '../ui'
import { bars } from '../epi'

interface Meta { key: string; name: string; rows: number; citation: string; notes: string; disease: string
  source: { url: string; license: string } }
interface Frame { columns: string[]; profile: { name: string; kind: string; examples: string[] }[]; meta?: Meta; n?: number
  config: Record<string, J> }

const none = '' as const
export default function Investigate({ query }: { query: URLSearchParams }) {
  const list = useLoad(() => once<Meta[]>('/epi/linelists'), [])
  const [source, setSource] = useState(query.get('source') ?? 'oswego_1940')
  const [text, setText] = useState('')
  const [frame, setFrame] = useState<Frame>()
  const [error, setError] = useState<string>()
  const [cfg, setCfg] = useState<Record<string, J>>({})
  const tool = useTool('investigate')

  const load = async (src: string, pasted: string) => {
    setError(undefined)
    try {
      if (src === 'own') {
        if (!pasted.trim()) { setFrame(undefined); return }
        const f = await call<Frame>('/epi/linelist/parse', 'POST', { text: pasted })
        setFrame(f); setCfg({ ...f.config, positive: '' })
      } else {
        const f = await call<Frame & { meta: Meta }>(`/epi/linelists/${src}`)
        setFrame(f); setCfg({ ...f.config })
        void tool.go({ source: src, ...clean(f.config) })
      }
    } catch (e) { setError((e as Error).message) }
  }
  useEffect(() => { if (source !== 'own') void load(source, '') }, [source]) // eslint-disable-line react-hooks/exhaustive-deps

  const cols = frame?.columns ?? []
  const pick = (k: string, label: string, hint?: string) =>
    <Select label={label} hint={hint} value={(cfg[k] ?? none) as string} onChange={(v) => setCfg({ ...cfg, [k]: v || null })}
      options={[[none, 'None'], ...cols.map((c) => [c, c] as [string, string])]} />
  const run = () => tool.go({ ...(source === 'own' ? { text } : { source }), ...clean(cfg) })
  const r = tool.r as J

  return (
    <>
      <header className="head"><h1>Investigate an outbreak</h1>
        <p>Start from a line list, one row per person. Get the epidemic curve, attack rates by age and sex, and every exposure compared with illness, to find what the sick people had in common.</p></header>
      <div className="bench">
        <form className="controls" noValidate onSubmit={(e) => { e.preventDefault(); void run() }}>
          <Select label="Line list" value={source} onChange={setSource}
            options={[...(list.data ?? []).map((m) => [m.key, m.name] as [string, string]), ['own', 'Paste or upload my own']]} />
          {source !== 'own' && frame?.meta && <p className="note">{frame.meta.notes} <a href={frame.meta.source.url}>Source</a>, {frame.meta.source.license}.</p>}
          {source === 'own' && <>
            <Parse label="Line list (CSV with a header row)" text={text} onChange={setText} rows={7}
              hint="Commas, semicolons or tabs. Dates as 2024-03-17, or with a time as 2024-03-17 14:30." />
            <div className="actions">
              <input type="file" accept=".csv,.txt,.tsv" aria-label="Upload a file" onChange={async (e) => {
                const f = e.target.files?.[0]; if (!f) return
                if (f.size > 15_000_000) { setError('That file is over 15 MB. Use a smaller extract.'); return }
                const t = await f.text(); setText(t); void load('own', t)
              }} />
              <button type="button" disabled={!text.trim()} onClick={() => void load('own', text)}>Read columns</button>
            </div></>}
          {frame && <fieldset><legend>What each column holds</legend>
            {pick('case', 'Ill or not', 'A yes/no column.')}
            <div className="field"><label>Value meaning ill
              <input value={cfg.positive ?? ''} placeholder="Yes" onChange={(e) => setCfg({ ...cfg, positive: e.target.value })} /></label>
              <small>Leave blank for Yes, Y, 1, True and similar.</small></div>
            {pick('onset', 'Onset date', 'Date, or date and time, of first symptoms.')}
            {pick('age', 'Age')}{pick('sex', 'Sex')}
            {pick('exposure_time', 'Time of exposure', 'Only for incubation periods, such as a meal time.')}
            {pick('curve_by', 'Colour the curve by')}
            <Select label="Design" value={cfg.design ?? 'cohort'} onChange={(v) => setCfg({ ...cfg, design: v })}
              options={[['cohort', 'Everyone exposed is followed (cohort)'], ['case_control', 'Cases and chosen controls (case-control)']]} />
          </fieldset>}
          {frame && <fieldset><legend>Exposures to compare</legend>
            <div className="actions"><button type="button" className="quiet" onClick={() => setCfg({ ...cfg, exposures: cols.filter((c) => !['case', 'onset', 'age', 'sex', 'exposure_time'].some((k) => cfg[k] === c)) })}>All other columns</button>
              <button type="button" className="quiet" onClick={() => setCfg({ ...cfg, exposures: [] })}>None</button></div>
            <div className="scroll" style={{ maxHeight: '14rem' }}>{cols.map((c) =>
              <Check key={c} label={c} value={(cfg.exposures ?? []).includes(c)}
                onChange={(on) => setCfg({ ...cfg, exposures: on ? [...(cfg.exposures ?? []), c] : (cfg.exposures ?? []).filter((x: string) => x !== c) })} />)}</div>
          </fieldset>}
          <div className="run"><button className="primary" disabled={tool.busy || !frame}>{tool.busy ? 'Working…' : 'Analyse'}</button></div>
        </form>
        <div className="results" aria-busy={tool.busy}>
          {(error || tool.error) && <Problem>{error ?? tool.error}</Problem>}
          {r ? <Results r={r} source={source} text={text} cfg={cfg} cols={cols} />
            : !tool.busy && !error && <p className="empty">Choose a line list, say which column is which, then choose <strong>Analyse</strong>.</p>}
        </div>
      </div>
    </>)
}

function clean(cfg: Record<string, J>) {
  const out: Record<string, J> = {}
  for (const k of ['case', 'positive', 'onset', 'age', 'sex', 'exposure_time', 'curve_by', 'design', 'exposures'])
    if (cfg[k] !== undefined && cfg[k] !== null && cfg[k] !== '') out[k] = cfg[k]
  return out
}

function Results({ r, source, text, cfg, cols }: { r: J; source: string; text: string; cfg: Record<string, J>; cols: string[] }) {
  const s = r.summary
  const cohort = r.design === 'cohort'
  return (
    <>
      <Facts items={[['People', num(s.people)], ['Ill', num(s.cases)],
        ...(s.attack_rate !== null && s.attack_rate !== undefined ? [['Attack rate', <Est key="a" e={{ estimate: s.attack_rate, ci: s.attack_rate_ci }} pct />] as [string, J]] : []),
        ...(r.curve ? [['Onsets', `${r.curve.first.replace('T', ' ')} to ${r.curve.last.replace('T', ' ')}`] as [string, string]] : [])]} />
      {r.notes?.map((n: string) => <p className="warn" key={n}><strong>Check.</strong> {n}</p>)}
      {r.curve && <Curve c={r.curve} />}
      {(r.person?.by_age || r.person?.by_sex) && <Panel title="Who was ill">
        <div className="pair">
          {r.person.by_age && <Levels title="Age group" rows={r.person.by_age} cohort={cohort} />}
          {r.person.by_sex && <Levels title="Sex" rows={r.person.by_sex} cohort={cohort} />}
        </div>
        {r.person.age_of_cases && <p className="note">Age of those ill: median {num(r.person.age_of_cases.median)}, from {num(r.person.age_of_cases.min)} to {num(r.person.age_of_cases.max)}.</p>}
      </Panel>}
      {r.exposures && <Exposures r={r} />}
      {r.incubation && <Panel title="Time from exposure to illness">
        <Facts items={[['People', num(r.incubation.n)], ['Median', `${num(r.incubation.median)} h`], ['Range', `${num(r.incubation.min)} to ${num(r.incubation.max)} h`], ['Mean', `${num(r.incubation.mean)} h`]]} />
        <p className="note">Uses only the people with both times recorded. A short, tight range points to a toxin; a longer, wider one to an infection.</p>
      </Panel>}
      {r.exposures && cfg.case && <Stratify source={source} text={text} cfg={cfg} cols={cols} />}
    </>)
}

function Curve({ c }: { c: J }) {
  const t = useMemo(() => (col: Colors) => {
    const palette = [col.blue, col.orange, col.aqua, col.magenta, col.yellow, col.violet, col.green, col.grey]
    const x = c.bins
    return c.by ? Object.entries(c.by as Record<string, number[]>).map(([k, v], i) => bars(x, v, k, palette[i % 8]))
      : [bars(x, c.total, 'Cases', col.blue)]
  }, [c])
  const lay = useMemo(() => (col: Colors) => ({ barmode: 'stack' as const, bargap: 0.04, hovermode: 'x unified' as const,
    xaxis: { type: 'category' as const, tickangle: -45, nticks: 16 }, yaxis: { dtick: 1, rangemode: 'tozero' as const } , font: { color: col.ink } }), [])
  return <Plot title="Epidemic curve" x={c.unit === 'hour' ? 'Hour of onset' : c.unit === 'week' ? 'Week beginning' : 'Day of onset'} y="Cases" traces={t} layout={lay}
    legend={!!c.by} note={`Peak at ${c.peak.replace('T', ' ')}. ${c.unit === 'hour' ? 'Hourly bars, because the outbreak is short.' : ''}`} />
}

function Levels({ title, rows, cohort }: { title: string; rows: J[]; cohort: boolean }) {
  return (
    <div className="scroll"><table><thead><tr><th>{title}</th><th className="num">People</th><th className="num">Ill</th>{cohort && <th className="num">Attack rate</th>}</tr></thead>
      <tbody>{rows.map((x) => <tr key={x.level}><th scope="row">{x.level}</th><td className="num">{x.n}</td><td className="num">{x.cases}</td>
        {cohort && <td className="num">{pc(x.attack_rate, 0)} <span className="range">({pc(x.ci[0], 0)} to {pc(x.ci[1], 0)})</span></td>}</tr>)}</tbody></table></div>)
}

function Exposures({ r }: { r: J }) {
  const cohort = r.design === 'cohort'
  const sus = r.suspect?.exposure
  return (
    <Panel title="Which exposure explains the illness?" intro="Each exposure is compared with illness on its own. Sorted by p-value, smallest first.">
      <div className="scroll" tabIndex={0}><table>
        <thead><tr><th>Exposure</th><th className="num">Ill who had it</th><th className="num">Well who had it</th>
          {cohort && <><th className="num">Attack rate, exposed</th><th className="num">Attack rate, not</th><th className="num">Risk ratio</th></>}
          <th className="num">Odds ratio</th><th className="num">p</th></tr></thead>
        <tbody>{r.exposures.map((x: J) => x.note ? <tr key={x.exposure}><th scope="row">{x.exposure}</th><td colSpan={cohort ? 7 : 4}>{x.note}</td></tr> :
          <tr key={x.exposure} className={x.exposure === sus ? 'hit' : ''}>
            <th scope="row">{x.exposure}{x.exposure === sus && <> <span className="pill">leading suspect</span></>}</th>
            <td className="num">{x.cells.a}/{x.cells.a + x.cells.c} ({pc(x.percent_cases_exposed, 0)})</td>
            <td className="num">{x.cells.b}/{x.cells.b + x.cells.d} ({pc(x.percent_well_exposed, 0)})</td>
            {cohort && <><td className="num">{pc(x.attack_rate_exposed, 0)}</td><td className="num">{pc(x.attack_rate_unexposed, 0)}</td>
              <td className="num"><Est e={x.risk_ratio} digits={3} /></td></>}
            <td className="num"><Est e={x.odds_ratio} />{x.small_cells && <abbr title="Some expected counts are under 5; trust the exact p-value."> *</abbr>}</td>
            <td className="num">{p3(x.p)}</td></tr>)}</tbody></table></div>
      <p className="note">p is from Fisher's exact test. {r.screening_note}</p>
      {r.suspect && <p className="origin real">Leading suspect: {r.suspect.exposure}. {pc(r.suspect.percent_cases_exposed, 0)} of the ill had it against {pc(r.suspect.percent_well_exposed, 0)} of the well, the largest gap of any exposure.</p>}
    </Panel>)
}

function Stratify({ source, text, cfg, cols }: { source: string; text: string; cfg: Record<string, J>; cols: string[] }) {
  const exposures: string[] = cfg.exposures ?? []
  const [exp, setExp] = useState(exposures[0] ?? '')
  const [by, setBy] = useState(exposures[1] ?? '')
  const t = useTool('stratify')
  const r = t.r as J
  return (
    <Panel title="Separate two exposures that go together" intro="When people who ate one thing also ate another, either could look guilty. Compare one exposure with illness inside each level of the other (Mantel-Haenszel).">
      <div className="row">
        <Select label="Exposure" value={exp} onChange={setExp} options={[['', 'Choose'], ...exposures.map((c) => [c, c] as [string, string])]} />
        <Select label="Within levels of" value={by} onChange={setBy} options={[['', 'Choose'], ...cols.map((c) => [c, c] as [string, string])]} />
        <button type="button" disabled={!exp || !by || exp === by || t.busy} onClick={() => void t.go({ ...(source === 'own' ? { text } : { source }), case: cfg.case, positive: cfg.positive || undefined, exposure: exp, stratum: by })}>Compare</button>
      </div>
      {t.error && <Problem>{t.error}</Problem>}
      {r && <>
        <Facts items={[['Crude odds ratio', <Est key="c" e={r.crude.odds_ratio} />], ['Adjusted odds ratio', <Est key="a" e={r.odds_ratio} />],
          ['Change', `${num(r.percent_change_crude_to_adjusted, 3)}%`], ['Homogeneity p', p3(r.test_of_homogeneity?.p)]]} />
        <div className="scroll"><table><thead><tr><th>{by}</th><th className="num">Exposed ill/well</th><th className="num">Unexposed ill/well</th><th className="num">Odds ratio</th></tr></thead>
          <tbody>{r.strata.map((x: J) => <tr key={x.level}><th scope="row">{x.level}</th><td className="num">{x.cells.a}/{x.cells.b}</td><td className="num">{x.cells.c}/{x.cells.d}</td>
            <td className="num">{x.odds_ratio?.estimate === null || x.odds_ratio === undefined ? 'none' : num(x.odds_ratio.estimate)}</td></tr>)}</tbody></table></div>
        <Notes items={r.notes} />
      </>}
    </Panel>)
}
