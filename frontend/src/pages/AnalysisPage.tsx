import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { CaseForm } from '../components/form/CaseForm'
import { ErrorSummary } from '../components/form/ErrorSummary'
import { ReportAnalysis } from '../components/form/ReportAnalysis'
import { ReportPanel } from '../components/form/ReportPanel'
import { PageHeading } from '../components/layout/PageHeading'
import { useAnalysisRequest } from '../hooks/useAnalysisRequest'
import { useAnalysisSession } from '../hooks/useAnalysisSession'
import { useSingleRequest } from '../hooks/useSingleRequest'
import { analyzeReport, ApiError, extractCase } from '../services/api'
import type { ReportAnalysisResult } from '../types/api'
import {
  applyExtraction,
  isExtractableField,
  summarizeExtraction,
  validateObservations,
} from '../utils/extraction'
import type { EntryMode } from '../utils/extraction'
import {
  EMPTY_FORM,
  toAgriculturalCase,
  validateCase,
  validateField,
  validateReport,
  VALIDATED_FIELDS,
} from '../utils/validation'
import type { CaseFormValues, FieldErrors, ValidatedField } from '../utils/validation'
import styles from './AnalysisPage.module.css'

const ENTRY_MODES: readonly { mode: EntryMode; label: string }[] = [
  { mode: 'manual', label: 'Preenchimento manual' },
  { mode: 'report', label: 'Preenchimento assistido por relato textual' },
]

function isValidatedField(field: string): field is ValidatedField {
  return VALIDATED_FIELDS.some((item) => item === field)
}

export function AnalysisPage() {
  const navigate = useNavigate()
  const {
    formValues,
    setFormValues,
    setResult,
    setSubmittedCase,
    entryMode,
    setEntryMode,
    reportText,
    setReportText,
    fieldOrigins,
    setFieldOrigins,
  } = useAnalysisSession()
  const { state, submit, reset } = useAnalysisRequest()
  const extraction = useSingleRequest(extractCase)
  const reportAnalysis = useSingleRequest(analyzeReport)
  const [reportResult, setReportResult] = useState<ReportAnalysisResult | null>(null)
  const [errors, setErrors] = useState<FieldErrors>({})
  const [clearedMessage, setClearedMessage] = useState('')
  const [summaryFocusRequest, setSummaryFocusRequest] = useState(0)
  const [reportError, setReportError] = useState<string>()
  const [extractionSummary, setExtractionSummary] = useState('')
  const summaryRef = useRef<HTMLDivElement>(null)
  const reportRef = useRef<HTMLTextAreaElement>(null)
  // O usuário pode continuar digitando durante a extração, que leva alguns segundos.
  const latestForm = useRef({ formValues, fieldOrigins })

  const requiredFieldsNote = fieldOrigins.insects_observed
    ? 'Todos os campos são obrigatórios.'
    : 'Todos os campos são obrigatórios, exceto as observações visuais.'
  const isSubmitting = state.status === 'loading'
  const isExtracting =
    extraction.state.status === 'loading' || reportAnalysis.state.status === 'loading'

  useEffect(() => {
    latestForm.current = { formValues, fieldOrigins }
  }, [formValues, fieldOrigins])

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
    if (isExtractableField(field) && fieldOrigins[field]) {
      setFieldOrigins({ ...fieldOrigins, [field]: { kind: 'manual' } })
    }
    // Depois de um envio inválido, a mensagem do campo acompanha a correção.
    if (errors[field]) {
      const message = isValidatedField(field) ? validateField(field, nextValues) : undefined
      setErrors({ ...errors, [field]: message })
    }
  }

  async function handleExtract() {
    if (isExtracting || isSubmitting) return
    const message = validateReport(reportText)
    setReportError(message)
    setExtractionSummary('')
    if (message) {
      extraction.reset()
      reportRef.current?.focus()
      return
    }

    const outcome = await extraction.submit(reportText.trim())
    if (outcome === null || outcome instanceof ApiError) return

    // A extração só preenche o formulário: a análise continua sendo decisão do usuário.
    const current = latestForm.current
    const next = applyExtraction(current.formValues, current.fieldOrigins, outcome)
    setFormValues(next.values)
    setFieldOrigins(next.origins)
    setErrors({})
    reset()
    setExtractionSummary(summarizeExtraction(next.origins))
  }

  async function handleReportAnalysis() {
    if (isExtracting || isSubmitting) return
    const message = validateReport(reportText)
    setReportError(message)
    if (message) {
      reportRef.current?.focus()
      return
    }
    setReportResult(null)
    const outcome = await reportAnalysis.submit(reportText.trim())
    if (outcome === null || outcome instanceof ApiError) return
    setReportResult(outcome)
  }

  async function handleSubmit() {
    if (isSubmitting || isExtracting) return
    setClearedMessage('')

    const validationErrors = { ...validateCase(formValues), ...validateObservations(fieldOrigins) }
    if (Object.keys(validationErrors).length > 0) {
      reset()
      showFieldErrors(validationErrors)
      return
    }

    setErrors({})
    // Um resultado anterior não pode continuar visível como se fosse deste envio.
    setResult(null)
    const agriculturalCase = toAgriculturalCase(formValues)
    const outcome = await submit(agriculturalCase)
    if (outcome === null) return
    if (outcome instanceof ApiError) {
      if (Object.keys(outcome.fieldErrors).length > 0) showFieldErrors(outcome.fieldErrors)
      return
    }
    setResult(outcome)
    setSubmittedCase(agriculturalCase)
    navigate('/resultados')
  }

  function handleClear() {
    setFormValues(EMPTY_FORM)
    setFieldOrigins({})
    setReportText('')
    setReportError(undefined)
    setExtractionSummary('')
    setErrors({})
    reset()
    extraction.reset()
    reportAnalysis.reset()
    setReportResult(null)
    setClearedMessage('Formulário limpo.')
  }

  return (
    <>
      <PageHeading documentTitle="Nova análise">Nova análise</PageHeading>
      <p className={styles.intro}>
        Descreva as condições observadas no cultivo de tomateiro. Os agentes analisam o mesmo
        caso. {requiredFieldsNote}{' '}
        Os limites indicados são técnicos do protótipo, não faixas agronômicas.
      </p>

      <fieldset className={styles.mode}>
        <legend>Como deseja preencher o caso?</legend>
        {ENTRY_MODES.map(({ mode, label }) => (
          <div key={mode} className={styles.modeOption}>
            <input
              id={`modo-${mode}`}
              name="modo-preenchimento"
              type="radio"
              checked={entryMode === mode}
              onChange={() => setEntryMode(mode)}
            />
            <label htmlFor={`modo-${mode}`}>{label}</label>
          </div>
        ))}
      </fieldset>

      {entryMode === 'report' && (
        <ReportPanel
          text={reportText}
          error={reportError}
          state={extraction.state}
          isLocked={isSubmitting}
          summary={extractionSummary}
          textareaRef={reportRef}
          onTextChange={(text) => {
            setReportText(text)
            setReportError(undefined)
          }}
          onExtract={handleExtract}
        />
      )}
      {entryMode === 'report' && (
        <ReportAnalysis
          state={reportAnalysis.state}
          result={reportResult}
          isLocked={isExtracting || isSubmitting}
          onRun={handleReportAnalysis}
        />
      )}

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
        origins={fieldOrigins}
        isSubmitting={isSubmitting}
        isLocked={isExtracting}
        statusMessage={isSubmitting ? 'Enviando o caso para análise…' : clearedMessage}
        onFieldChange={handleFieldChange}
        onSubmit={handleSubmit}
        onClear={handleClear}
      />
    </>
  )
}
