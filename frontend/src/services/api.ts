import type {
  AgriculturalAnalysisResponse,
  AgriculturalCase,
  CaseExplanationResponse,
  CaseExtractionResponse,
  LLMAgentResult,
  ReportAnalysisResult,
} from '../types/api'
import { FIELD_RULE_MESSAGES, VALIDATED_FIELDS } from '../utils/validation'
import type { FieldErrors, ValidatedField } from '../utils/validation'
import {
  isAnalysisResponse,
  isExplanationResponse,
  isExtractionResponse,
  isLlmAgentResult,
  isReportAnalysisResult,
} from './responseValidation'

const DEFAULT_API_BASE_URL = 'http://localhost:8000'
const REQUEST_TIMEOUT_MS = 30_000
// Maior que o pior caso do backend com a configuração padrão: duas chamadas de 60 s.
const LLM_REQUEST_TIMEOUT_MS = 150_000

export type ApiErrorKind =
  | 'validation'
  | 'not_ready'
  | 'internal'
  | 'unavailable'
  | 'network'
  | 'invalid_response'
  | 'llm_disabled'
  | 'llm_unavailable'
  | 'llm_model_not_found'
  | 'llm_timeout'
  | 'llm_invalid_response'
  | 'llm_rejected_input'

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
  llm_disabled:
    'A integração com o modelo de linguagem está desativada. A análise pelo formulário continua funcionando normalmente.',
  llm_unavailable:
    'O serviço local de linguagem (Ollama) não está disponível. Verifique se ele está em execução. A análise pelo formulário continua funcionando normalmente.',
  llm_model_not_found:
    'O modelo de linguagem configurado não está instalado no Ollama. Instale o modelo e tente novamente. A análise pelo formulário continua funcionando normalmente.',
  llm_timeout:
    'O modelo de linguagem não respondeu a tempo. Tente novamente; a primeira chamada costuma ser mais lenta.',
  llm_invalid_response:
    'O modelo de linguagem produziu uma resposta inválida, que foi descartada. Tente novamente. Os dados do caso e os resultados dos agentes não foram alterados.',
  llm_rejected_input:
    'A API recusou o conteúdo enviado ao modelo de linguagem. Revise e tente novamente.',
}

const LLM_ERROR_KINDS: Record<string, ApiErrorKind> = {
  llm_disabled: 'llm_disabled',
  llm_unavailable: 'llm_unavailable',
  llm_model_not_found: 'llm_model_not_found',
  llm_timeout: 'llm_timeout',
  llm_invalid_response: 'llm_invalid_response',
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

/** O `code` identifica a falha; o `detail` do backend não é exibido. */
async function toLlmError(response: Response): Promise<ApiError> {
  if (response.status === 422) return new ApiError('llm_rejected_input')
  try {
    const body: unknown = await response.json()
    const code = (body as { code?: unknown } | null)?.code
    if (typeof code === 'string' && code in LLM_ERROR_KINDS) {
      return new ApiError(LLM_ERROR_KINDS[code])
    }
  } catch {
    // Corpo fora do formato esperado: vale a mensagem geral.
  }
  return new ApiError('llm_unavailable')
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

const LLM_POST_OPTIONS = {
  timeoutMs: LLM_REQUEST_TIMEOUT_MS,
  toError: toLlmError,
  timeoutKind: 'llm_timeout',
  invalidKind: 'llm_invalid_response',
} as const

interface PostOptions<T> {
  timeoutMs: number
  signal?: AbortSignal
  toError: (response: Response) => Promise<ApiError>
  accept: (body: unknown) => body is T
  timeoutKind: ApiErrorKind
  invalidKind: ApiErrorKind
}

async function postJson<T>(path: string, payload: unknown, options: PostOptions<T>): Promise<T> {
  const { signal, timeoutKind, invalidKind } = options
  const controller = new AbortController()
  const abort = () => controller.abort()
  signal?.addEventListener('abort', abort)
  let timedOut = false
  const timeout = setTimeout(() => {
    timedOut = true
    controller.abort()
  }, options.timeoutMs)

  try {
    let response: Response
    try {
      response = await fetch(`${apiBaseUrl()}${path}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
        signal: controller.signal,
      })
    } catch (error) {
      if (signal?.aborted) throw error
      throw new ApiError(timedOut ? timeoutKind : 'network')
    }

    if (!response.ok) throw await options.toError(response)

    let body: unknown
    try {
      body = await response.json()
    } catch (error) {
      if (signal?.aborted) throw error
      throw new ApiError(timedOut ? timeoutKind : invalidKind)
    }
    if (!options.accept(body)) throw new ApiError(invalidKind)
    return body
  } finally {
    clearTimeout(timeout)
    signal?.removeEventListener('abort', abort)
  }
}

/**
 * Executa a análise consolidada, que já traz os resultados dos três agentes.
 *
 * @throws {ApiError} em qualquer falha. Um cancelamento por `signal` propaga o
 * `AbortError` original, pois não é um erro a ser mostrado ao usuário.
 */
export function analyzeCase(
  agriculturalCase: AgriculturalCase,
  signal?: AbortSignal,
): Promise<AgriculturalAnalysisResponse> {
  return postJson('/cases/analyze', agriculturalCase, {
    timeoutMs: REQUEST_TIMEOUT_MS,
    signal,
    toError: toApiError,
    accept: (body): body is AgriculturalAnalysisResponse =>
      isAnalysisResponse(body) && body.case_id === agriculturalCase.case_id,
    timeoutKind: 'unavailable',
    invalidKind: 'invalid_response',
  })
}

/**
 * Extrai de um relato os campos para revisão. Não executa nenhuma análise.
 *
 * @throws {ApiError} em qualquer falha, como `analyzeCase`.
 */
export function extractCase(text: string, signal?: AbortSignal): Promise<CaseExtractionResponse> {
  return postJson(
    '/cases/extract',
    { text },
    { ...LLM_POST_OPTIONS, signal, accept: isExtractionResponse },
  )
}

/**
 * Executa o agente LLM sobre o caso. Exige o Ollama, por isso é uma chamada separada.
 *
 * @throws {ApiError} em qualquer falha, como `analyzeCase`.
 */
export function analyzeWithLlmAgent(
  agriculturalCase: AgriculturalCase,
  signal?: AbortSignal,
): Promise<LLMAgentResult> {
  return postJson('/cases/analyze/llm', agriculturalCase, {
    ...LLM_POST_OPTIONS,
    signal,
    accept: (body): body is LLMAgentResult =>
      isLlmAgentResult(body) && body.case_id === agriculturalCase.case_id,
  })
}

/**
 * Análise neuro-simbólica preliminar de um relato.
 *
 * @throws {ApiError} em qualquer falha, como `analyzeCase`.
 */
export function analyzeReport(text: string, signal?: AbortSignal): Promise<ReportAnalysisResult> {
  return postJson(
    '/cases/analyze/report',
    { text },
    { ...LLM_POST_OPTIONS, signal, accept: isReportAnalysisResult },
  )
}

/**
 * Pede a explicação em texto de uma análise concluída, enviada sem alterações.
 *
 * @throws {ApiError} em qualquer falha, como `analyzeCase`.
 */
export function explainResult(
  analysis: AgriculturalAnalysisResponse,
  signal?: AbortSignal,
): Promise<CaseExplanationResponse> {
  return postJson('/cases/explain', analysis, {
    ...LLM_POST_OPTIONS,
    signal,
    accept: (body): body is CaseExplanationResponse =>
      isExplanationResponse(body) && body.case_id === analysis.case_id,
  })
}
