import { type ComponentType, lazy, Suspense, useEffect, useRef, useState } from 'react'
import DataPage from './pages/Data'
import DiseasesPage from './pages/Diseases'
import Experiments from './pages/Experiments'
import Fit from './pages/Fit'
import Forecast, { RtPage } from './pages/Forecast'
import Networks from './pages/Networks'
import Pandemic from './pages/Pandemic'
import Population from './pages/Population'
import Simulate from './pages/Simulate'
import WorldPage from './pages/World'

const StudyPage = lazy(() => import('./pages/Study'))
const Investigate = lazy(() => import('./pages/Investigate'))
const Tables = lazy(() => import('./pages/Tables'))
const Surveillance = lazy(() => import('./pages/Surveillance'))
const Growth = lazy(() => import('./pages/Growth'))
const Scenarios = lazy(() => import('./pages/Scenarios'))
const Calculators = lazy(() => import('./pages/Calculators'))

type Q = { query: URLSearchParams }
const GROUPS: { name: string; pages: [string, string, ComponentType<Q>][] }[] = [
  { name: 'Simulate', pages: [
    ['', 'World', WorldPage], ['pandemic', 'Pandemic', Pandemic], ['scenarios', 'Scenarios', Scenarios],
    ['population', 'Population', Population], ['simulate', 'Models', Simulate], ['networks', 'Networks', Networks]] },
  { name: 'Investigate', pages: [
    ['investigate', 'Outbreak', Investigate], ['tables', 'Tables', Tables],
    ['surveillance', 'Surveillance', Surveillance], ['calculators', 'Calculators', Calculators]] },
  { name: 'Analyse', pages: [
    ['data', 'Data', DataPage], ['fit', 'Fit', Fit], ['rt', 'Transmission', RtPage],
    ['growth', 'Growth', Growth], ['forecast', 'Forecast', Forecast]] },
  { name: 'Reference', pages: [
    ['diseases', 'Diseases', DiseasesPage], ['experiments', 'Experiments', Experiments], ['study', 'Findings', StudyPage]] },
]
const read = () => window.location.hash.replace(/^#\/?/, '')

export default function App() {
  const [hash, setHash] = useState(read)
  const main = useRef<HTMLElement>(null)
  useEffect(() => {
    const f = () => { setHash(read()); window.scrollTo(0, 0); main.current?.focus() }
    window.addEventListener('hashchange', f)
    return () => window.removeEventListener('hashchange', f)
  }, [])
  const [path, q] = hash.split('?')
  const group = GROUPS.find((g) => g.pages.some((p) => p[0] === path))
  const page = group?.pages.find((p) => p[0] === path)
  useEffect(() => { document.title = page && page[0] ? `${page[1]} – Epiloom` : 'Epiloom' }, [page])
  const Page = page?.[2]
  return (
    <>
      <a className="skip" href="#main" onClick={(e) => { e.preventDefault(); main.current?.focus() }}>Skip to content</a>
      <nav className="groups" aria-label="Main"><a className="brand" href="#/">Epiloom</a>
        {GROUPS.map((g) => <a key={g.name} className="group" href={`#/${g.pages[0][0]}`} aria-current={g === group ? 'true' : undefined}>{g.name}</a>)}</nav>
      {group && <nav className="sub" aria-label={group.name}>
        {group.pages.map(([k, n]) => <a key={k} href={`#/${k}`} aria-current={k === path ? 'page' : undefined}>{n}</a>)}</nav>}
      <main ref={main} id="main" tabIndex={-1} className={path ? '' : 'full'}>
        <Suspense fallback={<p>Loading…</p>}>{Page ? <Page key={hash} query={new URLSearchParams(q)} /> : <><h1>Page not found</h1><p><a href="#/">Go to the start page</a></p></>}</Suspense>
      </main>
    </>)
}
