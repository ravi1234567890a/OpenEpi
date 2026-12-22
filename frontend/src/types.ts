export type Num = number | null
export type Kind = 'simulate' | 'fit' | 'network' | 'forecast' | 'rt'
export interface Parameter { name: string; default: number; low: number; high: number; description: string; unit: string }
export interface Model {
  key: string; name: string; description: string; compartments: string[]; assumptions: string[]
  parameters: Parameter[]; reactions: { name: string; change: Record<string, number>; infection: boolean }[]
}
export interface Models { models: Model[]; extras: Record<string, string> }
export interface DatasetInfo {
  key: string; name: string; disease: string; place: string; kind: 'incidence' | 'prevalence'
  interval: number; population: number; citation: string; notes: string
  source: { url?: string; license?: string }; control_date: string | null; control_day: number | null
  total: number | null; observations: number
}
export interface Issue { level: 'error' | 'warning'; message: string }
export interface Dataset extends DatasetInfo { dates: string[]; counts: Num[]; issues: Issue[] }
export interface Datasets { bundled: DatasetInfo[]; imported: DatasetInfo[]; covid: string[] }
export interface World {
  weeks: string[]; places: { name: string; iso3: string; lat: number; lon: number; population: number }[]
  cases: Num[][]; citation: string
}
export interface Bands { low: number[]; q25: number[]; median: number[]; q75: number[]; high: number[] }
export interface SimResult {
  kind: 'simulate'; t: number[]; compartments: Record<string, number[]>; new_cases: number[]
  analysis: { r0: number; growth_rate: number; doubling_time: Num; herd_immunity_threshold: Num; final_size: Num }
  totals: { infections: number; cases: number; attack_rate: number; peak_day: number; peak_new_cases: number; deaths: Num }
  stochastic?: { runs: number; new_cases: Bands; examples: number[][]; final_infections: number[]; died_out: number }
}
export interface Profile { name: string; low: Num; high: Num; threshold: number; values: number[]; log_likelihood: number[] }
export interface PostSummary { median: number; low: number; high: number; rhat: number; ess: number }
export interface FitResult {
  kind: 'fit'; dataset: DatasetInfo; dates: string[]; observed: Num[]; fitted: number[]
  estimates: Record<string, number>; fixed: Record<string, number>; r0: number
  aicc: Num; bic: number; rmse: number; profiles: Profile[]; warnings: string[]
  posterior?: {
    summary: Record<string, PostSummary>; converged: boolean; predictive: Bands
    r0: { low: number; median: number; high: number }; draws: Record<string, number[]>
  }
}
export interface NetResult {
  kind: 'network'; t: number[]; infectious: Bands; examples: number[][]; well_mixed: number[]
  attack_rate: { network: number[]; well_mixed: number }; r0: { network: number; well_mixed: number }
  network: { people: number; contacts: number; mean_degree: number; max_degree: number; clustering: number; largest_component: number }
  degree_distribution: { degree: number[]; people: number[] }
  sample: { edges: [number, number][]; degree: number[]; infected_on: number[] }
}
export interface Score { method: string; forecasts: number; wis: number; mae: number; cover50: number; cover95: number; relative_wis: Num }
export interface ForecastRow { method: string; origin: number; horizon: number; observed: number; median: number; low: number; high: number }
export interface ForecastResult {
  kind: 'forecast'; dataset: DatasetInfo; dates: string[]; observed: Num[]; origins: number[]
  scores: Score[]; by_horizon: (Score & { horizon: number })[]; forecasts: ForecastRow[]
}
export interface RtResult {
  kind: 'rt'; dataset: DatasetInfo; dates: string[]; observed: Num[]; observed_dates: string[]
  low: number[]; median: number[]; high: number[]
}
export type Result = SimResult | FitResult | NetResult | ForecastResult | RtResult
export interface ExperimentInfo {
  id: string; name: string; notes: string; kind: Kind; spec: Record<string, unknown>
  fingerprint: string; environment: Record<string, string>; created: string
}
export interface Experiment extends ExperimentInfo { result: Result }
export interface StudyRow {
  method: string; relative_wis: number; low: number; high: number; relative_wis_natural: number
  better_in: number; cover50: number; cover95: number; forecasts: number
}
export interface Study {
  recovery: { runs: number; truth: Record<string, number>; parameters: Record<string, { coverage: number; median_estimate: number }> }
  structure: {
    dataset: string; name: string; delta_aicc_seir: number
    models: { model: string; r0: number[]; aicc: number; at_bounds: string[]; converged: boolean }[]
  }[]
  forecasting: {
    countries: number; origins: number; forecasts_per_method: number; first_origin: string; last_target: string
    overall: StudyRow[]; fairer_baseline: StudyRow[]; by_horizon: Record<string, StudyRow[]>; by_phase: Record<string, StudyRow[]>
    neural: { training_windows: number }
    example: { country: string; weeks: string[]; observed: Num[]; forecasts: Record<string, Record<string, number[][]>> }
  }
}
