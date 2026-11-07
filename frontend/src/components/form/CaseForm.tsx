import type { FormEvent } from 'react'
import { isPendingOrigin } from '../../utils/extraction'
import type { FieldOrigin, FieldOrigins } from '../../utils/extraction'
import { fieldId } from '../../utils/validation'
import type {
  CaseFormValues,
  FieldErrors,
  ObservationField,
  ValidatedField,
} from '../../utils/validation'
import styles from './CaseForm.module.css'

function FieldError({ id, message }: { id: string; message: string }) {
  return (
    <p id={id} className={styles.error}>
      <span aria-hidden="true">⚠ </span>
      Erro: {message}
    </p>
  )
}

function originText(origin: FieldOrigin): string {
  const quoted = (text: string | null) => (text ? ` Trecho do relato: “${text}”.` : '')
  switch (origin.kind) {
    case 'report':
      return `Origem: identificado no relato.${quoted(origin.sourceText)}`
    case 'not_reported':
      return 'Pendente: não mencionado no relato. Informe este dado.'
    case 'needs_confirmation':
      return `Pendente: requer confirmação. ${origin.note ?? ''}${quoted(origin.sourceText)}`
    case 'manual':
      return 'Origem: informado ou corrigido por você.'
  }
}

function FieldOriginNote({ id, origin }: { id: string; origin: FieldOrigin }) {
  const pending = isPendingOrigin(origin)
  const className = pending
    ? `${styles.origin} ${styles.originPending}`
    : origin.kind === 'report'
      ? `${styles.origin} ${styles.originReport}`
      : styles.origin
  return (
    <p id={id} className={className}>
      {!pending && <span aria-hidden="true">{origin.kind === 'report' ? '✓ ' : '✎ '}</span>}
      {originText(origin)}
    </p>
  )
}

function describedBy(ids: (string | false | undefined)[]): string | undefined {
  return ids.filter(Boolean).join(' ') || undefined
}

interface TextFieldProps {
  field: Exclude<ValidatedField, 'nutritional_indicator'>
  label: string
  hint: string
  inputMode: 'text' | 'decimal' | 'numeric'
  value: string
  error?: string
  origin?: FieldOrigin
  onChange: (value: string) => void
}

function TextField({
  field,
  label,
  hint,
  inputMode,
  value,
  error,
  origin,
  onChange,
}: TextFieldProps) {
  const id = fieldId(field)
  const hintId = `${id}-dica`
  const errorId = `${id}-erro`
  const originId = `${id}-origem`
  return (
    <div className={styles.field}>
      <label htmlFor={id}>{label}</label>
      <p id={hintId} className={styles.hint}>
        {hint}
      </p>
      <input
        id={id}
        name={field}
        type="text"
        inputMode={inputMode}
        autoComplete="off"
        required
        value={value}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy([hintId, origin && originId, error && errorId])}
        onChange={(event) => onChange(event.target.value)}
      />
      {(origin || error) && (
        <div>
          {origin && <FieldOriginNote id={originId} origin={origin} />}
          {error && <FieldError id={errorId} message={error} />}
        </div>
      )}
    </div>
  )
}

interface ObservationControlProps {
  field: ObservationField
  label: string
  value: boolean
  error?: string
  origin?: FieldOrigin
  onChange: (value: boolean) => void
}

/**
 * Sem relato, é a caixa de seleção comum. Com relato, a caixa não distingue "não"
 * de "não informado": a resposta passa a ser Sim/Não, sem opção inicial marcada.
 */
function ObservationControl({
  field,
  label,
  value,
  error,
  origin,
  onChange,
}: ObservationControlProps) {
  const id = fieldId(field)
  if (!origin) {
    return (
      <div className={styles.checkbox}>
        <input
          id={id}
          name={field}
          type="checkbox"
          checked={value}
          onChange={(event) => onChange(event.target.checked)}
        />
        <label htmlFor={id}>{label}</label>
      </div>
    )
  }

  const originId = `${id}-origem`
  const errorId = `${id}-erro`
  const answered = !isPendingOrigin(origin)
  return (
    <fieldset
      className={styles.observation}
      aria-describedby={describedBy([originId, error && errorId])}
    >
      <legend>{label}</legend>
      <div className={styles.radios}>
        <div className={styles.checkbox}>
          <input
            id={id}
            name={field}
            type="radio"
            checked={answered && value}
            onChange={() => onChange(true)}
          />
          <label htmlFor={id}>Sim</label>
        </div>
        <div className={styles.checkbox}>
          <input
            id={`${id}-nao`}
            name={field}
            type="radio"
            checked={answered && !value}
            onChange={() => onChange(false)}
          />
          <label htmlFor={`${id}-nao`}>Não</label>
        </div>
      </div>
      <FieldOriginNote id={originId} origin={origin} />
      {error && <FieldError id={errorId} message={error} />}
    </fieldset>
  )
}

interface CaseFormProps {
  values: CaseFormValues
  errors: FieldErrors
  origins: FieldOrigins
  isSubmitting: boolean
  isLocked: boolean
  statusMessage: string
  onFieldChange: <K extends keyof CaseFormValues>(field: K, value: CaseFormValues[K]) => void
  onSubmit: () => void
  onClear: () => void
}

export function CaseForm({
  values,
  errors,
  origins,
  isSubmitting,
  isLocked,
  statusMessage,
  onFieldChange,
  onSubmit,
  onClear,
}: CaseFormProps) {
  const indicatorId = fieldId('nutritional_indicator')
  const indicatorHintId = `${indicatorId}-dica`
  const indicatorErrorId = `${indicatorId}-erro`
  const indicatorOriginId = `${indicatorId}-origem`
  const indicatorOrigin = origins.nutritional_indicator
  const isBusy = isSubmitting || isLocked
  // Depois de um relato, as observações deixam de ser opcionais: "não" precisa ser dito.
  const observationsRequired = Boolean(origins.insects_observed || origins.spots_observed)

  function handleSubmit(event: FormEvent) {
    event.preventDefault()
    onSubmit()
  }

  return (
    <form className={styles.form} noValidate onSubmit={handleSubmit} aria-label="Dados do caso">
      <TextField
        field="case_id"
        label="Identificador do caso"
        hint="Texto livre para reconhecer o caso, por exemplo: CASO-001."
        inputMode="text"
        value={values.case_id}
        error={errors.case_id}
        onChange={(value) => onFieldChange('case_id', value)}
      />

      <p className={styles.crop}>
        <strong>Cultura:</strong> tomateiro (única cultura do protótipo)
      </p>

      <fieldset>
        <legend>Condições medidas</legend>
        <div className={styles.grid}>
          <TextField
            field="soil_moisture"
            label="Umidade do solo (%)"
            hint="Número de 0 a 100. Aceita decimais, como 45,5."
            inputMode="decimal"
            value={values.soil_moisture}
            error={errors.soil_moisture}
            origin={origins.soil_moisture}
            onChange={(value) => onFieldChange('soil_moisture', value)}
          />
          <TextField
            field="temperature"
            label="Temperatura (°C)"
            hint="Número de -10 a 60. Aceita decimais, como 27,5."
            inputMode="text"
            value={values.temperature}
            error={errors.temperature}
            origin={origins.temperature}
            onChange={(value) => onFieldChange('temperature', value)}
          />
          <TextField
            field="days_since_last_irrigation"
            label="Dias desde a última irrigação"
            hint="Número inteiro igual ou maior que 0."
            inputMode="numeric"
            value={values.days_since_last_irrigation}
            error={errors.days_since_last_irrigation}
            origin={origins.days_since_last_irrigation}
            onChange={(value) => onFieldChange('days_since_last_irrigation', value)}
          />
          <div className={styles.field}>
            <label htmlFor={indicatorId}>Indicador nutricional</label>
            <p id={indicatorHintId} className={styles.hint}>
              Use “desconhecido” se a informação não estiver disponível.
            </p>
            <select
              id={indicatorId}
              name="nutritional_indicator"
              required
              value={values.nutritional_indicator}
              aria-invalid={errors.nutritional_indicator ? true : undefined}
              aria-describedby={describedBy([
                indicatorHintId,
                indicatorOrigin && indicatorOriginId,
                errors.nutritional_indicator && indicatorErrorId,
              ])}
              onChange={(event) =>
                onFieldChange(
                  'nutritional_indicator',
                  event.target.value as CaseFormValues['nutritional_indicator'],
                )
              }
            >
              <option value="">Selecione</option>
              <option value="baixo">Baixo</option>
              <option value="normal">Normal</option>
              <option value="alto">Alto</option>
              <option value="desconhecido">Desconhecido</option>
            </select>
            {(indicatorOrigin || errors.nutritional_indicator) && (
              <div>
                {indicatorOrigin && (
                  <FieldOriginNote id={indicatorOriginId} origin={indicatorOrigin} />
                )}
                {errors.nutritional_indicator && (
                  <FieldError id={indicatorErrorId} message={errors.nutritional_indicator} />
                )}
              </div>
            )}
          </div>
        </div>
      </fieldset>

      <fieldset>
        <legend>{observationsRequired ? 'Observações visuais' : 'Observações visuais (opcional)'}</legend>
        <p className={styles.hint}>
          {observationsRequired
            ? 'Responda Sim ou Não para cada observação.'
            : 'Marque apenas o que foi observado no cultivo.'}
        </p>
        <ObservationControl
          field="insects_observed"
          label="Insetos observados"
          value={values.insects_observed}
          error={errors.insects_observed}
          origin={origins.insects_observed}
          onChange={(value) => onFieldChange('insects_observed', value)}
        />
        <ObservationControl
          field="spots_observed"
          label="Manchas observadas"
          value={values.spots_observed}
          error={errors.spots_observed}
          origin={origins.spots_observed}
          onChange={(value) => onFieldChange('spots_observed', value)}
        />
      </fieldset>

      <div className={styles.actions}>
        {/* aria-disabled mantém o foco no botão durante o envio; `disabled` o perderia. */}
        <button type="submit" className="button button-primary" aria-disabled={isBusy}>
          {isSubmitting ? 'Analisando…' : 'Analisar caso'}
        </button>
        <button
          type="button"
          className="button"
          aria-disabled={isBusy}
          onClick={() => {
            if (!isBusy) onClear()
          }}
        >
          Limpar dados
        </button>
      </div>

      <p role="status" className={styles.status}>
        {statusMessage}
      </p>
    </form>
  )
}
