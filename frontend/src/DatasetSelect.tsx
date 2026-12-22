import { useId } from 'react'
import { once, useLoad } from './api'
import type { Datasets } from './types'

export function DatasetSelect({ value, onChange, only }: { value: string; onChange: (k: string) => void; only?: 'incidence' | 'daily' }) {
  const id = useId()
  const { data } = useLoad(() => once<Datasets>('/datasets'), [])
  const ok = (d: Datasets['bundled'][number]) => !only || (d.kind === 'incidence' && (only !== 'daily' || d.interval === 1))
  return (
    <div className="field">
      <label htmlFor={id}>Dataset</label>
      <select id={id} value={value} onChange={(e) => onChange(e.target.value)}>
        <optgroup label="Outbreaks">{data?.bundled.filter(ok).map((d) => <option key={d.key} value={d.key}>{d.name}</option>)}</optgroup>
        {!!data?.imported.filter(ok).length && <optgroup label="Imported">{data.imported.filter(ok).map((d) => <option key={d.key} value={d.key}>{d.name}</option>)}</optgroup>}
        {only !== 'daily' && <optgroup label="COVID-19 by country">{data?.covid.map((c) => <option key={c} value={`covid:${c}`}>{c}</option>)}</optgroup>}
      </select>
    </div>)
}
