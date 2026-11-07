import { EXTRACTABLE_FIELDS } from '../types/api'
import type { CaseExtractionResponse, ExtractableField } from '../types/api'
import type { CaseFormValues, FieldErrors, ObservationField } from './validation'

export type EntryMode = 'manual' | 'report'

export type FieldOrigin =
  | { kind: 'report'; sourceText: string | null }
  | { kind: 'not_reported' }
  | { kind: 'needs_confirmation'; sourceText: string | null; note: string | null }
  | { kind: 'manual' }

/** Sem entrada para um campo: nenhum relato foi extraído, é o formulário comum. */
export type FieldOrigins = Partial<Record<ExtractableField, FieldOrigin>>

const OBSERVATION_FIELDS: readonly ObservationField[] = ['insects_observed', 'spots_observed']

const OBSERVATION_MESSAGES: Record<ObservationField, string> = {
  insects_observed: 'Confirme se foram observados insetos.',
  spots_observed: 'Confirme se foram observadas manchas.',
}

export function isExtractableField(field: string): field is ExtractableField {
  return EXTRACTABLE_FIELDS.some((item) => item === field)
}

export function isPendingOrigin(origin: FieldOrigin | undefined): boolean {
  return origin?.kind === 'not_reported' || origin?.kind === 'needs_confirmation'
}

/** Ausência de informação não vira `false`: a resposta precisa ser do usuário. */
export function validateObservations(origins: FieldOrigins): FieldErrors {
  const errors: FieldErrors = {}
  for (const field of OBSERVATION_FIELDS) {
    if (isPendingOrigin(origins[field])) errors[field] = OBSERVATION_MESSAGES[field]
  }
  return errors
}

function toFormValue(field: ExtractableField, value: number | string | boolean | null) {
  if (value === null) return field.endsWith('_observed') ? false : ''
  return typeof value === 'number' ? String(value).replace('.', ',') : value
}

function hasManualValue(
  field: ExtractableField,
  values: CaseFormValues,
  origins: FieldOrigins,
): boolean {
  const origin = origins[field]
  if (origin) return origin.kind === 'manual'
  // Antes de qualquer extração, um valor preenchido só pode ter vindo do usuário.
  return values[field] !== '' && values[field] !== false
}

function originFrom(extraction: CaseExtractionResponse, field: ExtractableField): FieldOrigin {
  const source = extraction.field_sources[field]
  switch (source.status) {
    case 'identified':
      return { kind: 'report', sourceText: source.source_text }
    case 'not_reported':
      return { kind: 'not_reported' }
    case 'needs_confirmation':
      return { kind: 'needs_confirmation', sourceText: source.source_text, note: source.note }
  }
}

/** Identificador do caso, gerado pela aplicação: nunca vem do modelo. */
export function generateCaseId(): string {
  return `RELATO-${Date.now().toString(36).toUpperCase()}`
}

/**
 * Preenche o formulário com a extração. O que o usuário informou é preservado:
 * nenhum valor digitado é substituído pelo que veio do relato.
 */
export function applyExtraction(
  values: CaseFormValues,
  origins: FieldOrigins,
  extraction: CaseExtractionResponse,
): { values: CaseFormValues; origins: FieldOrigins } {
  const nextValues: Record<string, unknown> = { ...values }
  const nextOrigins: FieldOrigins = {}

  for (const field of EXTRACTABLE_FIELDS) {
    if (hasManualValue(field, values, origins)) {
      nextOrigins[field] = { kind: 'manual' }
      continue
    }
    nextValues[field] = toFormValue(field, extraction.extracted_data[field])
    nextOrigins[field] = originFrom(extraction, field)
  }

  if (values.case_id.trim() === '') nextValues.case_id = generateCaseId()
  return { values: nextValues as unknown as CaseFormValues, origins: nextOrigins }
}

export function summarizeExtraction(origins: FieldOrigins): string {
  const entries = EXTRACTABLE_FIELDS.map((field) => origins[field])
  const identified = entries.filter((origin) => origin?.kind === 'report').length
  const pending = entries.filter(isPendingOrigin).length
  const preserved = entries.filter((origin) => origin?.kind === 'manual').length
  const parts = [`${identified} de ${EXTRACTABLE_FIELDS.length} campos identificados no relato`]
  if (preserved > 0) parts.push(`${preserved} mantidos como informados por você`)
  parts.push(`${pending} pendentes`)
  return `Extração concluída: ${parts.join(', ')}. Revise todos os campos antes de analisar.`
}
