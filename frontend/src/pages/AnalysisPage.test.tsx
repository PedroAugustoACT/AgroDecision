import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import {
  analysisResponse,
  fillValidCase,
  jsonResponse,
  mockFetch,
  renderApp,
} from '../test/helpers'

const submitButton = () => screen.getByRole('button', { name: /Analisar caso|Analisando/ })

function requestBody(fetchMock: ReturnType<typeof mockFetch>) {
  const [, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit]
  return JSON.parse(init.body as string) as Record<string, unknown>
}

describe('Formulário de análise', () => {
  it('renderiza os campos sem valores pré-preenchidos', () => {
    renderApp('/analise')

    expect(screen.getByLabelText('Identificador do caso')).toHaveValue('')
    expect(screen.getByLabelText('Umidade do solo (%)')).toHaveValue('')
    expect(screen.getByLabelText('Temperatura (°C)')).toHaveValue('')
    expect(screen.getByLabelText('Dias desde a última irrigação')).toHaveValue('')
    expect(screen.getByLabelText('Indicador nutricional')).toHaveValue('')
    expect(screen.getByLabelText('Insetos observados')).not.toBeChecked()
    expect(screen.getByLabelText('Manchas observadas')).not.toBeChecked()
    expect(screen.queryByLabelText(/classe/i)).not.toBeInTheDocument()
  })

  it('apresenta os limites antes do preenchimento', () => {
    renderApp('/analise')

    expect(screen.getByLabelText('Umidade do solo (%)')).toHaveAccessibleDescription(
      /de 0 a 100/,
    )
    expect(screen.getByLabelText('Temperatura (°C)')).toHaveAccessibleDescription(/de -10 a 60/)
  })

  it('valida os campos obrigatórios, sem chamar a API', async () => {
    const user = userEvent.setup()
    const fetchMock = mockFetch(async () => jsonResponse(analysisResponse))
    renderApp('/analise')

    await user.click(submitButton())

    const summary = screen.getByRole('group', { name: /Corrija 5 campos/ })
    expect(summary).toHaveFocus()
    expect(fetchMock).not.toHaveBeenCalled()
    const caseId = screen.getByLabelText('Identificador do caso')
    expect(caseId).toBeInvalid()
    expect(caseId).toHaveAccessibleDescription(/Erro: Informe um identificador/)
  })

  it('valida os limites numéricos e associa o erro ao campo', async () => {
    const user = userEvent.setup()
    const fetchMock = mockFetch(async () => jsonResponse(analysisResponse))
    renderApp('/analise')

    await fillValidCase(user)
    await user.clear(screen.getByLabelText('Umidade do solo (%)'))
    await user.type(screen.getByLabelText('Umidade do solo (%)'), '150')
    await user.click(submitButton())

    expect(fetchMock).not.toHaveBeenCalled()
    expect(screen.getByLabelText('Umidade do solo (%)')).toHaveAccessibleDescription(
      /Erro: A umidade do solo deve ser um número entre 0 e 100%/,
    )
  })

  it('leva do resumo ao campo com erro e atualiza o erro durante a correção', async () => {
    const user = userEvent.setup()
    renderApp('/analise')
    await user.click(submitButton())

    await user.click(screen.getByRole('link', { name: 'Informe a temperatura.' }))
    const temperature = screen.getByLabelText('Temperatura (°C)')
    expect(temperature).toHaveFocus()

    await user.type(temperature, '25')
    expect(temperature).toBeValid()
    expect(screen.getByRole('group', { name: /Corrija 4 campos/ })).toBeInTheDocument()
  })

  it('envia o caso correto e mostra os resultados', async () => {
    const user = userEvent.setup()
    const fetchMock = mockFetch(async () => jsonResponse(analysisResponse))
    renderApp('/analise')

    await fillValidCase(user)
    await user.click(screen.getByLabelText('Manchas observadas'))
    await user.click(submitButton())

    expect(
      await screen.findByRole('heading', { level: 1, name: 'Resultado da análise' }),
    ).toHaveFocus()
    expect(fetchMock).toHaveBeenCalledTimes(1)
    expect(requestBody(fetchMock)).toStrictEqual({
      case_id: 'CASE-001',
      crop: 'tomateiro',
      soil_moisture: 20,
      temperature: 38,
      days_since_last_irrigation: 6,
      nutritional_indicator: 'normal',
      insects_observed: false,
      spots_observed: true,
    })
  })

  it('anuncia o carregamento e impede envios duplicados', async () => {
    const user = userEvent.setup()
    let respond: (response: Response) => void = () => {}
    const fetchMock = mockFetch(
      () =>
        new Promise<Response>((resolve) => {
          respond = resolve
        }),
    )
    renderApp('/analise')
    await fillValidCase(user)

    await user.dblClick(submitButton())
    await user.click(submitButton())

    expect(fetchMock).toHaveBeenCalledTimes(1)
    expect(screen.getByRole('status')).toHaveTextContent('Enviando o caso para análise')
    expect(submitButton()).toHaveAttribute('aria-disabled', 'true')
    expect(submitButton()).toHaveTextContent('Analisando…')

    respond(jsonResponse(analysisResponse))
    expect(await screen.findByRole('heading', { name: 'Resultado da análise' })).toBeVisible()
  })

  it('não dispara envios duplicados por eventos no mesmo instante', async () => {
    const user = userEvent.setup()
    const fetchMock = mockFetch(() => new Promise<Response>(() => {}))
    renderApp('/analise')
    await fillValidCase(user)

    const form = screen.getByRole('form', { name: 'Dados do caso' }) as HTMLFormElement
    form.requestSubmit()
    form.requestSubmit()

    await waitFor(() => expect(fetchMock).toHaveBeenCalled())
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it('limpa os dados e os erros', async () => {
    const user = userEvent.setup()
    renderApp('/analise')
    await fillValidCase(user)
    await user.clear(screen.getByLabelText('Temperatura (°C)'))
    await user.click(submitButton())

    await user.click(screen.getByRole('button', { name: 'Limpar dados' }))

    expect(screen.getByLabelText('Identificador do caso')).toHaveValue('')
    expect(screen.getByLabelText('Indicador nutricional')).toHaveValue('')
    expect(screen.queryByRole('group', { name: /Corrija/ })).not.toBeInTheDocument()
    expect(screen.getByRole('status')).toHaveTextContent('Formulário limpo.')
  })

  it('preserva o caso digitado ao sair e voltar ao formulário', async () => {
    const user = userEvent.setup()
    renderApp('/analise')
    await user.type(screen.getByLabelText('Identificador do caso'), 'CASE-009')

    await user.click(screen.getByRole('link', { name: 'Início' }))
    await user.click(screen.getByRole('link', { name: 'Análise' }))

    expect(screen.getByLabelText('Identificador do caso')).toHaveValue('CASE-009')
  })

  it('cancela a requisição ao sair da página, sem exibir resultado', async () => {
    const user = userEvent.setup()
    const signals: AbortSignal[] = []
    vi.stubGlobal(
      'fetch',
      vi.fn(
        (_url: string, init: RequestInit) =>
          new Promise((_resolve, reject) => {
            signals.push(init.signal as AbortSignal)
            init.signal?.addEventListener('abort', () =>
              reject(new DOMException('Abortado', 'AbortError')),
            )
          }),
      ),
    )
    renderApp('/analise')
    await fillValidCase(user)
    await user.click(submitButton())

    await user.click(screen.getByRole('link', { name: 'Início' }))

    expect(signals[0].aborted).toBe(true)
    expect(screen.getByRole('heading', { level: 1, name: 'AgroDecision' })).toBeInTheDocument()
  })
})

describe('Erros da API', () => {
  async function submitWith(response: () => Promise<Response>) {
    const user = userEvent.setup()
    mockFetch(response)
    renderApp('/analise')
    await fillValidCase(user)
    await user.click(submitButton())
    return screen.findByRole('heading', { name: 'Não foi possível concluir a análise' })
  }

  function expectNoResults() {
    expect(screen.queryByRole('heading', { name: 'Resultado da análise' })).not.toBeInTheDocument()
    expect(screen.getByRole('heading', { level: 1, name: 'Nova análise' })).toBeInTheDocument()
  }

  it('trata o HTTP 422 indicando o campo recusado', async () => {
    await submitWith(async () =>
      jsonResponse(
        { detail: [{ loc: ['body', 'temperature'], msg: 'Input should be', type: 'x' }] },
        422,
      ),
    )

    expect(screen.getByRole('alert')).toHaveTextContent('A API recusou os dados do caso')
    expect(screen.getByLabelText('Temperatura (°C)')).toBeInvalid()
    expect(screen.getByRole('group', { name: /Corrija 1 campo/ })).toHaveFocus()
    expect(screen.queryByText(/Input should be/)).not.toBeInTheDocument()
    expectNoResults()
  })

  it('trata o HTTP 503', async () => {
    await submitWith(async () =>
      jsonResponse({ detail: 'Serviço de análise indisponível: agentes não inicializados.' }, 503),
    )

    expect(screen.getByRole('alert')).toHaveTextContent('ainda não está pronto')
    expectNoResults()
  })

  it('trata o HTTP 500 sem expor detalhes internos', async () => {
    await submitWith(async () => jsonResponse({ detail: 'Falha na execução do agente bayesian.' }, 500))

    expect(screen.getByRole('alert')).toHaveTextContent('erro interno')
    expect(screen.queryByText(/bayesian\./)).not.toBeInTheDocument()
    expectNoResults()
  })

  it('trata erro de rede', async () => {
    await submitWith(async () => {
      throw new TypeError('Failed to fetch')
    })

    expect(screen.getByRole('alert')).toHaveTextContent('Não foi possível conectar à API')
    expectNoResults()
  })

  it('não apresenta uma resposta incompatível com o contrato', async () => {
    const { bayesian_result: _omitted, ...partial } = analysisResponse
    await submitWith(async () => jsonResponse(partial))

    expect(screen.getByRole('alert')).toHaveTextContent('incompatível com o formato esperado')
    expectNoResults()
  })

  it('permite tentar novamente e remove o erro após o sucesso', async () => {
    const user = userEvent.setup()
    const fetchMock = mockFetch(async () => jsonResponse({ detail: 'x' }, 503))
    renderApp('/analise')
    await fillValidCase(user)
    await user.click(submitButton())
    await screen.findByText(/ainda não está pronto/)

    fetchMock.mockImplementation(async () => jsonResponse(analysisResponse))
    await user.click(submitButton())

    expect(await screen.findByRole('heading', { name: 'Resultado da análise' })).toBeVisible()
    expect(fetchMock).toHaveBeenCalledTimes(2)
  })

  it('remove o resultado anterior quando um novo envio falha', async () => {
    const user = userEvent.setup()
    const fetchMock = mockFetch(async () => jsonResponse(analysisResponse))
    renderApp('/analise')
    await fillValidCase(user)
    await user.click(submitButton())
    await screen.findByRole('heading', { name: 'Resultado da análise' })

    await user.click(screen.getByRole('link', { name: 'Voltar ao formulário' }))
    fetchMock.mockImplementation(async () => jsonResponse({ detail: 'x' }, 500))
    await user.click(submitButton())
    await screen.findByText(/erro interno/)
    await user.click(screen.getByRole('link', { name: 'Resultados' }))

    expect(screen.getByRole('heading', { name: 'Nenhum resultado disponível' })).toBeVisible()
  })
})
