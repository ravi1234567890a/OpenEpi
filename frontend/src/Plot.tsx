import type { Data, Layout } from 'plotly.js'
import { useEffect, useMemo, useRef, useState } from 'react'
import { download } from './api'
import { type Colors, colors, fade, useDark } from './theme'

type Plotly = typeof import('plotly.js')
let lib: Promise<Plotly> | undefined
const plotly = () => (lib ??= import('plotly.js-basic-dist-min').then((m) => (m.default ?? m) as Plotly))

interface Props {
  title: string
  note?: React.ReactNode
  traces: (c: Colors) => Partial<Data>[]
  layout?: (c: Colors) => Partial<Layout>
  x: string
  y: string
  height?: number
  log?: boolean
  legend?: boolean
}

type Column = [string, unknown[]]
function columns(data: Partial<Data>[], x: string): Column[] {
  const out: Column[] = []
  let last: unknown
  data.forEach((t, i) => {
    const d = t as { x?: unknown[]; y?: unknown[]; name?: string; meta?: string }
    if (!d.x || !d.y || d.meta === 'skip') return
    const key = JSON.stringify(d.x)
    if (key !== last) out.push([x, d.x])
    last = key
    out.push([d.name ?? `Series ${i + 1}`, d.y])
  })
  return out
}

export function Plot({ title, note, traces, layout, x, y, height = 340, log, legend = true }: Props) {
  const c = colors(useDark())
  const el = useRef<HTMLDivElement>(null)
  const [table, setTable] = useState(false)
  const [failed, setFailed] = useState(false)
  const data = useMemo(() => traces(c), [traces, c])
  useEffect(() => {
    const node = el.current
    if (!node || table) return
    let live = true
    const axis = { gridcolor: c.grid, linecolor: c.grid, zerolinecolor: c.grid, automargin: true,
      tickfont: { color: c.soft }, title: { font: { color: c.soft, size: 13 }, standoff: 10 } }
    const own = layout?.(c) ?? {}
    const full = {
      height, margin: { l: 56, r: 12, t: 8, b: 44 },
      paper_bgcolor: 'rgba(0,0,0,0)', plot_bgcolor: 'rgba(0,0,0,0)',
      font: { family: 'Schibsted Grotesk Variable, sans-serif', size: 13, color: c.ink },
      hovermode: 'x unified', hoverlabel: { bgcolor: c.surface, bordercolor: c.grid, font: { color: c.ink } },
      showlegend: legend, legend: { orientation: 'h', x: 0, y: 1.02, yanchor: 'bottom' },
      ...own,
      xaxis: { ...axis, showgrid: false, ...own.xaxis, title: { ...axis.title, text: x } },
      yaxis: { ...axis, rangemode: 'tozero', type: log ? 'log' : undefined, tickformat: ',~r', ...own.yaxis,
        title: { ...axis.title, text: y } },
    }
    plotly().then((P) => {
      if (live) return P.react(node, data as Data[], full as Partial<Layout>, { responsive: true, displayModeBar: false })
    }).catch(() => live && setFailed(true))
    return () => { live = false }
  }, [data, layout, c, x, y, height, log, legend, table])
  useEffect(() => {
    const node = el.current
    return () => { if (node) lib?.then((P) => P.purge(node)) }
  }, [table])

  const cols = () => columns(data, x)
  const rows = (cs: Column[]) => Math.max(0, ...cs.map((k) => k[1].length))
  const csv = () => {
    const cs = cols()
    const esc = (v: unknown) => {
      const s = String(v ?? '')
      return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s
    }
    download(`${title.toLowerCase().replace(/[^a-z0-9]+/g, '-')}.csv`,
      [cs.map((k) => esc(k[0])).join(','),
        ...Array.from({ length: rows(cs) }, (_, i) => cs.map((k) => esc(k[1][i])).join(','))].join('\n'))
  }
  const png = () => plotly().then((P) => el.current && P.downloadImage(el.current,
    { format: 'png', width: 1200, height: 675, scale: 2, filename: title }))

  return (
    <figure className="plot">
      <figcaption>
        <h3>{title}</h3>
        <div className="tools">
          <button className="quiet" aria-pressed={table} onClick={() => setTable(!table)}>{table ? 'Chart' : 'Table'}</button>
          <button className="quiet" onClick={csv}>CSV</button>
          {!table && <button className="quiet" onClick={png}>Image</button>}
        </div>
      </figcaption>
      {note && <p className="note">{note}</p>}
      {failed && !table && <p role="alert">The chart could not be drawn. The table still works.</p>}
      {table ? <DataTable cols={cols()} rows={rows(cols())} />
        : <div ref={el} style={{ height }} role="img" aria-label={`Chart: ${title}. Use the Table button for the values.`} />}
    </figure>
  )
}

function DataTable({ cols, rows }: { cols: Column[]; rows: number }) {
  const show = Math.min(rows, 400)
  const cell = (v: unknown) => (typeof v === 'number' ? Number(v.toPrecision(5)).toLocaleString('en-US') : String(v ?? ''))
  return (
    <div className="scroll" tabIndex={0}>
      <table>
        <thead><tr>{cols.map((k, i) => <th key={i}>{k[0]}</th>)}</tr></thead>
        <tbody>{Array.from({ length: show }, (_, r) => (
          <tr key={r}>{cols.map((k, i) => <td key={i}>{cell(k[1][r])}</td>)}</tr>))}</tbody>
      </table>
      {rows > show && <p className="note">Showing the first {show} of {rows} rows. The CSV has all of them.</p>}
    </div>
  )
}

/** Two traces that shade the area between them. */
export function band(x: unknown[], low: number[], high: number[], color: string, name: string, alpha = 0.18): Partial<Data>[] {
  const base = { x, mode: 'lines', line: { width: 0 }, hoverinfo: 'skip' } as Partial<Data>
  return [
    { ...base, y: low, name: `${name}, lower`, showlegend: false } as Partial<Data>,
    { ...base, y: high, name: name, fill: 'tonexty', fillcolor: fade(color, alpha) } as Partial<Data>,
  ]
}
