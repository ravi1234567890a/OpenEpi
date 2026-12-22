import type { Data } from 'plotly.js'
import { lazy, Suspense, useEffect, useMemo, useRef, useState } from 'react'
import { once, useLoad } from '../api'
import { day, num } from '../format'
import { Plot } from '../Plot'
import type { Colors } from '../theme'
import type { World } from '../types'
import { Problem } from '../ui'

const Globe = lazy(() => import('../SpreadGlobe'))

function webgl() {
  try { return !!document.createElement('canvas').getContext('webgl2') } catch { return false }
}

export default function WorldPage() {
  const { data, error } = useLoad(() => once<World>('/world'), [])
  const [week, setWeek] = useState(101)
  const [playing, setPlaying] = useState(false)
  const [country, setCountry] = useState('US')
  const can = useMemo(webgl, [])
  const n = data?.weeks.length ?? 0
  const at = useRef(week)
  at.current = week
  useEffect(() => {
    if (!playing || !n) return
    const t = setInterval(() => {
      if (at.current >= n - 1) setPlaying(false)
      else setWeek(at.current + 1)
    }, 350)
    return () => clearInterval(t)
  }, [playing, n])
  const i = data?.places.findIndex((p) => p.name === country) ?? -1
  const trace = useMemo(() => (c: Colors) => data && i >= 0 ? [
    { x: data.weeks, y: data.cases[i].map((v) => (v === null ? null : (1e5 * v) / data.places[i].population)), type: 'bar', name: 'Cases per 100,000', marker: { color: c.orange } } as Partial<Data>] : [], [data, i])
  const mark = data?.weeks[week]
  const lay = useMemo(() => (c: Colors) => ({ shapes: mark ? [{ type: 'line' as const, x0: mark, x1: mark, y0: 0, y1: 1, yref: 'paper' as const, line: { color: c.ink, width: 1 } }] : [] }), [mark])
  if (error) return <Problem>{error}</Problem>
  if (!data) return <p>Loading three years of case counts…</p>
  const v = data.cases[i]?.[week]
  const p = data.places[i]
  const top = data.places.map((q, k) => ({ q, r: ((data.cases[k][week] ?? 0) * 1e5) / q.population }))
    .filter((x) => x.q.population > 1e6).sort((a, b) => b.r - a.r).slice(0, 5)
  return (
    <div className="world">
      <div className="globe">
        {can ? <Suspense fallback={<p className="on-dark">Loading the globe…</p>}><Globe places={data.places.map((p) => ({ name: p.name, lat: p.lat, lon: p.lon }))}
            values={data.places.map((p, k) => (1e5 * (data.cases[k][week] ?? 0)) / p.population)}
            top={3250} unit="per 100,000" selected={country} onSelect={setCountry} /></Suspense>
          : <p className="on-dark">This browser cannot draw the 3D globe. The charts and controls still work.</p>}
        <div className="title"><h1>Epiloom</h1><p>Simulate outbreaks, fit models to real data, and test how well they predict.</p></div>
        <div className="time">
          <button onClick={() => { if (week >= n - 1) setWeek(0); setPlaying(!playing) }}>{playing ? 'Pause' : 'Play'}</button>
          <input type="range" min={0} max={n - 1} value={week} aria-label="Week" aria-valuetext={day(data.weeks[week])}
            onChange={(e) => { setPlaying(false); setWeek(Number(e.target.value)) }} />
          <output>Week ending {day(data.weeks[week])}</output>
        </div>
      </div>
      <aside>
        <div className="field"><label htmlFor="country">Country</label>
          <select id="country" value={country} onChange={(e) => setCountry(e.target.value)}>
            {[...data.places].sort((a, b) => a.name.localeCompare(b.name)).map((q) => <option key={q.name}>{q.name}</option>)}</select></div>
        <p>{v === null || v === undefined ? 'No usable count was reported that week.' : <><strong>{num(v)}</strong> reported COVID-19 cases that week, or {num((1e5 * v) / p.population)} per 100,000 people.</>}</p>
        <Plot title={`${country}, week by week`} x="Week ending" y="Cases per 100,000" traces={trace} layout={lay} height={230} legend={false} />
        <p className="actions"><a className="button" href={`#/forecast?dataset=${encodeURIComponent(`covid:${country}`)}`}>Test forecasts here</a>
          <a className="button" href={`#/data?dataset=${encodeURIComponent(`covid:${country}`)}`}>See the data</a></p>
        <h3>Highest reported rates that week</h3>
        <ol>{top.map(({ q, r }) => <li key={q.name}><button className="link" onClick={() => setCountry(q.name)}>{q.name}</button> {num(r)}</li>)}</ol>
        <p className="note">Bar height is reported cases per 100,000 people, cut off at 3,250. Countries tested very differently, so these are not true infection rates. Data: {data.citation} Earth image: NASA.</p>
      </aside>
    </div>)
}
