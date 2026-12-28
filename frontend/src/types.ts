export type Num = number | null
export type Kind = 'simulate' | 'fit' | 'network' | 'forecast' | 'rt' | 'population' | 'pandemic' | 'scenarios'
export interface Parameter { name: string; default: number; low: number; high: number; description: string; unit: string }
export interface Model {
  key: string; name: string; description: string; compartments: string[]; assumptions: string[]
  groups: { label: string; key: string }[]
  parameters: Parameter[]; reactions: { name: string; change: Record<string, number>; infection: boolean }[]
}
export interface Models { models: Model[]; extras: Record<string, string> }
/** A model built with additions (POST /api/structure). */
export interface ModelInfo {
  key: string; compartments: string[]; size: number; groups: { label: string; key: string }[]
  parameters: Parameter[]; assumptions: string[]
}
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
  by_group?: { label: string; people: number; attack_rate: number; peak_day: number }[]
  counts?: Record<string, number[]>
  hospital?: { ward: number[]; icu: number[]; ward_beds: number; icu_beds: number; days_over_ward_beds: number
    days_over_icu_beds: number; admissions: number; deaths: number }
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
export type Result = SimResult | FitResult | NetResult | ForecastResult | RtResult | PopulationResult | PandemicResult | ScenarioResult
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

export interface Value { value: number | null; low: number | null; high: number | null; source: string; evidence: string; note?: string }
export interface Check { status: 'checked' | 'database' | 'assumption' | 'unverified'; label: string; against?: string; where?: string; says?: string; result: string; on?: string; also?: string }
export interface DiseaseInfo {
  key: string; name: string; pathogen: string; route: string; route_description: string
  notes: string; person_to_person: boolean; parameters: Record<string, Value>
  checks?: Record<string, Check>
  severity_by_age: [string, number, number, string] | null
}
export interface Diseases { diseases: DiseaseInfo[]; fields: Record<string, { low: number; high: number; label: string }>; warning: string }
export interface CountryInfo { code: string; name: string; lat: number; lon: number; household_size: number | null; gdp_per_capita: number | null; population: number; ages: Record<string, number[]> }
export interface Countries { bands: string[]; years: number[]; countries: CountryInfo[]; sources: Record<string, { name: string; license: string; url?: string }> }
export interface PopulationResult {
  kind: 'population'
  disease: { key: string; name: string; values: Record<string, number | null>; changed: string[] }
  population: { people: number; country: string; year: number; mean_age: number; age_counts: number[]
    households: number; mean_household_size: number; household_sizes: number[]; schools: number
    classes: number; mean_class_size: number; workplaces: number; in_school: number; in_work: number
    mean_school_size: number; mean_workplace_size: number }
  calibration: { intended_r0: number; measured_r0: number; scale: number }
  days: number[]; infections: number[]; runs: number[][] | null
  compartments: Record<string, number[]>; vaccinated: number[]
  by_setting: Record<string, number[]>; infections_by_age: number[]; deaths_by_age: number[]
  offspring_counts: number[]; top_fifth_share: number; died_out: number; note: string; run_shown: string
  by_city: { name: string; infections: number[]; attack_rate: number }[] | null
  totals: { attack_rate: number; deaths: number; peak_day: number; peak_infections: number; people: number; deaths_per_100k: number }
}
export interface PandemicCountry {
  code: string; name: string; infections: number; deaths: number; arrival_day: number
  peak_day: number; immune_share: number; vaccinated_share: number; population: number
}
export interface PandemicResult {
  kind: 'pandemic'
  disease: { key: string; name: string; values: Record<string, number | null>; changed: string[] }
  dates: string[]; infections: number[]; deaths: number[]
  totals: { infections: number; deaths: number; infections_per_person: number; peak_day: number
    peak_infections: number; countries_reached: number; days_to_half_the_world: number; population: number }
  countries: PandemicCountry[]; worst: { code: string; name: string; deaths: number }[]
  arrival_day: number[]; infections_by_age: number[]; deaths_by_age: number[]
  daily_by_country: Record<string, number[]>; measures_on: number[]; immune_share: number[]; note: string
  places: { name: string; country: string; people: number; infections: number[]; peak_day: number; measure_days: number }[]
}

interface Range { median: number; lo: number; hi: number; q25: number; q75: number; mean: number }
interface Series { p025: number[]; p25: number[]; median: number[]; p75: number[]; p975: number[] }
export interface ScenarioOutcome {
  name: string
  summary: Record<string, Range>
  series: { infections: Series; deaths: Series; hospital: Series }
  deaths_by_age: number[]; infections_by_age: number[]
  probability_capacity_exceeded?: number
  doses_given?: Range
  versus_baseline?: Record<string, Range & { probability_positive: number; percent_median: number }>
}
export interface ScenarioResult {
  kind: 'scenarios'; country: string; country_name: string; dates: string[]; population: number; samples: number
  capacity: number | null
  disease: { key: string; name: string; values: Record<string, number | null>; changed: string[]; evidence: Record<string, string> }
  ranges: Record<string, [number, number]>
  scenarios: ScenarioOutcome[]
  assumptions: { hospital: { fraction: number; delay_days: number; stay_days: number; beds_per_100k: number | null }; note: string; paired: string }
  inputs: Record<string, Range>
  sensitivity?: {
    inputs: string[]; prcc?: Record<string, Record<string, number>>
    tornado?: { deaths_at_most_likely: number; infections_at_most_likely: number
      rows: { input: string; most_likely: number; low: { value: number; deaths: number; infections: number }; high: { value: number; deaths: number; infections: number } }[] }
  }
}
