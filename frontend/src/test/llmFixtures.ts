import { EXTRACTABLE_FIELDS } from '../types/api'
import type {
  AgriculturalCase,
  CaseExplanationResponse,
  CaseExtractionResponse,
  ExtractableField,
  FieldSource,
  LLMAgentResult,
  ReportAnalysisResult,
} from '../types/api'
import { analysisResponse } from './helpers'

const NOT_REPORTED: FieldSource = { status: 'not_reported', source_text: null, note: null }

/** Resposta de extração em que os campos omitidos não foram mencionados. */
export function extractionResponse(
  data: Partial<CaseExtractionResponse['extracted_data']> = {},
  sources: Partial<Record<ExtractableField, Partial<FieldSource>>> = {},
): CaseExtractionResponse {
  const fieldSources = Object.fromEntries(
    EXTRACTABLE_FIELDS.map((field) => [
      field,
      field in data
        ? { status: 'identified', source_text: `trecho de ${field}`, note: null }
        : { ...NOT_REPORTED, ...sources[field] },
    ]),
  ) as Record<ExtractableField, FieldSource>
  return {
    extracted_data: {
      soil_moisture: null,
      temperature: null,
      days_since_last_irrigation: null,
      nutritional_indicator: null,
      insects_observed: null,
      spots_observed: null,
      ...data,
    },
    field_sources: fieldSources,
    model: 'qwen3:4b',
  }
}

export const explanationResponse: CaseExplanationResponse = {
  case_id: analysisResponse.case_id,
  explanation: 'A hipótese final indicada é H1.\n\nLimitações: dados sintéticos.',
  model: 'qwen3:4b',
}

export const submittedCase: AgriculturalCase = {
  case_id: analysisResponse.case_id,
  crop: 'tomateiro',
  soil_moisture: 20,
  temperature: 38,
  days_since_last_irrigation: 6,
  nutritional_indicator: 'normal',
  insects_observed: false,
  spots_observed: false,
}

export const llmAgentResult: LLMAgentResult = {
  agent_name: 'llm',
  agent_version: '1.0.0',
  case_id: analysisResponse.case_id,
  model: 'qwen3:4b',
  protocols_version: '1.0.0',
  most_likely_hypothesis: 'H2',
  assessments: [
    {
      hypothesis: 'H2',
      justification: 'A temperatura de 38 °C está acima de 35 °C.',
      citation: {
        protocol_id: 'PROT-H2',
        protocol_title: 'Estresse térmico',
        criterion_id: 'C-H2-1',
        criterion_text: 'A temperatura está acima de 35 °C.',
      },
    },
  ],
  attempts: 1,
  disclaimer: 'Opinião de um modelo de linguagem; não define a hipótese final.',
}

export const reportAnalysisResult: ReportAnalysisResult = {
  case_id: 'RELATO-1',
  most_likely_hypothesis: 'H4',
  tied_top: false,
  hypotheses: [
    { hypothesis: 'H4', score: 0.6, bayesian_probability: 0.4, symbolic_support: 1, supporting_rules: ['RULE_BIOTIC_001'] },
    { hypothesis: 'H1', score: 0.2, bayesian_probability: 0.3, symbolic_support: 0, supporting_rules: [] },
    { hypothesis: 'H0', score: 0.1, bayesian_probability: 0.15, symbolic_support: 0, supporting_rules: [] },
    { hypothesis: 'H2', score: 0.05, bayesian_probability: 0.08, symbolic_support: 0, supporting_rules: [] },
    { hypothesis: 'H3', score: 0.05, bayesian_probability: 0.07, symbolic_support: 0, supporting_rules: [] },
  ],
  rule_assessments: [
    { rule_id: 'RULE_WATER_001', hypothesis: 'H1', status: 'undetermined', missing_fields: ['days_since_last_irrigation'] },
    { rule_id: 'RULE_BIOTIC_001', hypothesis: 'H4', status: 'fired', missing_fields: [] },
    { rule_id: 'RULE_BASELINE_001', hypothesis: 'H0', status: 'not_fired', missing_fields: [] },
  ],
  agreement: 'agreement',
  unknown_fields: ['days_since_last_irrigation'],
  decisive_fields: ['days_since_last_irrigation'],
  complete: false,
  observed_states: { soil_moisture: 'baixa' },
  explanation: 'Hipótese mais pontuada: H4.',
  agent_name: 'neurosymbolic_report',
  agent_version: '1.0.0',
  extraction: extractionResponse({ soil_moisture: 20, insects_observed: true }),
  disclaimer: 'Análise preliminar experimental.',
}
