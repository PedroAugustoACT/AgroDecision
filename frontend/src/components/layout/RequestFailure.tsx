import type { RequestState } from '../../hooks/useSingleRequest'

interface RequestFailureProps {
  state: RequestState
  title: string
  className: string
  hint?: string
  heading?: 'h2' | 'h3'
}

/** A região de alerta fica sempre no DOM: o leitor de tela anuncia a falha quando ela surge. */
export function RequestFailure({
  state,
  title,
  className,
  hint,
  heading: Heading = 'h3',
}: RequestFailureProps) {
  return (
    <div role="alert">
      {state.status === 'error' && (
        <div className={className}>
          <Heading>
            <span aria-hidden="true">⚠ </span>
            {title}
          </Heading>
          <p>{state.error.message}</p>
          {hint && <p>{hint}</p>}
        </div>
      )}
    </div>
  )
}
