export function num(x: number | null | undefined, digits = 3): string {
  if (x === null || x === undefined || !Number.isFinite(x)) return 'none'
  const a = Math.abs(x)
  if (a >= 1000) return Math.round(x).toLocaleString('en-US')
  if (a !== 0 && a < 0.001) return x.toExponential(1)
  return Number(x.toPrecision(digits)).toLocaleString('en-US', { maximumFractionDigits: 6 })
}
export const pct = (x: number, digits = 0) => `${(100 * x).toFixed(digits)}%`

const WORDS: Record<string, string> = {
  beta: 'Transmission rate', infectious_period: 'Infectious period', latent_period: 'Latent period',
  immunity_duration: 'Immunity duration', fatality: 'Fatality', asymptomatic: 'Asymptomatic share',
  relative_infectiousness: 'Asymptomatic infectiousness', lifespan: 'Lifespan',
  high_fraction: 'High-activity share', activity_ratio: 'Activity ratio',
  initial_infected: 'Initial infections', reporting: 'Share reported',
  immune_fraction: 'Share immune at start', control_reduction: 'Effect of control',
  dispersion: 'Dispersion',
  persistence: 'Persistence', persistence_ratio: 'Scaled persistence', trend: 'Trend', sir: 'SIR', seir: 'SEIR', neural: 'Neural network',
  ensemble: 'Combined', simulate: 'Simulation', fit: 'Model fit', network: 'Network', forecast: 'Forecast',
  rt: 'R over time', pandemic: 'Pandemic',
  household: 'Homes', classroom: 'Classrooms', workplace: 'Workplaces', neighbourhood: 'Neighbourhoods',
  imported: 'Arrived from elsewhere',
  r0: 'R0', cfr: 'Deaths per case', incubation_period: 'Incubation period',
  asymptomatic_fraction: 'No symptoms', dispersion_k: 'Superspreading (k)',
  immunity_years: 'Immunity (years)', vaccine_efficacy: 'Vaccine efficacy',
  serial_interval: 'Serial interval',
  S: 'Susceptible', E: 'Exposed', I: 'Infectious', A: 'Asymptomatic', R: 'Recovered', D: 'Died',
  Sh: 'Susceptible, high activity', Sl: 'Susceptible, low activity',
  Ih: 'Infectious, high activity', Il: 'Infectious, low activity',
}
export const word = (k: string) => WORDS[k] ?? k.replace(/_/g, ' ')
export const day = (iso: string) => new Date(`${iso}T00:00:00Z`)
  .toLocaleDateString('en-US', { year: 'numeric', month: 'short', day: 'numeric', timeZone: 'UTC' })
