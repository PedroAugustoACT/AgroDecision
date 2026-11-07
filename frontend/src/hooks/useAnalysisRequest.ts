import { useCallback, useEffect, useRef, useState } from 'react'
import { analyzeCase, ApiError } from '../services/api'
import type { AgriculturalAnalysisResponse, AgriculturalCase } from '../types/api'

export type AnalysisRequestState =
  | { status: 'idle' }
  | { status: 'loading' }
  | { status: 'error'; error: ApiError }

/**
 * Controla a requisição de análise e ignora envios enquanto outra estiver em
 * andamento. `submit` devolve `null` se o envio foi ignorado ou cancelado.
 */
export function useAnalysisRequest() {
  const [state, setState] = useState<AnalysisRequestState>({ status: 'idle' })
  // A referência muda de imediato, antes do próximo render: dois cliques seguidos
  // não geram duas requisições.
  const inFlight = useRef<AbortController | null>(null)

  useEffect(() => () => inFlight.current?.abort(), [])

  const submit = useCallback(
    async (
      agriculturalCase: AgriculturalCase,
    ): Promise<AgriculturalAnalysisResponse | ApiError | null> => {
      if (inFlight.current) return null
      const controller = new AbortController()
      inFlight.current = controller
      setState({ status: 'loading' })
      try {
        const response = await analyzeCase(agriculturalCase, controller.signal)
        setState({ status: 'idle' })
        return response
      } catch (error) {
        if (!(error instanceof ApiError)) return null
        setState({ status: 'error', error })
        return error
      } finally {
        inFlight.current = null
      }
    },
    [],
  )

  const reset = useCallback(() => setState({ status: 'idle' }), [])

  return { state, submit, reset }
}
