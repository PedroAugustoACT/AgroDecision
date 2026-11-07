import type { MouseEvent, Ref } from 'react'
import { fieldId, VALIDATED_FIELDS } from '../../utils/validation'
import type { FieldErrors } from '../../utils/validation'
import styles from './ErrorSummary.module.css'

function focusField(event: MouseEvent, id: string) {
  event.preventDefault()
  document.getElementById(id)?.focus()
}

interface ErrorSummaryProps {
  errors: FieldErrors
  ref: Ref<HTMLDivElement>
}

/** Resumo que recebe o foco após um envio inválido e leva a cada campo com erro. */
export function ErrorSummary({ errors, ref }: ErrorSummaryProps) {
  const fields = VALIDATED_FIELDS.filter((field) => errors[field])
  if (fields.length === 0) return null
  return (
    <div
      ref={ref}
      tabIndex={-1}
      role="group"
      className={styles.summary}
      aria-labelledby="resumo-erros"
    >
      <h2 id="resumo-erros">
        <span aria-hidden="true">⚠ </span>
        {fields.length === 1
          ? 'Corrija 1 campo antes de enviar'
          : `Corrija ${fields.length} campos antes de enviar`}
      </h2>
      <ul>
        {fields.map((field) => (
          <li key={field}>
            <a href={`#${fieldId(field)}`} onClick={(event) => focusField(event, fieldId(field))}>
              {errors[field]}
            </a>
          </li>
        ))}
      </ul>
    </div>
  )
}
