import { analyzeCase } from '../services/api'
import { useSingleRequest } from './useSingleRequest'

export function useAnalysisRequest() {
  return useSingleRequest(analyzeCase)
}
