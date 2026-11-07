import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError } from '../services/api'

export type RequestState =
  | { status: 'idle' }
  | { status: 'loading' }
  | { status: 'error'; error: ApiError }

/**
 * Controla uma requisição e ignora envios enquanto outra estiver em andamento.
 * `submit` devolve `null` se o envio foi ignorado ou cancelado.
 */
export function useSingleRequest<TInput, TOutput>(
  request: (input: TInput, signal: AbortSignal) => Promise<TOutput>,
) {
  const [state, setState] = useState<RequestState>({ status: 'idle' })
  // A referência muda de imediato, antes do próximo render: dois cliques seguidos
  // não geram duas requisições.
  const inFlight = useRef<AbortController | null>(null)

  useEffect(() => () => inFlight.current?.abort(), [])

  const submit = useCallback(
    async (input: TInput): Promise<TOutput | ApiError | null> => {
      if (inFlight.current) return null
      const controller = new AbortController()
      inFlight.current = controller
      setState({ status: 'loading' })
      try {
        const response = await request(input, controller.signal)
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
    [request],
  )

  const reset = useCallback(() => setState({ status: 'idle' }), [])

  return { state, submit, reset }
}
