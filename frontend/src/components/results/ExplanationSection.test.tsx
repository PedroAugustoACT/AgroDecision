import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { analysisResponse, jsonResponse, mockFetch, renderApp } from '../../test/helpers'
import { explanationResponse } from '../../test/llmFixtures'

const generateButton = () => screen.getByRole('button', { name: /Gerar explicação|Gerando/ })
const section = () =>
  within(screen.getByRole('region', { name: 'Explicação em linguagem natural' }))

describe('Explicação dos resultados', () => {
  it('não chama a API ao abrir a página', () => {
    const fetchMock = mockFetch(async () => jsonResponse(explanationResponse))

    renderApp('/resultados', analysisResponse)

    expect(generateButton()).toBeVisible()
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('envia a resposta consolidada sem alterações', async () => {
    const user = userEvent.setup()
    const fetchMock = mockFetch(async () => jsonResponse(explanationResponse))
    renderApp('/resultados', analysisResponse)

    await user.click(generateButton())
    await section().findByRole('group', { name: 'Texto da explicação' })

    expect(fetchMock).toHaveBeenCalledTimes(1)
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit]
    expect(url).toBe('http://localhost:8000/cases/explain')
    expect(JSON.parse(init.body as string)).toEqual(analysisResponse)
  })

  it('exibe a explicação em parágrafos, com o modelo e foco no texto', async () => {
    const user = userEvent.setup()
    mockFetch(async () => jsonResponse(explanationResponse))
    renderApp('/resultados', analysisResponse)

    await user.click(generateButton())

    const text = await section().findByRole('group', { name: 'Texto da explicação' })
    expect(text).toHaveFocus()
    expect(within(text).getByText('A hipótese final indicada é H1.')).toBeVisible()
    expect(within(text).getByText('Limitações: dados sintéticos.')).toBeVisible()
    expect(within(text).getByText(/modelo local qwen3:4b/)).toBeVisible()
    expect(section().getByRole('status')).toHaveTextContent('Explicação gerada.')
  })

  it('mantém todos os blocos originais depois da explicação', async () => {
    const user = userEvent.setup()
    mockFetch(async () => jsonResponse(explanationResponse))
    renderApp('/resultados', analysisResponse)

    await user.click(generateButton())
    await section().findByRole('group', { name: 'Texto da explicação' })

    for (const name of [
      'Resultado neuro-simbólico',
      'Resultado simbólico',
      'Resultado Bayesiano',
      'Comparação entre agentes',
      'Rastreabilidade',
    ]) {
      expect(screen.getByRole('heading', { level: 2, name })).toBeInTheDocument()
    }
    expect(screen.getByRole('note', { name: 'Aviso experimental' })).toHaveTextContent(
      analysisResponse.disclaimer,
    )
  })

  it('anuncia o carregamento e evita chamadas duplicadas', async () => {
    const user = userEvent.setup()
    let finish: (response: Response) => void = () => {}
    const fetchMock = mockFetch(() => new Promise<Response>((resolve) => (finish = resolve)))
    renderApp('/resultados', analysisResponse)

    await user.click(generateButton())
    await user.click(generateButton())

    expect(section().getByRole('status')).toHaveTextContent('Gerando a explicação')
    expect(generateButton()).toHaveAttribute('aria-disabled', 'true')
    expect(fetchMock).toHaveBeenCalledTimes(1)

    finish(jsonResponse(explanationResponse))
    await section().findByRole('group', { name: 'Texto da explicação' })
    expect(screen.queryByRole('button', { name: 'Gerar explicação' })).not.toBeInTheDocument()
  })

  it('não gera de novo ao voltar à página de resultados', async () => {
    const user = userEvent.setup()
    const fetchMock = mockFetch(async () => jsonResponse(explanationResponse))
    renderApp('/resultados', analysisResponse)
    await user.click(generateButton())
    await section().findByRole('group', { name: 'Texto da explicação' })

    await user.click(screen.getByRole('link', { name: 'Voltar ao formulário' }))
    await user.click(screen.getByRole('link', { name: 'Resultados' }))

    expect(section().getByRole('group', { name: 'Texto da explicação' })).toBeVisible()
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it('descarta a explicação ao iniciar nova análise', async () => {
    const user = userEvent.setup()
    mockFetch(async () => jsonResponse(explanationResponse))
    renderApp('/resultados', analysisResponse)
    await user.click(generateButton())
    await section().findByRole('group', { name: 'Texto da explicação' })

    await user.click(screen.getByRole('button', { name: 'Iniciar nova análise' }))
    await user.click(screen.getByRole('link', { name: 'Resultados' }))

    expect(screen.getByRole('heading', { name: 'Nenhum resultado disponível' })).toBeVisible()
  })

  it.each([
    [503, 'llm_unavailable', /Ollama\) não está disponível/],
    [503, 'llm_model_not_found', /não está instalado no Ollama/],
    [504, 'llm_timeout', /não respondeu a tempo/],
    [502, 'llm_invalid_response', /resposta inválida, que foi descartada/],
  ])('falha %s %s mantém os resultados e permite repetir', async (status, code, message) => {
    const user = userEvent.setup()
    mockFetch(async () => jsonResponse({ detail: 'interno', code }, status))
    renderApp('/resultados', analysisResponse)

    await user.click(generateButton())

    const alert = await section().findByRole('alert')
    await within(alert).findByText(message)
    expect(alert).toHaveTextContent('Não foi possível gerar a explicação')
    expect(alert).toHaveTextContent('continuam válidos')
    expect(alert).not.toHaveTextContent('interno')
    expect(screen.getByRole('heading', { level: 2, name: 'Resultado Bayesiano' })).toBeVisible()
    expect(generateButton()).toHaveAttribute('aria-disabled', 'false')
  })

  it('rejeita explicação de outro caso', async () => {
    const user = userEvent.setup()
    mockFetch(async () => jsonResponse({ ...explanationResponse, case_id: 'OUTRO' }))
    renderApp('/resultados', analysisResponse)

    await user.click(generateButton())

    await section().findByText(/resposta inválida/)
    expect(section().queryByRole('group', { name: 'Texto da explicação' })).not.toBeInTheDocument()
  })

  it('tenta novamente depois de uma falha', async () => {
    const user = userEvent.setup()
    const fetchMock = mockFetch(async () => jsonResponse(explanationResponse))
    fetchMock.mockImplementationOnce(async () =>
      jsonResponse({ detail: 'x', code: 'llm_timeout' }, 504),
    )
    renderApp('/resultados', analysisResponse)
    await user.click(generateButton())
    await section().findByText(/não respondeu a tempo/)

    await user.click(generateButton())

    await section().findByRole('group', { name: 'Texto da explicação' })
    expect(section().queryByText(/não respondeu a tempo/)).not.toBeInTheDocument()
  })
})
