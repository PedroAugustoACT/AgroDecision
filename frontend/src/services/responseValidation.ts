import {
  AGREEMENT_STATUSES,
  EXTRACTABLE_FIELDS,
  FIELD_STATUSES,
  HYPOTHESIS_CODES,
  NUTRITIONAL_INDICATORS,
  RULE_STATUSES,
} from '../types/api'
import type {
  AgentResult,
  AgreementStatus,
  AgriculturalAnalysisResponse,
  BayesianResult,
  CaseExplanationResponse,
  CaseExtractionResponse,
  Evidence,
  FieldSource,
  HypothesisCode,
  HypothesisProbability,
  HypothesisScore,
  LLMAgentResult,
  LLMHypothesisAssessment,
  NeuroSymbolicResult,
  ReportAnalysisResult,
  RuleAssessment,
  TrainingProvenance,
} from '../types/api'

// Conferência em tempo de execução: uma resposta fora do contrato não pode ser
// exibida como se fosse uma análise completa.

const SUM_TOLERANCE = 1e-6

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function isString(value: unknown): value is string {
  return typeof value === 'string'
}

function isUnitInterval(value: unknown): value is number {
  return typeof value === 'number' && Number.isFinite(value) && value >= 0 && value <= 1
}

function isHypothesis(value: unknown): value is HypothesisCode {
  return HYPOTHESIS_CODES.some((code) => code === value)
}

function isAgreement(value: unknown): value is AgreementStatus {
  return AGREEMENT_STATUSES.some((status) => status === value)
}

function isListOf<T>(value: unknown, check: (item: unknown) => item is T): value is T[] {
  return Array.isArray(value) && value.every(check)
}

function coversAllHypotheses(codes: HypothesisCode[]): boolean {
  return codes.length === HYPOTHESIS_CODES.length && new Set(codes).size === codes.length
}

function sumsToOne(values: number[]): boolean {
  return Math.abs(values.reduce((total, value) => total + value, 0) - 1) <= SUM_TOLERANCE
}

function hasAgentIdentity(value: Record<string, unknown>): boolean {
  return isString(value.agent_name) && isString(value.agent_version) && isString(value.case_id)
}

function isEvidence(value: unknown): value is Evidence {
  return (
    isRecord(value) &&
    isString(value.rule_id) &&
    isHypothesis(value.hypothesis) &&
    isString(value.description) &&
    isRecord(value.observed_values) &&
    Object.values(value.observed_values).every((item) =>
      ['number', 'string', 'boolean'].includes(typeof item),
    )
  )
}

function isAgentResult(value: unknown): value is AgentResult {
  return (
    isRecord(value) &&
    hasAgentIdentity(value) &&
    isListOf(value.triggered_rules, isString) &&
    isListOf(value.hypotheses, isHypothesis) &&
    isListOf(value.evidences, isEvidence) &&
    isString(value.summary)
  )
}

function isHypothesisProbability(value: unknown): value is HypothesisProbability {
  return isRecord(value) && isHypothesis(value.hypothesis) && isUnitInterval(value.probability)
}

function isBayesianResult(value: unknown): value is BayesianResult {
  return (
    isRecord(value) &&
    hasAgentIdentity(value) &&
    isListOf(value.hypotheses, isHypothesisProbability) &&
    coversAllHypotheses(value.hypotheses.map((item) => item.hypothesis)) &&
    sumsToOne(value.hypotheses.map((item) => item.probability)) &&
    isHypothesis(value.most_likely_hypothesis) &&
    isRecord(value.observed_states) &&
    Object.values(value.observed_states).every(isString)
  )
}

function isHypothesisScore(value: unknown): value is HypothesisScore {
  return (
    isRecord(value) &&
    isHypothesis(value.hypothesis) &&
    isUnitInterval(value.score) &&
    isUnitInterval(value.bayesian_probability) &&
    isUnitInterval(value.symbolic_support) &&
    isListOf(value.supporting_rules, isString)
  )
}

function isNeuroSymbolicResult(value: unknown): value is NeuroSymbolicResult {
  return (
    isRecord(value) &&
    hasAgentIdentity(value) &&
    isHypothesis(value.most_likely_hypothesis) &&
    isListOf(value.hypotheses, isHypothesisScore) &&
    coversAllHypotheses(value.hypotheses.map((item) => item.hypothesis)) &&
    sumsToOne(value.hypotheses.map((item) => item.score)) &&
    isAgreement(value.agreement) &&
    isUnitInterval(value.symbolic_weight_applied) &&
    isListOf(value.bayesian_close_hypotheses, isHypothesis) &&
    isListOf(value.final_close_hypotheses, isHypothesis) &&
    isAgentResult(value.symbolic_result) &&
    isBayesianResult(value.bayesian_result) &&
    isString(value.explanation)
  )
}

function isTrainingProvenance(value: unknown): value is TrainingProvenance {
  return (
    isRecord(value) &&
    isString(value.dataset_name) &&
    isString(value.dataset_version) &&
    typeof value.dataset_seed === 'number' &&
    typeof value.training_cases === 'number' &&
    typeof value.synthetic === 'boolean'
  )
}

function isNullableNumber(value: unknown): boolean {
  return value === null || (typeof value === 'number' && Number.isFinite(value))
}

function isNullableBoolean(value: unknown): boolean {
  return value === null || typeof value === 'boolean'
}

function isNullableString(value: unknown): boolean {
  return value === null || isString(value)
}

function isFieldSource(value: unknown): value is FieldSource {
  return (
    isRecord(value) &&
    FIELD_STATUSES.some((status) => status === value.status) &&
    isNullableString(value.source_text) &&
    isNullableString(value.note)
  )
}

export function isExtractionResponse(value: unknown): value is CaseExtractionResponse {
  if (!isRecord(value) || !isRecord(value.extracted_data) || !isRecord(value.field_sources)) {
    return false
  }
  const data = value.extracted_data
  const sources = value.field_sources
  return (
    isString(value.model) &&
    isNullableNumber(data.soil_moisture) &&
    isNullableNumber(data.temperature) &&
    isNullableNumber(data.days_since_last_irrigation) &&
    (data.nutritional_indicator === null ||
      NUTRITIONAL_INDICATORS.some((option) => option === data.nutritional_indicator)) &&
    isNullableBoolean(data.insects_observed) &&
    isNullableBoolean(data.spots_observed) &&
    EXTRACTABLE_FIELDS.every((field) => isFieldSource(sources[field]))
  )
}

function isLlmAssessment(value: unknown): value is LLMHypothesisAssessment {
  if (!isRecord(value) || !isRecord(value.citation)) return false
  const { citation } = value
  return (
    isHypothesis(value.hypothesis) &&
    isString(value.justification) &&
    isString(citation.protocol_id) &&
    isString(citation.protocol_title) &&
    isString(citation.criterion_id) &&
    isString(citation.criterion_text)
  )
}

export function isLlmAgentResult(value: unknown): value is LLMAgentResult {
  return (
    isRecord(value) &&
    hasAgentIdentity(value) &&
    isString(value.model) &&
    isString(value.protocols_version) &&
    isHypothesis(value.most_likely_hypothesis) &&
    isListOf(value.assessments, isLlmAssessment) &&
    value.assessments.length > 0 &&
    value.assessments[0].hypothesis === value.most_likely_hypothesis &&
    isString(value.disclaimer)
  )
}

function isRuleAssessment(value: unknown): value is RuleAssessment {
  return (
    isRecord(value) &&
    isString(value.rule_id) &&
    isHypothesis(value.hypothesis) &&
    RULE_STATUSES.some((status) => status === value.status) &&
    isListOf(value.missing_fields, isString)
  )
}

export function isReportAnalysisResult(value: unknown): value is ReportAnalysisResult {
  return (
    isRecord(value) &&
    hasAgentIdentity(value) &&
    isHypothesis(value.most_likely_hypothesis) &&
    isListOf(value.hypotheses, isHypothesisScore) &&
    coversAllHypotheses(value.hypotheses.map((item) => item.hypothesis)) &&
    sumsToOne(value.hypotheses.map((item) => item.score)) &&
    value.hypotheses[0].hypothesis === value.most_likely_hypothesis &&
    typeof value.tied_top === 'boolean' &&
    isListOf(value.rule_assessments, isRuleAssessment) &&
    (value.agreement === null || isAgreement(value.agreement)) &&
    isListOf(value.unknown_fields, isString) &&
    isListOf(value.decisive_fields, isString) &&
    typeof value.complete === 'boolean' &&
    isExtractionResponse(value.extraction) &&
    isString(value.disclaimer)
  )
}

export function isExplanationResponse(value: unknown): value is CaseExplanationResponse {
  return (
    isRecord(value) &&
    isString(value.case_id) &&
    isString(value.model) &&
    isString(value.explanation) &&
    value.explanation.trim() !== ''
  )
}

export function isAnalysisResponse(value: unknown): value is AgriculturalAnalysisResponse {
  return (
    isRecord(value) &&
    isString(value.case_id) &&
    isString(value.crop) &&
    isAgentResult(value.symbolic_result) &&
    isBayesianResult(value.bayesian_result) &&
    isNeuroSymbolicResult(value.neurosymbolic_result) &&
    isHypothesis(value.final_hypothesis) &&
    value.final_hypothesis === value.neurosymbolic_result.most_likely_hypothesis &&
    isAgreement(value.agreement) &&
    value.agreement === value.neurosymbolic_result.agreement &&
    isRecord(value.traceability) &&
    isString(value.traceability.coordinator_version) &&
    isTrainingProvenance(value.traceability.bayesian_training) &&
    isString(value.disclaimer) &&
    value.disclaimer.trim() !== ''
  )
}
