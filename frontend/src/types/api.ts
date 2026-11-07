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

export const EXTRACTABLE_FIELDS = [
  'soil_moisture',
  'temperature',
  'days_since_last_irrigation',
  'nutritional_indicator',
  'insects_observed',
  'spots_observed',
] as const
export type ExtractableField = (typeof EXTRACTABLE_FIELDS)[number]

export const FIELD_STATUSES = ['identified', 'not_reported', 'needs_confirmation'] as const
export type FieldStatus = (typeof FIELD_STATUSES)[number]

export interface FieldSource {
  status: FieldStatus
  source_text: string | null
  note: string | null
}

/** `null` significa desconhecido: não equivale a `false` nem a zero. */
export interface ExtractedAgriculturalData {
  soil_moisture: number | null
  temperature: number | null
  days_since_last_irrigation: number | null
  nutritional_indicator: NutritionalIndicator | null
  insects_observed: boolean | null
  spots_observed: boolean | null
}

export interface CaseExtractionResponse {
  extracted_data: ExtractedAgriculturalData
  field_sources: Record<ExtractableField, FieldSource>
  model: string
}

export interface ProtocolCitation {
  protocol_id: string
  protocol_title: string
  criterion_id: string
  criterion_text: string
}

export interface LLMHypothesisAssessment {
  hypothesis: HypothesisCode
  justification: string
  citation: ProtocolCitation
}

/** Opinião do agente LLM: não define `final_hypothesis`. */
export interface LLMAgentResult {
  agent_name: string
  agent_version: string
  case_id: string
  model: string
  protocols_version: string
  most_likely_hypothesis: HypothesisCode
  assessments: LLMHypothesisAssessment[]
  attempts: number
  disclaimer: string
}

export const RULE_STATUSES = ['fired', 'not_fired', 'undetermined'] as const
export type RuleStatus = (typeof RULE_STATUSES)[number]

export interface RuleAssessment {
  rule_id: string
  hypothesis: HypothesisCode
  status: RuleStatus
  missing_fields: string[]
}

export interface ReportAnalysisResult {
  case_id: string
  most_likely_hypothesis: HypothesisCode
  /** Com empate, `most_likely_hypothesis` é só um desempate, não uma conclusão. */
  tied_top: boolean
  hypotheses: HypothesisScore[]
  rule_assessments: RuleAssessment[]
  agreement: AgreementStatus | null
  unknown_fields: string[]
  decisive_fields: string[]
  complete: boolean
  observed_states: Record<string, string>
  explanation: string
  agent_name: string
  agent_version: string
  extraction: CaseExtractionResponse
  disclaimer: string
}

export interface CaseExplanationResponse {
  case_id: string
  explanation: string
  model: string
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
