import { useId } from 'react'
import { once, useLoad } from './api'
import { num, word } from './format'
import type { Diseases } from './types'
import { NumberField } from './ui'

/** Choose a disease, then change any of its numbers. Changed values are sent as overrides. */
export function DiseasePicker({ value, onChange, overrides, onOverride, personToPerson }: {
  value: string; onChange: (k: string) => void
  overrides: Record<string, number | null>; onOverride: (o: Record<string, number | null>) => void
  personToPerson?: boolean
}) {
  const id = useId()
  const { data } = useLoad(() => once<Diseases>('/diseases'), [])
  const d = data?.diseases.find((x) => x.key === value)
  const usable = (data?.diseases ?? []).filter((x) => !personToPerson || x.person_to_person)
  return (
    <>
      <div className="field">
        <label htmlFor={id}>Disease</label>
        <select id={id} value={value} onChange={(e) => { onChange(e.target.value); onOverride({}) }}>
          {usable.map((x) => <option key={x.key} value={x.key}>{x.name}</option>)}
        </select>
        {d && <small>{d.notes} <a href={`#/diseases?disease=${d.key}`}>Sources</a></small>}
      </div>
      {d && <fieldset><legend>Its numbers</legend>
        {Object.entries(data!.fields).filter(([k]) => d.parameters[k]).map(([k, f]) => {
          const p = d.parameters[k]
          const now = k in overrides ? overrides[k] : p.value
          const changed = k in overrides && overrides[k] !== p.value
          return <NumberField key={`${value}-${k}`} label={<>{word(k)}{changed && <em className="changed"> changed</em>}</>}
            min={f.low} max={f.high} value={now} placeholder={p.value === null ? 'lifelong' : undefined}
            hint={p.low !== null && p.high !== null ? `Published range ${num(p.low)} to ${num(p.high)}. ${p.evidence}.` : `${p.evidence}.`}
            onChange={(v) => onOverride({ ...overrides, [k]: v })} />
        })}
        <button type="button" className="quiet" onClick={() => onOverride({})}>Back to catalogue values</button>
      </fieldset>}
    </>)
}
