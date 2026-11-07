import { afterEach, describe, expect, it, vi } from 'vitest'
import { analysisResponse, jsonResponse, mockFetch } from '../test/helpers'
import { explanationResponse, extractionResponse } from '../test/llmFixtures'
import type { AgriculturalCase } from '../types/api'
import { analyzeCase, ApiError, explainResult, extractCase } from './api'
import {
  isAnalysisResponse,
  isExplanationResponse,
  isExtractionResponse,
} from './responseValidation'

const CASE: AgriculturalCase = {
  case_id: 'CASE-001',
  crop: 'tomateiro',
  soil_moisture: 20,
  temperature: 38,
  days_since_last_irrigation: 6,
  nutritional_indicator: 'normal',
  insects_observed: false,
  spots_observed: false,
}

async function failure(): Promise<ApiError> {
  const error = await analyzeCase(CASE).catch((caught: unknown) => caught)
  expect(error).toBeInstanceOf(ApiError)
  return error as ApiError
}

afterEach(() => {
  vi.unstubAllEnvs()
  vi.useRealTimers()
})

describe('analyzeCase', () => {
  it('envia o caso para o endpoint consolidado', async () => {
    vi.stubEnv('VITE_API_BASE_URL', 'http://api.local:9000/')
    const fetchMock = mockFetch(async () => jsonResponse(analysisResponse))

    await expect(analyzeCase(CASE)).resolves.toEqual(analysisResponse)

    expect(fetchMock).toHaveBeenCalledTimes(1)
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit]
    expect(url).toBe('http://api.local:9000/cases/analyze')
    expect(init.method).toBe('POST')
    expect(JSON.parse(init.body as string)).toEqual(CASE)
  })

  it('traduz o HTTP 422 para as mensagens dos campos, sem repassar o texto do backend', async () => {
    mockFetch(async () =>
      jsonResponse(
        {
          detail: [
            {
              type: 'less_than_equal',
              loc: ['body', 'soil_moisture'],
              msg: 'Input should be less than or equal to 100',
              input: 150,
            },
            { type: 'extra_forbidden', loc: ['body', 'expected_class'], msg: 'Extra inputs' },
          ],
        },
        422,
      ),
    )

    const error = await failure()

    expect(error.kind).toBe('validation')
    expect(Object.keys(error.fieldErrors)).toEqual(['soil_moisture'])
    expect(error.fieldErrors.soil_moisture).toContain('entre 0 e 100')
  })

  it('aceita um HTTP 422 fora do formato padrão', async () => {
    mockFetch(async () => new Response('erro', { status: 422 }))

    const error = await failure()

    expect(error.kind).toBe('validation')
    expect(error.fieldErrors).toEqual({})
  })

  it.each([
    [503, 'not_ready'],
    [500, 'internal'],
    [502, 'unavailable'],
    [504, 'unavailable'],
    [404, 'invalid_response'],
  ])('classifica o HTTP %i como %s, sem expor o detalhe do backend', async (status, kind) => {
    mockFetch(async () => jsonResponse({ detail: 'Traceback: segredo interno' }, status))

    const error = await failure()

    expect(error.kind).toBe(kind)
    expect(error.message).not.toContain('segredo')
  })

  it('classifica falha de conexão como erro de rede', async () => {
    mockFetch(async () => {
      throw new TypeError('Failed to fetch')
    })

    expect((await failure()).kind).toBe('network')
  })

  it('classifica a falta de resposta no prazo como API indisponível', async () => {
    vi.useFakeTimers()
    vi.stubGlobal(
      'fetch',
      vi.fn(
        (_url: string, init: RequestInit) =>
          new Promise((_resolve, reject) => {
            init.signal?.addEventListener('abort', () =>
              reject(new DOMException('Abortado', 'AbortError')),
            )
          }),
      ),
    )

    const pending = analyzeCase(CASE).catch((caught: unknown) => caught)
    await vi.advanceTimersByTimeAsync(30_000)

    expect(await pending).toMatchObject({ kind: 'unavailable' })
  })

  it('propaga o cancelamento sem tratá-lo como erro da API', async () => {
    const controller = new AbortController()
    vi.stubGlobal(
      'fetch',
      vi.fn(
        (_url: string, init: RequestInit) =>
          new Promise((_resolve, reject) => {
            init.signal?.addEventListener('abort', () =>
              reject(new DOMException('Abortado', 'AbortError')),
            )
          }),
      ),
    )

    const pending = analyzeCase(CASE, controller.signal).catch((caught: unknown) => caught)
    controller.abort()

    const error = await pending
    expect(error).not.toBeInstanceOf(ApiError)
    expect(error).toMatchObject({ name: 'AbortError' })
  })

  it('rejeita corpo que não é JSON', async () => {
    mockFetch(async () => new Response('<html>', { status: 200 }))

    expect((await failure()).kind).toBe('invalid_response')
  })

  it('rejeita resposta de outro caso', async () => {
    mockFetch(async () => jsonResponse({ ...analysisResponse, case_id: 'OUTRO' }))

    expect((await failure()).kind).toBe('invalid_response')
  })
})

describe('isAnalysisResponse', () => {
  const clone = () => structuredClone(analysisResponse) as unknown as Record<string, never>

  it('aceita a resposta real do backend', () => {
    expect(isAnalysisResponse(analysisResponse)).toBe(true)
  })

  it.each([
    ['resultado ausente', (data: any) => delete data.bayesian_result],
    ['hipótese fora do contrato', (data: any) => (data.final_hypothesis = 'H9')],
    ['concordância desconhecida', (data: any) => (data.agreement = 'talvez')],
    ['distribuição incompleta', (data: any) => data.bayesian_result.hypotheses.pop()],
    ['probabilidade inválida', (data: any) => (data.bayesian_result.hypotheses[0].probability = 2)],
    ['pontuações que não somam 1', (data: any) => (data.neurosymbolic_result.hypotheses[0].score = 0)],
    ['evidência incompleta', (data: any) => delete data.symbolic_result.evidences[0].rule_id],
    ['hipótese final incoerente', (data: any) => (data.final_hypothesis = 'H0')],
    ['rastreabilidade ausente', (data: any) => delete data.traceability.bayesian_training],
    ['aviso vazio', (data: any) => (data.disclaimer = ' ')],
  ])('rejeita %s', (_name, mutate) => {
    const data = clone()
    mutate(data)
    expect(isAnalysisResponse(data)).toBe(false)
  })
})

describe('Chamadas ao LLM', () => {
  async function extractionFailure(): Promise<ApiError> {
    const error = await extractCase('Solo seco.').catch((caught: unknown) => caught)
    expect(error).toBeInstanceOf(ApiError)
    return error as ApiError
  }

  it('extractCase devolve a resposta validada', async () => {
    const response = extractionResponse({ soil_moisture: 35 })
    mockFetch(async () => jsonResponse(response))

    await expect(extractCase('Solo seco.')).resolves.toEqual(response)
  })

  it.each([
    ['llm_disabled', 503],
    ['llm_unavailable', 503],
    ['llm_model_not_found', 503],
    ['llm_timeout', 504],
    ['llm_invalid_response', 502],
  ])('traduz o código %s', async (code, status) => {
    mockFetch(async () => jsonResponse({ detail: 'x', code }, status))

    expect((await extractionFailure()).kind).toBe(code)
  })

  it('trata 422 como conteúdo recusado', async () => {
    mockFetch(async () => jsonResponse({ detail: [] }, 422))

    expect((await extractionFailure()).kind).toBe('llm_rejected_input')
  })

  it('trata erro sem código como serviço indisponível', async () => {
    mockFetch(async () => new Response('falha', { status: 500 }))

    expect((await extractionFailure()).kind).toBe('llm_unavailable')
  })

  it('trata falha de rede sem confundir com o Ollama', async () => {
    mockFetch(async () => {
      throw new TypeError('falha')
    })

    expect((await extractionFailure()).kind).toBe('network')
  })

  it('usa um limite de tempo maior que o da análise', async () => {
    vi.useFakeTimers()
    mockFetch(
      (...args: unknown[]) =>
        new Promise<Response>((_, reject) => {
          const { signal } = args[1] as RequestInit
          signal?.addEventListener('abort', () => reject(new DOMException('', 'AbortError')))
        }),
    )
    const pending = extractionFailure()

    await vi.advanceTimersByTimeAsync(120_000)
    let settled = false
    void pending.then(() => (settled = true))
    await vi.advanceTimersByTimeAsync(0)
    expect(settled).toBe(false)

    await vi.advanceTimersByTimeAsync(30_000)
    expect((await pending).kind).toBe('llm_timeout')
  })

  it('explainResult devolve a explicação do mesmo caso', async () => {
    mockFetch(async () => jsonResponse(explanationResponse))

    await expect(explainResult(analysisResponse)).resolves.toEqual(explanationResponse)
  })

  it('valida o contrato da extração', () => {
    const valid = extractionResponse({ insects_observed: true })

    expect(isExtractionResponse(valid)).toBe(true)
    expect(isExtractionResponse({ ...valid, model: 1 })).toBe(false)
    expect(
      isExtractionResponse({
        ...valid,
        extracted_data: { ...valid.extracted_data, insects_observed: 'sim' },
      }),
    ).toBe(false)
    expect(
      isExtractionResponse({
        ...valid,
        extracted_data: { ...valid.extracted_data, nutritional_indicator: 'péssimo' },
      }),
    ).toBe(false)
    expect(
      isExtractionResponse({
        ...valid,
        field_sources: { ...valid.field_sources, spots_observed: { status: 'x' } },
      }),
    ).toBe(false)
  })

  it('valida o contrato da explicação', () => {
    expect(isExplanationResponse(explanationResponse)).toBe(true)
    expect(isExplanationResponse({ ...explanationResponse, explanation: '  ' })).toBe(false)
    expect(isExplanationResponse({ explanation: 'x' })).toBe(false)
  })
})
