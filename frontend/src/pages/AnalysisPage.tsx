import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { CaseForm } from '../components/form/CaseForm'
import { ErrorSummary } from '../components/form/ErrorSummary'
import { PageHeading } from '../components/layout/PageHeading'
import { useAnalysisRequest } from '../hooks/useAnalysisRequest'
import { useAnalysisSession } from '../hooks/useAnalysisSession'
import { ApiError } from '../services/api'
import {
  EMPTY_FORM,
  toAgriculturalCase,
  validateCase,
  validateField,
  VALIDATED_FIELDS,
} from '../utils/validation'
import type { CaseFormValues, FieldErrors, ValidatedField } from '../utils/validation'
import styles from './AnalysisPage.module.css'

function isValidatedField(field: string): field is ValidatedField {
  return VALIDATED_FIELDS.some((item) => item === field)
}

export function AnalysisPage() {
  const navigate = useNavigate()
  const { formValues, setFormValues, setResult } = useAnalysisSession()
  const { state, submit, reset } = useAnalysisRequest()
  const [errors, setErrors] = useState<FieldErrors>({})
  const [clearedMessage, setClearedMessage] = useState('')
  const [summaryFocusRequest, setSummaryFocusRequest] = useState(0)
  const summaryRef = useRef<HTMLDivElement>(null)

  const isSubmitting = state.status === 'loading'

  useEffect(() => {
    if (summaryFocusRequest > 0) summaryRef.current?.focus()
  }, [summaryFocusRequest])

  function showFieldErrors(fieldErrors: FieldErrors) {
    setErrors(fieldErrors)
    setSummaryFocusRequest((request) => request + 1)
  }

  function handleFieldChange<K extends keyof CaseFormValues>(field: K, value: CaseFormValues[K]) {
    const nextValues = { ...formValues, [field]: value }
    setFormValues(nextValues)
    setClearedMessage('')
    // Depois de um envio inválido, a mensagem do campo acompanha a correção.
    if (isValidatedField(field) && errors[field]) {
      setErrors({ ...errors, [field]: validateField(field, nextValues) })
    }
  }

  async function handleSubmit() {
    if (isSubmitting) return
    setClearedMessage('')

    const validationErrors = validateCase(formValues)
    if (Object.keys(validationErrors).length > 0) {
      reset()
      showFieldErrors(validationErrors)
      return
    }

    setErrors({})
    // Um resultado anterior não pode continuar visível como se fosse deste envio.
    setResult(null)
    const outcome = await submit(toAgriculturalCase(formValues))
    if (outcome === null) return
    if (outcome instanceof ApiError) {
      if (Object.keys(outcome.fieldErrors).length > 0) showFieldErrors(outcome.fieldErrors)
      return
    }
    setResult(outcome)
    navigate('/resultados')
  }

  function handleClear() {
    setFormValues(EMPTY_FORM)
    setErrors({})
    reset()
    setClearedMessage('Formulário limpo.')
  }

  return (
    <>
      <PageHeading documentTitle="Nova análise">Nova análise</PageHeading>
      <p className={styles.intro}>
        Descreva as condições observadas no cultivo de tomateiro. Os três agentes analisam o mesmo
        caso. Todos os campos são obrigatórios, exceto as observações visuais. Os limites indicados
        são técnicos do protótipo, não faixas agronômicas.
      </p>

      <div role="alert">
        {state.status === 'error' && (
          <div className={styles.apiError}>
            <h2>
              <span aria-hidden="true">⚠ </span>
              Não foi possível concluir a análise
            </h2>
            <p>{state.error.message}</p>
          </div>
        )}
      </div>

      <ErrorSummary ref={summaryRef} errors={errors} />

      <CaseForm
        values={formValues}
        errors={errors}
        isSubmitting={isSubmitting}
        statusMessage={isSubmitting ? 'Enviando o caso para análise…' : clearedMessage}
        onFieldChange={handleFieldChange}
        onSubmit={handleSubmit}
        onClear={handleClear}
      />
    </>
  )
}
