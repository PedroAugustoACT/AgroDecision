import { NUTRITIONAL_INDICATORS } from '../types/api'
import type { AgriculturalCase, NutritionalIndicator } from '../types/api'

/** Valores digitados: campos numéricos ficam como texto até a validação. */
export interface CaseFormValues {
  case_id: string
  soil_moisture: string
  temperature: string
  days_since_last_irrigation: string
  nutritional_indicator: NutritionalIndicator | ''
  insects_observed: boolean
  spots_observed: boolean
}

export type ValidatedField =
  | 'case_id'
  | 'soil_moisture'
  | 'temperature'
  | 'days_since_last_irrigation'
  | 'nutritional_indicator'

export type ObservationField = 'insects_observed' | 'spots_observed'

export type FormField = ValidatedField | ObservationField

export type FieldErrors = Partial<Record<FormField, string>>

// Ordem de apresentação dos campos, usada também no resumo de erros.
export const VALIDATED_FIELDS: readonly ValidatedField[] = [
  'case_id',
  'soil_moisture',
  'temperature',
  'days_since_last_irrigation',
  'nutritional_indicator',
]

// As observações só têm erro quando vieram de um relato e aguardam confirmação.
export const FORM_FIELDS: readonly FormField[] = [
  ...VALIDATED_FIELDS,
  'insects_observed',
  'spots_observed',
]

export function fieldId(field: string): string {
  return `campo-${field}`
}

export const EMPTY_FORM: CaseFormValues = {
  case_id: '',
  soil_moisture: '',
  temperature: '',
  days_since_last_irrigation: '',
  nutritional_indicator: '',
  insects_observed: false,
  spots_observed: false,
}

// Limites técnicos do protótipo (app/models/case.py), não faixas agronômicas.
const SOIL_MOISTURE_RANGE = { min: 0, max: 100 }
const TEMPERATURE_RANGE = { min: -10, max: 60 }

/** Mensagens exibidas também quando a API rejeita o campo com HTTP 422. */
export const FIELD_RULE_MESSAGES: Record<ValidatedField, string> = {
  case_id: 'Informe um identificador para o caso.',
  soil_moisture: 'A umidade do solo deve ser um número entre 0 e 100%.',
  temperature: 'A temperatura deve ser um número entre -10 e 60 °C.',
  days_since_last_irrigation:
    'Os dias desde a última irrigação devem ser um número inteiro igual ou maior que 0.',
  nutritional_indicator: 'Selecione o indicador nutricional.',
}

/** Aceita vírgula ou ponto decimal. Retorna `null` se o texto não for um número. */
function parseDecimal(text: string): number | null {
  const normalized = text.trim().replace(',', '.')
  return /^-?\d+(\.\d+)?$/.test(normalized) ? Number(normalized) : null
}

function parseInteger(text: string): number | null {
  const trimmed = text.trim()
  if (!/^-?\d+$/.test(trimmed)) return null
  const value = Number(trimmed)
  return Number.isSafeInteger(value) ? value : null
}

function validateRange(
  text: string,
  range: { min: number; max: number },
  emptyMessage: string,
  ruleMessage: string,
): string | undefined {
  if (text.trim() === '') return emptyMessage
  const value = parseDecimal(text)
  if (value === null || value < range.min || value > range.max) return ruleMessage
  return undefined
}

export function validateField(field: ValidatedField, values: CaseFormValues): string | undefined {
  switch (field) {
    case 'case_id':
      return values.case_id.trim() === '' ? FIELD_RULE_MESSAGES.case_id : undefined
    case 'soil_moisture':
      return validateRange(
        values.soil_moisture,
        SOIL_MOISTURE_RANGE,
        'Informe a umidade do solo.',
        FIELD_RULE_MESSAGES.soil_moisture,
      )
    case 'temperature':
      return validateRange(
        values.temperature,
        TEMPERATURE_RANGE,
        'Informe a temperatura.',
        FIELD_RULE_MESSAGES.temperature,
      )
    case 'days_since_last_irrigation': {
      const text = values.days_since_last_irrigation
      if (text.trim() === '') return 'Informe os dias desde a última irrigação.'
      const value = parseInteger(text)
      return value === null || value < 0
        ? FIELD_RULE_MESSAGES.days_since_last_irrigation
        : undefined
    }
    case 'nutritional_indicator':
      return NUTRITIONAL_INDICATORS.some((option) => option === values.nutritional_indicator)
        ? undefined
        : FIELD_RULE_MESSAGES.nutritional_indicator
  }
}

export function validateCase(values: CaseFormValues): FieldErrors {
  const errors: FieldErrors = {}
  for (const field of VALIDATED_FIELDS) {
    const message = validateField(field, values)
    if (message) errors[field] = message
  }
  return errors
}

/** Mesmo limite de `MAX_REPORT_LENGTH`, em app/llm/schemas.py. */
export const MAX_REPORT_LENGTH = 2000

export function validateReport(text: string): string | undefined {
  const length = text.trim().length
  if (length === 0) return 'Descreva as observações do cultivo antes de extrair os dados.'
  if (length > MAX_REPORT_LENGTH) {
    return `O relato deve ter no máximo ${MAX_REPORT_LENGTH} caracteres.`
  }
  return undefined
}

/** Monta o corpo da requisição. Deve ser chamada somente com valores já validados. */
export function toAgriculturalCase(values: CaseFormValues): AgriculturalCase {
  return {
    case_id: values.case_id.trim(),
    crop: 'tomateiro',
    soil_moisture: parseDecimal(values.soil_moisture) as number,
    temperature: parseDecimal(values.temperature) as number,
    days_since_last_irrigation: parseInteger(values.days_since_last_irrigation) as number,
    nutritional_indicator: values.nutritional_indicator as NutritionalIndicator,
    insects_observed: values.insects_observed,
    spots_observed: values.spots_observed,
  }
}
