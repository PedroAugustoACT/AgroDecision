import { useCallback, useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import type {
  AgriculturalAnalysisResponse,
  AgriculturalCase,
  CaseExplanationResponse,
  LLMAgentResult,
} from '../types/api'
import type { EntryMode, FieldOrigins } from '../utils/extraction'
import { EMPTY_FORM } from '../utils/validation'
import type { CaseFormValues } from '../utils/validation'
import { AnalysisContext } from './analysisContext'

interface AnalysisProviderProps {
  children: ReactNode
  initialResult?: AgriculturalAnalysisResponse | null
  initialCase?: AgriculturalCase | null
}

/** Guarda o caso e o resultado atuais apenas em memória, sem histórico. */
export function AnalysisProvider({
  children,
  initialResult = null,
  initialCase = null,
}: AnalysisProviderProps) {
  const [formValues, setFormValues] = useState<CaseFormValues>(EMPTY_FORM)
  const [result, setStoredResult] = useState(initialResult)
  const [entryMode, setEntryMode] = useState<EntryMode>('manual')
  const [reportText, setReportText] = useState('')
  const [fieldOrigins, setFieldOrigins] = useState<FieldOrigins>({})
  const [explanation, setExplanation] = useState<CaseExplanationResponse | null>(null)
  const [submittedCase, setSubmittedCase] = useState(initialCase)
  const [llmAgentResult, setLlmAgentResult] = useState<LLMAgentResult | null>(null)

  // Explicação e opinião do agente LLM só valem para o resultado que as originou.
  const setResult = useCallback((next: AgriculturalAnalysisResponse | null) => {
    setStoredResult(next)
    setExplanation(null)
    setLlmAgentResult(null)
  }, [])

  const startNewAnalysis = useCallback(() => {
    setFormValues(EMPTY_FORM)
    setResult(null)
    setSubmittedCase(null)
    setEntryMode('manual')
    setReportText('')
    setFieldOrigins({})
  }, [setResult])

  const session = useMemo(
    () => ({
      formValues,
      setFormValues,
      result,
      setResult,
      submittedCase,
      setSubmittedCase,
      llmAgentResult,
      setLlmAgentResult,
      entryMode,
      setEntryMode,
      reportText,
      setReportText,
      fieldOrigins,
      setFieldOrigins,
      explanation,
      setExplanation,
      startNewAnalysis,
    }),
    [
      formValues,
      result,
      setResult,
      submittedCase,
      llmAgentResult,
      entryMode,
      reportText,
      fieldOrigins,
      explanation,
      startNewAnalysis,
    ],
  )

  return <AnalysisContext.Provider value={session}>{children}</AnalysisContext.Provider>
}
