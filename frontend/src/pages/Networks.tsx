import { useEffect, useRef, useState } from 'react'
import { ResultView } from '../results'
import type { NetResult } from '../types'
import { Check, NumberField, Save, Select, useRun, Workbench } from '../ui'

const KINDS: Record<string, [string, string]> = {
  scale_free: ['With hubs', 'A few people have very many contacts.'],
  random: ['Random', 'Contacts fall at random, so most people have a similar number.'],
  small_world: ['Small world', 'Mostly local contacts with a few long-distance ones.'],
}

export default function Networks() {
  const [kind, setKind] = useState('scale_free')
  const [hubs, setHubs] = useState(false)
  const [s, set] = useState<Record<string, number | null>>({ people: 2000, mean_degree: 8, rewiring: 10, per_contact_rate: 0.06,
    infectious_period: 5, latent_period: 0, initial: 5, days: 100, runs: 40, immunise: 0, seed: 1 })
  const run = useRun<NetResult>('network')
  const f = (k: string, label: string, min: number, max: number, unit?: string, hint?: string, integer?: boolean) =>
    <NumberField label={label} unit={unit} hint={hint} min={min} max={max} integer={integer} value={s[k]} onChange={(v) => set({ ...s, [k]: v })} />
  const submit = () => run.go({ ...s, network: kind, target_hubs: hubs, rewiring: (s.rewiring ?? 0) / 100, immunise: (s.immunise ?? 0) / 100 })
  const started = useRef(false)
  useEffect(() => { if (!started.current) { started.current = true; void submit() } })
  return (
    <Workbench title="Spread on a contact network" intro="Most models assume everyone meets everyone. Here only people who are connected can infect each other."
      busy={run.busy} onRun={submit} action="Run on network" error={run.error}
      controls={<>
        <Select label="Network" value={kind} onChange={setKind} options={Object.entries(KINDS).map(([k, v]) => [k, v[0]])} hint={KINDS[kind][1]} />
        <fieldset><legend>People and contacts</legend>
          {f('people', 'People', 50, 10000, undefined, undefined, true)}{f('mean_degree', 'Average contacts each', 2, 40)}
          {kind === 'small_world' && f('rewiring', 'Long-distance contacts', 0, 100, '%')}
        </fieldset>
        <fieldset><legend>Disease</legend>
          {f('per_contact_rate', 'Transmission rate per contact', 0, 5, 'per day')}{f('infectious_period', 'Infectious period', 0.5, 60, 'days')}
          {f('latent_period', 'Latent period', 0, 60, 'days', '0 means infectious at once.')}{f('initial', 'Infected at the start', 1, 1000, undefined, undefined, true)}
        </fieldset>
        <fieldset><legend>Vaccination beforehand</legend>
          {f('immunise', 'Share vaccinated', 0, 95, '%')}<Check label="Vaccinate the best-connected first" value={hubs} onChange={setHubs} />
        </fieldset>
        <fieldset><legend>Simulation</legend>
          {f('days', 'Days', 5, 365, undefined, undefined, true)}{f('runs', 'Runs', 1, 100, undefined, undefined, true)}{f('seed', 'Random seed', 0, 4294967295, undefined, undefined, true)}
        </fieldset>
      </>}>
      {run.result ? <><ResultView r={run.result} /><Save kind="network" spec={run.spec} /></> : !run.error && <p>Running…</p>}
    </Workbench>)
}
