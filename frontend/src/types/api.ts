// Contratos da API. Espelham os modelos Pydantic de app/models/.

export const HYPOTHESIS_CODES = ['H0', 'H1', 'H2', 'H3', 'H4'] as const
export type HypothesisCode = (typeof HYPOTHESIS_CODES)[number]

export const NUTRITIONAL_INDICATORS = ['baixo', 'normal', 'alto', 'desconhecido'] as const
export type NutritionalIndicator = (typeof NUTRITIONAL_INDICATORS)[number]

export const AGREEMENT_STATUSES = ['agreement', 'partial_agreement', 'divergence'] as const
export type AgreementStatus = (typeof AGREEMENT_STATUSES)[number]

export type ObservedValue = number | string | boolean

/** `expected_class` não faz parte do contrato: a API o rejeita com HTTP 422. */
export interface AgriculturalCase {
  case_id: string
  crop: 'tomateiro'
  soil_moisture: number
  temperature: number
  days_since_last_irrigation: number
  nutritional_indicator: NutritionalIndicator
  insects_observed: boolean
  spots_observed: boolean
}

export interface Evidence {
  rule_id: string
  hypothesis: HypothesisCode
  description: string
  observed_values: Record<string, ObservedValue>
}

export interface AgentResult {
  agent_name: string
  agent_version: string
  case_id: string
  triggered_rules: string[]
  hypotheses: HypothesisCode[]
  evidences: Evidence[]
  summary: string
}

export interface HypothesisProbability {
  hypothesis: HypothesisCode
  probability: number
}

export interface BayesianResult {
  agent_name: string
  agent_version: string
  case_id: string
  hypotheses: HypothesisProbability[]
  most_likely_hypothesis: HypothesisCode
  observed_states: Record<string, string>
}

export interface HypothesisScore {
  hypothesis: HypothesisCode
  score: number
  bayesian_probability: number
  symbolic_support: number
  supporting_rules: string[]
}

export interface NeuroSymbolicResult {
  agent_name: string
  agent_version: string
  case_id: string
  most_likely_hypothesis: HypothesisCode
  hypotheses: HypothesisScore[]
  agreement: AgreementStatus
  symbolic_weight_applied: number
  bayesian_close_hypotheses: HypothesisCode[]
  final_close_hypotheses: HypothesisCode[]
  symbolic_result: AgentResult
  bayesian_result: BayesianResult
  explanation: string
}

export interface TrainingProvenance {
  dataset_name: string
  dataset_version: string
  dataset_seed: number
  training_cases: number
  synthetic: boolean
}

export interface AnalysisTraceability {
  coordinator_version: string
  bayesian_training: TrainingProvenance
}

export interface AgriculturalAnalysisResponse {
  case_id: string
  crop: string
  symbolic_result: AgentResult
  bayesian_result: BayesianResult
  neurosymbolic_result: NeuroSymbolicResult
  final_hypothesis: HypothesisCode
  agreement: AgreementStatus
  traceability: AnalysisTraceability
  disclaimer: string
}
