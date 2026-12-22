import { useEffect, useMemo, useRef, useState } from 'react'
import GlobeGL, { type GlobeMethods } from 'react-globe.gl'
import { num } from './format'
import type { World } from './types'

interface Point { name: string; lat: number; lng: number; rate: number }
// Light to dark steps of one hue would vanish against the oceans, so height carries the value and
// colour only separates low, middle and high.
const color = (r: number) => (r > 500 ? '#ff5a1f' : r > 100 ? '#ff9a4d' : '#ffd0a3')

export default function Globe({ data, week, selected, onSelect }: { data: World; week: number; selected: string; onSelect: (n: string) => void }) {
  const box = useRef<HTMLDivElement>(null)
  const globe = useRef<GlobeMethods | undefined>(undefined)
  const [size, setSize] = useState({ width: 0, height: 0 })
  useEffect(() => {
    const o = new ResizeObserver(([e]) => setSize({ width: e.contentRect.width, height: e.contentRect.height }))
    if (box.current) o.observe(box.current)
    return () => o.disconnect()
  }, [])
  // The same objects are updated in place so the bars move instead of being rebuilt.
  const points = useMemo<Point[]>(() => data.places.map((p) => ({ name: p.name, lat: p.lat, lng: p.lon, rate: 0 })), [data])
  const shown = useMemo(() => {
    points.forEach((p, i) => { p.rate = (1e5 * (data.cases[i][week] ?? 0)) / data.places[i].population })
    return [...points]
  }, [points, data, week])
  const seen = useRef('')
  useEffect(() => {
    const p = data.places.find((q) => q.name === selected)
    if (!p || !globe.current || !size.width || seen.current === selected) return
    const still = !seen.current || window.matchMedia('(prefers-reduced-motion: reduce)').matches
    seen.current = selected
    globe.current.pointOfView({ lat: p.lat * 0.8, lng: p.lon, altitude: size.width < 600 ? 2.9 : 2.1 }, still ? 0 : 900)
  }, [selected, data, size.width])
  return (
    <div ref={box} className="globe-canvas">
      {size.width > 0 && <GlobeGL ref={globe} width={size.width} height={size.height}
        globeImageUrl="/textures/earth-blue-marble.jpg" bumpImageUrl="/textures/earth-topology.png" backgroundImageUrl="/textures/night-sky.png"
        atmosphereColor="#9cc9e6" atmosphereAltitude={0.14}
        pointsData={shown} pointAltitude={(p) => Math.min(0.5, (p as Point).rate / 6500) + 0.002} pointRadius={(p) => ((p as Point).name === selected ? 0.75 : 0.45)}
        pointColor={(p) => ((p as Point).name === selected ? '#ffffff' : color((p as Point).rate))} pointResolution={10} pointsTransitionDuration={250}
        pointLabel={(p) => { const q = p as Point; const e = document.createElement('span'); e.className = 'tip'; e.textContent = `${q.name}: ${num(q.rate)} per 100,000`; return e as unknown as string }}
        onPointClick={(p) => onSelect((p as Point).name)} />}
    </div>)
}
