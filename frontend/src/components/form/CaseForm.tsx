import type { FormEvent } from 'react'
import { fieldId } from '../../utils/validation'
import type { CaseFormValues, FieldErrors, ValidatedField } from '../../utils/validation'
import styles from './CaseForm.module.css'

function FieldError({ id, message }: { id: string; message: string }) {
  return (
    <p id={id} className={styles.error}>
      <span aria-hidden="true">⚠ </span>
      Erro: {message}
    </p>
  )
}

interface TextFieldProps {
  field: Exclude<ValidatedField, 'nutritional_indicator'>
  label: string
  hint: string
  inputMode: 'text' | 'decimal' | 'numeric'
  value: string
  error?: string
  onChange: (value: string) => void
}

function TextField({ field, label, hint, inputMode, value, error, onChange }: TextFieldProps) {
  const id = fieldId(field)
  const hintId = `${id}-dica`
  const errorId = `${id}-erro`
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
        aria-describedby={error ? `${hintId} ${errorId}` : hintId}
        onChange={(event) => onChange(event.target.value)}
      />
      {error && <FieldError id={errorId} message={error} />}
    </div>
  )
}

interface CaseFormProps {
  values: CaseFormValues
  errors: FieldErrors
  isSubmitting: boolean
  statusMessage: string
  onFieldChange: <K extends keyof CaseFormValues>(field: K, value: CaseFormValues[K]) => void
  onSubmit: () => void
  onClear: () => void
}

export function CaseForm({
  values,
  errors,
  isSubmitting,
  statusMessage,
  onFieldChange,
  onSubmit,
  onClear,
}: CaseFormProps) {
  const indicatorId = fieldId('nutritional_indicator')
  const indicatorHintId = `${indicatorId}-dica`
  const indicatorErrorId = `${indicatorId}-erro`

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
            onChange={(value) => onFieldChange('soil_moisture', value)}
          />
          <TextField
            field="temperature"
            label="Temperatura (°C)"
            hint="Número de -10 a 60. Aceita decimais, como 27,5."
            inputMode="text"
            value={values.temperature}
            error={errors.temperature}
            onChange={(value) => onFieldChange('temperature', value)}
          />
          <TextField
            field="days_since_last_irrigation"
            label="Dias desde a última irrigação"
            hint="Número inteiro igual ou maior que 0."
            inputMode="numeric"
            value={values.days_since_last_irrigation}
            error={errors.days_since_last_irrigation}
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
              aria-describedby={
                errors.nutritional_indicator
                  ? `${indicatorHintId} ${indicatorErrorId}`
                  : indicatorHintId
              }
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
            {errors.nutritional_indicator && (
              <FieldError id={indicatorErrorId} message={errors.nutritional_indicator} />
            )}
          </div>
        </div>
      </fieldset>

      <fieldset>
        <legend>Observações visuais (opcional)</legend>
        <p className={styles.hint}>Marque apenas o que foi observado no cultivo.</p>
        <div className={styles.checkbox}>
          <input
            id={fieldId('insects_observed')}
            name="insects_observed"
            type="checkbox"
            checked={values.insects_observed}
            onChange={(event) => onFieldChange('insects_observed', event.target.checked)}
          />
          <label htmlFor={fieldId('insects_observed')}>Insetos observados</label>
        </div>
        <div className={styles.checkbox}>
          <input
            id={fieldId('spots_observed')}
            name="spots_observed"
            type="checkbox"
            checked={values.spots_observed}
            onChange={(event) => onFieldChange('spots_observed', event.target.checked)}
          />
          <label htmlFor={fieldId('spots_observed')}>Manchas observadas</label>
        </div>
      </fieldset>

      <div className={styles.actions}>
        {/* aria-disabled mantém o foco no botão durante o envio; `disabled` o perderia. */}
        <button type="submit" className="button button-primary" aria-disabled={isSubmitting}>
          {isSubmitting ? 'Analisando…' : 'Analisar caso'}
        </button>
        <button
          type="button"
          className="button"
          aria-disabled={isSubmitting}
          onClick={() => {
            if (!isSubmitting) onClear()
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
