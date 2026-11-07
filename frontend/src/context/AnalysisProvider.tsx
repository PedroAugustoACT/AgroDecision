import { useCallback, useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import type { AgriculturalAnalysisResponse } from '../types/api'
import { EMPTY_FORM } from '../utils/validation'
import type { CaseFormValues } from '../utils/validation'
import { AnalysisContext } from './analysisContext'

interface AnalysisProviderProps {
  children: ReactNode
  initialResult?: AgriculturalAnalysisResponse | null
}

/** Guarda o caso e o resultado atuais apenas em memória, sem histórico. */
export function AnalysisProvider({ children, initialResult = null }: AnalysisProviderProps) {
  const [formValues, setFormValues] = useState<CaseFormValues>(EMPTY_FORM)
  const [result, setResult] = useState(initialResult)

  const startNewAnalysis = useCallback(() => {
    setFormValues(EMPTY_FORM)
    setResult(null)
  }, [])

  const session = useMemo(
    () => ({ formValues, setFormValues, result, setResult, startNewAnalysis }),
    [formValues, result, startNewAnalysis],
  )

  return <AnalysisContext.Provider value={session}>{children}</AnalysisContext.Provider>
}
