import { useEffect, useMemo, useRef, useState } from 'react'
import GlobeGL, { type GlobeMethods } from 'react-globe.gl'
import { num } from './format'

export interface Place { name: string; lat: number; lon: number }
interface Props {
  places: Place[]
  /** One value per place for the day on show. */
  values: number[]
  /** Value that reaches the tallest bar. */
  top: number
  unit: string
  selected?: string
  onSelect?: (name: string) => void
  /** Pale to strong, for low to high values. */
  palette?: [string, string, string]
}

export default function SpreadGlobe({ places, values, top, unit, selected, onSelect,
  palette = ['#ffd0a3', '#ff9a4d', '#ff5a1f'] }: Props) {
  const box = useRef<HTMLDivElement>(null)
  const globe = useRef<GlobeMethods | undefined>(undefined)
  const [size, setSize] = useState({ width: 0, height: 0 })
  useEffect(() => {
    const o = new ResizeObserver(([e]) => setSize({ width: e.contentRect.width, height: e.contentRect.height }))
    if (box.current) o.observe(box.current)
    return () => o.disconnect()
  }, [])
  const points = useMemo(() => places.map((p) => ({ ...p, lng: p.lon, value: 0 })), [places])
  const shown = useMemo(() => {
    points.forEach((p, i) => { p.value = values[i] ?? 0 })
    return [...points]
  }, [points, values])
  const seen = useRef('')
  useEffect(() => {
    const p = places.find((q) => q.name === selected)
    if (!p || !globe.current || !size.width || seen.current === selected) return
    const still = !seen.current || window.matchMedia('(prefers-reduced-motion: reduce)').matches
    seen.current = selected ?? ''
    globe.current.pointOfView({ lat: p.lat * 0.8, lng: p.lon, altitude: size.width < 600 ? 2.9 : 2.1 }, still ? 0 : 900)
  }, [selected, places, size.width])
  const colour = (v: number) => (v > 0.45 * top ? palette[2] : v > 0.12 * top ? palette[1] : palette[0])
  return (
    <div ref={box} className="globe-canvas">
      {size.width > 0 && <GlobeGL ref={globe} width={size.width} height={size.height}
        globeImageUrl="/textures/earth-blue-marble.jpg" bumpImageUrl="/textures/earth-topology.png"
        backgroundImageUrl="/textures/night-sky.png" atmosphereColor="#9cc9e6" atmosphereAltitude={0.14}
        pointsData={shown} pointAltitude={(p) => Math.min(0.5, ((p as { value: number }).value / top) * 0.5) + 0.002}
        pointRadius={(p) => ((p as Place).name === selected ? 0.75 : 0.45)}
        pointColor={(p) => ((p as Place).name === selected ? '#ffffff' : colour((p as { value: number }).value))}
        pointResolution={10} pointsTransitionDuration={250}
        pointLabel={(p) => { const q = p as Place & { value: number }; const e = document.createElement('span')
          e.className = 'tip'; e.textContent = `${q.name}: ${num(q.value)} ${unit}`; return e as unknown as string }}
        onPointClick={(p) => onSelect?.((p as Place).name)} />}
    </div>)
}
