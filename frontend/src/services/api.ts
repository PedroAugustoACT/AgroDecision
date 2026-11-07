import type { AgriculturalAnalysisResponse, AgriculturalCase } from '../types/api'
import { FIELD_RULE_MESSAGES, VALIDATED_FIELDS } from '../utils/validation'
import type { FieldErrors, ValidatedField } from '../utils/validation'
import { isAnalysisResponse } from './responseValidation'

const DEFAULT_API_BASE_URL = 'http://localhost:8000'
const REQUEST_TIMEOUT_MS = 30_000

export type ApiErrorKind =
  | 'validation'
  | 'not_ready'
  | 'internal'
  | 'unavailable'
  | 'network'
  | 'invalid_response'

// Mensagens fixas: o `detail` do backend não é exibido na interface.
const ERROR_MESSAGES: Record<ApiErrorKind, string> = {
  validation: 'A API recusou os dados do caso. Revise as informações e envie novamente.',
  not_ready:
    'O serviço de análise ainda não está pronto: os agentes não foram inicializados. Aguarde alguns instantes e tente novamente. Se o problema continuar, reinicie a API.',
  internal:
    'A API encontrou um erro interno e não concluiu a análise. Nenhum resultado foi gerado. Tente novamente; se o problema continuar, consulte o log do servidor.',
  unavailable:
    'A API está indisponível ou não respondeu a tempo. Nenhum resultado foi gerado. Tente novamente em alguns instantes.',
  network:
    'Não foi possível conectar à API. Verifique sua conexão e se o backend está em execução, depois tente novamente.',
  invalid_response:
    'A API enviou uma resposta incompatível com o formato esperado. Nenhum resultado foi exibido, para não apresentar uma análise incompleta.',
}

export class ApiError extends Error {
  readonly kind: ApiErrorKind
  readonly fieldErrors: FieldErrors

  constructor(kind: ApiErrorKind, fieldErrors: FieldErrors = {}) {
    super(ERROR_MESSAGES[kind])
    this.name = 'ApiError'
    this.kind = kind
    this.fieldErrors = fieldErrors
  }
}

function apiBaseUrl(): string {
  return (import.meta.env.VITE_API_BASE_URL || DEFAULT_API_BASE_URL).replace(/\/+$/, '')
}

function isValidatedField(value: unknown): value is ValidatedField {
  return VALIDATED_FIELDS.some((field) => field === value)
}

/** Traduz o `detail` padrão do FastAPI para as mensagens dos campos do formulário. */
async function readFieldErrors(response: Response): Promise<FieldErrors> {
  const errors: FieldErrors = {}
  try {
    const body: unknown = await response.json()
    const detail = (body as { detail?: unknown } | null)?.detail
    if (!Array.isArray(detail)) return errors
    for (const item of detail) {
      const field: unknown = (item as { loc?: unknown[] } | null)?.loc?.[1]
      if (isValidatedField(field)) errors[field] = FIELD_RULE_MESSAGES[field]
    }
  } catch {
    // Corpo fora do formato padrão: a mensagem geral de validação é suficiente.
  }
  return errors
}

async function toApiError(response: Response): Promise<ApiError> {
  switch (response.status) {
    case 422:
      return new ApiError('validation', await readFieldErrors(response))
    case 503:
      return new ApiError('not_ready')
    case 500:
      return new ApiError('internal')
    case 502:
    case 504:
      return new ApiError('unavailable')
    default:
      return new ApiError('invalid_response')
  }
}

/**
 * Executa a análise consolidada, que já traz os resultados dos três agentes.
 *
 * @throws {ApiError} em qualquer falha. Um cancelamento por `signal` propaga o
 * `AbortError` original, pois não é um erro a ser mostrado ao usuário.
 */
export async function analyzeCase(
  agriculturalCase: AgriculturalCase,
  signal?: AbortSignal,
): Promise<AgriculturalAnalysisResponse> {
  const controller = new AbortController()
  const abort = () => controller.abort()
  signal?.addEventListener('abort', abort)
  let timedOut = false
  const timeout = setTimeout(() => {
    timedOut = true
    controller.abort()
  }, REQUEST_TIMEOUT_MS)

  try {
    let response: Response
    try {
      response = await fetch(`${apiBaseUrl()}/cases/analyze`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(agriculturalCase),
        signal: controller.signal,
      })
    } catch (error) {
      if (signal?.aborted) throw error
      throw new ApiError(timedOut ? 'unavailable' : 'network')
    }

    if (!response.ok) throw await toApiError(response)

    let body: unknown
    try {
      body = await response.json()
    } catch (error) {
      if (signal?.aborted) throw error
      throw new ApiError(timedOut ? 'unavailable' : 'invalid_response')
    }
    if (!isAnalysisResponse(body) || body.case_id !== agriculturalCase.case_id) {
      throw new ApiError('invalid_response')
    }
    return body
  } finally {
    clearTimeout(timeout)
    signal?.removeEventListener('abort', abort)
  }
}
