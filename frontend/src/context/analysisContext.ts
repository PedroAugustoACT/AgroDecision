import { createContext } from 'react'
import type { AgriculturalAnalysisResponse } from '../types/api'
import type { CaseFormValues } from '../utils/validation'

export interface AnalysisSession {
  formValues: CaseFormValues
  setFormValues: (values: CaseFormValues) => void
  result: AgriculturalAnalysisResponse | null
  setResult: (result: AgriculturalAnalysisResponse | null) => void
  startNewAnalysis: () => void
}

export const AnalysisContext = createContext<AnalysisSession | null>(null)
