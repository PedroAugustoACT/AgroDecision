import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import {
  analysisResponse,
  fillValidCase,
  jsonResponse,
  mockFetch,
  renderApp,
} from '../../test/helpers'
import { llmAgentResult, submittedCase } from '../../test/llmFixtures'

const runButton = () => screen.getByRole('button', { name: /Executar agente LLM|Executando/ })
const section = () => within(screen.getByRole('region', { name: 'Resultado do agente LLM' }))

describe('Agente LLM nos resultados', () => {
  it('não chama a API ao abrir a página', () => {
    const fetchMock = mockFetch(async () => jsonResponse(llmAgentResult))

    renderApp('/resultados', analysisResponse, submittedCase)

    expect(runButton()).toBeVisible()
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('envia o caso confirmado e exibe a hipótese, a justificativa e a citação', async () => {
    const user = userEvent.setup()
    const fetchMock = mockFetch(async () => jsonResponse(llmAgentResult))
    renderApp('/resultados', analysisResponse, submittedCase)

    await user.click(runButton())

    await section().findByText('Agente LLM concluído.')
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit]
    expect(url).toBe('http://localhost:8000/cases/analyze/llm')
    expect(JSON.parse(init.body as string)).toEqual(submittedCase)
    expect(section().getByText('A temperatura de 38 °C está acima de 35 °C.')).toBeVisible()
    expect(section().getByText(/Protocolo PROT-H2, critério C-H2-1/)).toBeVisible()
    expect(section().getAllByText(/não define a hipótese final/).length).toBeGreaterThan(0)
  })

  it('usa o caso enviado pelo formulário', async () => {
    const user = userEvent.setup()
    const fetchMock = mockFetch(async () => jsonResponse(analysisResponse))
    renderApp('/analise')
    await fillValidCase(user)
    await user.click(screen.getByRole('button', { name: 'Analisar caso' }))
    await screen.findByRole('heading', { name: 'Resultado da análise' })

    fetchMock.mockImplementationOnce(async () =>
      jsonResponse({ ...llmAgentResult, case_id: 'CASE-001' }),
    )
    await user.click(runButton())

    await section().findByText('Agente LLM concluído.')
    const [, init] = fetchMock.mock.calls[1] as unknown as [string, RequestInit]
    expect(JSON.parse(init.body as string)).toMatchObject({
      case_id: 'CASE-001',
      soil_moisture: 20,
    })
  })

  it('aparece na comparação sem mudar a hipótese final', async () => {
    const user = userEvent.setup()
    mockFetch(async () => jsonResponse(llmAgentResult))
    renderApp('/resultados', analysisResponse, submittedCase)
    const table = within(screen.getByRole('table', { name: 'Hipótese principal de cada agente' }))
    expect(table.getByRole('row', { name: /LLM/ })).toHaveTextContent('Não executado')

    await user.click(runButton())
    await section().findByText('Agente LLM concluído.')

    expect(table.getByRole('row', { name: /LLM/ })).toHaveTextContent(
      'H2 – Estresse térmico (não define a hipótese final)',
    )
    expect(table.getByRole('row', { name: /Neuro-simbólico/ })).toHaveTextContent(
      analysisResponse.final_hypothesis,
    )
  })

  it('evita chamadas duplicadas', async () => {
    const user = userEvent.setup()
    const fetchMock = mockFetch(() => new Promise<Response>(() => {}))
    renderApp('/resultados', analysisResponse, submittedCase)

    await user.click(runButton())
    await user.click(runButton())

    expect(section().getByRole('status')).toHaveTextContent('Executando o agente LLM')
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it('informa a indisponibilidade e mantém os demais agentes', async () => {
    const user = userEvent.setup()
    mockFetch(async () => jsonResponse({ detail: 'x', code: 'llm_unavailable' }, 503))
    renderApp('/resultados', analysisResponse, submittedCase)

    await user.click(runButton())

    const alert = await section().findByRole('alert')
    await within(alert).findByText(/não está disponível/)
    expect(alert).toHaveTextContent('Os resultados dos demais agentes continuam válidos')
    expect(screen.getByRole('heading', { level: 2, name: 'Resultado Bayesiano' })).toBeVisible()
  })

  it('rejeita resultado de outro caso', async () => {
    const user = userEvent.setup()
    mockFetch(async () => jsonResponse({ ...llmAgentResult, case_id: 'OUTRO' }))
    renderApp('/resultados', analysisResponse, submittedCase)

    await user.click(runButton())

    await section().findByText(/resposta inválida/)
  })

  it('sem o caso enviado, explica como usar o agente', () => {
    renderApp('/resultados', analysisResponse)

    expect(section().getByText(/logo após enviar um caso/)).toBeVisible()
    expect(section().queryByRole('button')).not.toBeInTheDocument()
  })
})
