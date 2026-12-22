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
const PAGES: [string, string, ComponentType<{ query: URLSearchParams }>][] = [
  ['', 'World', WorldPage], ['pandemic', 'Pandemic', Pandemic], ['population', 'Population', Population],
  ['diseases', 'Diseases', DiseasesPage], ['simulate', 'Models', Simulate], ['networks', 'Networks', Networks],
  ['data', 'Data', DataPage], ['fit', 'Fit', Fit], ['rt', 'Transmission', RtPage],
  ['forecast', 'Forecast', Forecast], ['experiments', 'Experiments', Experiments],
  ['study', 'Findings', StudyPage],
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
  const page = PAGES.find((p) => p[0] === path)
  useEffect(() => { document.title = page && page[0] ? `${page[1]} – Epiloom` : 'Epiloom' }, [page])
  const Page = page?.[2]
  return (
    <>
      <a className="skip" href="#main" onClick={(e) => { e.preventDefault(); main.current?.focus() }}>Skip to content</a>
      <nav aria-label="Main"><a className="brand" href="#/">Epiloom</a>{PAGES.map(([k, n]) => <a key={k} href={`#/${k}`} aria-current={k === path ? 'page' : undefined}>{n}</a>)}</nav>
      <main ref={main} id="main" tabIndex={-1} className={path ? '' : 'full'}>
        <Suspense fallback={<p>Loading…</p>}>{Page ? <Page key={hash} query={new URLSearchParams(q)} /> : <><h1>Page not found</h1><p><a href="#/">Go to the start page</a></p></>}</Suspense>
      </main>
    </>)
}
