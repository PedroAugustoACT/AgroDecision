import { useContext } from 'react'
import { AnalysisContext } from '../context/analysisContext'
import type { AnalysisSession } from '../context/analysisContext'

export function useAnalysisSession(): AnalysisSession {
  const session = useContext(AnalysisContext)
  if (!session) throw new Error('useAnalysisSession exige um AnalysisProvider.')
  return session
}
