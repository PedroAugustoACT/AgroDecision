import { createContext } from 'react'
import type {
  AgriculturalAnalysisResponse,
  AgriculturalCase,
  CaseExplanationResponse,
  LLMAgentResult,
} from '../types/api'
import type { EntryMode, FieldOrigins } from '../utils/extraction'
import type { CaseFormValues } from '../utils/validation'

export interface AnalysisSession {
  formValues: CaseFormValues
  setFormValues: (values: CaseFormValues) => void
  result: AgriculturalAnalysisResponse | null
  setResult: (result: AgriculturalAnalysisResponse | null) => void
  submittedCase: AgriculturalCase | null
  setSubmittedCase: (agriculturalCase: AgriculturalCase | null) => void
  llmAgentResult: LLMAgentResult | null
  setLlmAgentResult: (result: LLMAgentResult | null) => void
  entryMode: EntryMode
  setEntryMode: (mode: EntryMode) => void
  reportText: string
  setReportText: (text: string) => void
  fieldOrigins: FieldOrigins
  setFieldOrigins: (origins: FieldOrigins) => void
  explanation: CaseExplanationResponse | null
  setExplanation: (explanation: CaseExplanationResponse | null) => void
  startNewAnalysis: () => void
}

export const AnalysisContext = createContext<AnalysisSession | null>(null)
