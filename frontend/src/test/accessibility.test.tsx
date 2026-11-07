import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import {
  analysisResponse,
  baselineResponse,
  expectNoAxeViolations,
  fillValidCase,
  jsonResponse,
  mockFetch,
  renderApp,
} from './helpers'
import {
  explanationResponse,
  extractionResponse,
  llmAgentResult,
  reportAnalysisResult,
  submittedCase,
} from './llmFixtures'

// A análise automatizada cobre só parte dos critérios da WCAG. Verificações
// manuais: docs/frontend.md.
describe('Acessibilidade (axe-core)', () => {
  it('página inicial', async () => {
    const { container } = renderApp('/')
    await expectNoAxeViolations(container)
  })

  it('formulário vazio', async () => {
    const { container } = renderApp('/analise')
    await expectNoAxeViolations(container)
  })

  it('formulário com erros de validação', async () => {
    const user = userEvent.setup()
    const { container } = renderApp('/analise')

    await user.click(screen.getByRole('button', { name: 'Analisar caso' }))

    await expectNoAxeViolations(container)
  })

  it('formulário com erro da API', async () => {
    const user = userEvent.setup()
    mockFetch(async () => jsonResponse({ detail: 'x' }, 503))
    const { container } = renderApp('/analise')
    await fillValidCase(user)
    await user.click(screen.getByRole('button', { name: 'Analisar caso' }))
    await screen.findByText(/ainda não está pronto/)

    await expectNoAxeViolations(container)
  })

  it('resultados com seções recolhidas', async () => {
    const { container } = renderApp('/resultados', analysisResponse)
    await expectNoAxeViolations(container)
  })

  it('resultados com seções expandidas', async () => {
    const user = userEvent.setup()
    const { container } = renderApp('/resultados', baselineResponse)

    await user.click(screen.getByText('Composição das pontuações'))
    await user.click(screen.getByText('Mostrar dados para reproduzir a análise'))

    await expectNoAxeViolations(container)
  })

  it('formulário no modo de relato', async () => {
    const user = userEvent.setup()
    const { container } = renderApp('/analise')

    await user.click(screen.getByRole('radio', { name: /relato textual/ }))

    await expectNoAxeViolations(container)
  })

  it('relato com erro de validação', async () => {
    const user = userEvent.setup()
    const { container } = renderApp('/analise')
    await user.click(screen.getByRole('radio', { name: /relato textual/ }))

    await user.click(screen.getByRole('button', { name: 'Extrair dados do relato' }))

    await expectNoAxeViolations(container)
  })

  it('extração em andamento', async () => {
    const user = userEvent.setup()
    mockFetch(() => new Promise<Response>(() => {}))
    const { container } = renderApp('/analise')
    await user.click(screen.getByRole('radio', { name: /relato textual/ }))
    await user.type(screen.getByLabelText(/Descreva o que observou/), 'Solo seco.')
    await user.click(screen.getByRole('button', { name: 'Extrair dados do relato' }))

    await expectNoAxeViolations(container)
  })

  it('campos extraídos, pendentes e com erro de confirmação', async () => {
    const user = userEvent.setup()
    mockFetch(async () =>
      jsonResponse(
        extractionResponse(
          { days_since_last_irrigation: 4, spots_observed: true },
          {
            soil_moisture: {
              status: 'needs_confirmation',
              source_text: 'Solo seco',
              note: 'Sem valor.',
            },
          },
        ),
      ),
    )
    const { container } = renderApp('/analise')
    await user.click(screen.getByRole('radio', { name: /relato textual/ }))
    await user.type(screen.getByLabelText(/Descreva o que observou/), 'Solo seco.')
    await user.click(screen.getByRole('button', { name: 'Extrair dados do relato' }))
    await screen.findByText(/Extração concluída/)
    await expectNoAxeViolations(container)

    await user.click(screen.getByRole('button', { name: 'Analisar caso' }))

    await expectNoAxeViolations(container)
  })

  it('falha da extração', async () => {
    const user = userEvent.setup()
    mockFetch(async () => jsonResponse({ detail: 'x', code: 'llm_unavailable' }, 503))
    const { container } = renderApp('/analise')
    await user.click(screen.getByRole('radio', { name: /relato textual/ }))
    await user.type(screen.getByLabelText(/Descreva o que observou/), 'Solo seco.')
    await user.click(screen.getByRole('button', { name: 'Extrair dados do relato' }))
    await screen.findByText(/não está disponível/)

    await expectNoAxeViolations(container)
  })

  it('explicação em andamento', async () => {
    const user = userEvent.setup()
    mockFetch(() => new Promise<Response>(() => {}))
    const { container } = renderApp('/resultados', analysisResponse)

    await user.click(screen.getByRole('button', { name: 'Gerar explicação' }))

    await expectNoAxeViolations(container)
  })

  it('explicação concluída', async () => {
    const user = userEvent.setup()
    mockFetch(async () => jsonResponse(explanationResponse))
    const { container } = renderApp('/resultados', analysisResponse)
    await user.click(screen.getByRole('button', { name: 'Gerar explicação' }))
    await screen.findByRole('group', { name: 'Texto da explicação' })

    await expectNoAxeViolations(container)
  })

  it('falha da explicação', async () => {
    const user = userEvent.setup()
    mockFetch(async () => jsonResponse({ detail: 'x', code: 'llm_timeout' }, 504))
    const { container } = renderApp('/resultados', analysisResponse)
    await user.click(screen.getByRole('button', { name: 'Gerar explicação' }))
    await screen.findByText(/não respondeu a tempo/)

    await expectNoAxeViolations(container)
  })

  it('agente LLM concluído e na comparação', async () => {
    const user = userEvent.setup()
    mockFetch(async () => jsonResponse(llmAgentResult))
    const { container } = renderApp('/resultados', analysisResponse, submittedCase)
    await user.click(screen.getByRole('button', { name: 'Executar agente LLM' }))
    await screen.findByText('Agente LLM concluído.')

    await expectNoAxeViolations(container)
  })

  it('falha do agente LLM', async () => {
    const user = userEvent.setup()
    mockFetch(async () => jsonResponse({ detail: 'x', code: 'llm_unavailable' }, 503))
    const { container } = renderApp('/resultados', analysisResponse, submittedCase)
    await user.click(screen.getByRole('button', { name: 'Executar agente LLM' }))
    await screen.findByText('Agente LLM indisponível')

    await expectNoAxeViolations(container)
  })

  it('análise preliminar do relato', async () => {
    const user = userEvent.setup()
    mockFetch(async () => jsonResponse(reportAnalysisResult))
    const { container } = renderApp('/analise')
    await user.click(screen.getByRole('radio', { name: /relato textual/ }))
    await user.type(screen.getByLabelText(/Descreva o que observou/), 'Solo seco.')
    await user.click(screen.getByRole('button', { name: 'Analisar o relato agora' }))
    await screen.findByText('Análise preliminar concluída.')

    await expectNoAxeViolations(container)
  })

  it('resultados sem análise', async () => {
    const { container } = renderApp('/resultados')
    await expectNoAxeViolations(container)
  })

  it('página não encontrada', async () => {
    const { container } = renderApp('/inexistente')
    await expectNoAxeViolations(container)
  })
})

describe('Navegação por teclado', () => {
  it('oferece o atalho para o conteúdo principal como primeiro foco', async () => {
    const user = userEvent.setup()
    renderApp('/')

    await user.tab()
    const skipLink = screen.getByRole('link', { name: 'Ir para o conteúdo principal' })
    expect(skipLink).toHaveFocus()

    await user.keyboard('{Enter}')
    expect(screen.getByRole('main')).toHaveFocus()
  })

  it('percorre o formulário na ordem visual e envia com Enter', async () => {
    const user = userEvent.setup()
    const fetchMock = mockFetch(async () => jsonResponse(analysisResponse))
    renderApp('/analise')
    screen.getByLabelText('Identificador do caso').focus()

    const expected = [
      'Umidade do solo (%)',
      'Temperatura (°C)',
      'Dias desde a última irrigação',
      'Indicador nutricional',
      'Insetos observados',
      'Manchas observadas',
    ]
    for (const label of expected) {
      await user.tab()
      expect(screen.getByLabelText(label)).toHaveFocus()
    }
    await user.tab()
    expect(screen.getByRole('button', { name: 'Analisar caso' })).toHaveFocus()
    await user.tab()
    expect(screen.getByRole('button', { name: 'Limpar dados' })).toHaveFocus()

    await fillValidCase(user)
    screen.getByLabelText('Identificador do caso').focus()
    await user.keyboard('{Enter}')

    expect(await screen.findByRole('heading', { name: 'Resultado da análise' })).toHaveFocus()
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it('usa o relato, as opções de observação e a extração somente pelo teclado', async () => {
    const user = userEvent.setup()
    mockFetch(async () => jsonResponse(extractionResponse({ soil_moisture: 35 })))
    renderApp('/analise')

    screen.getByRole('radio', { name: 'Preenchimento manual' }).focus()
    await user.keyboard('{ArrowDown}')
    expect(screen.getByRole('radio', { name: /relato textual/ })).toBeChecked()

    await user.tab()
    expect(screen.getByLabelText(/Descreva o que observou/)).toHaveFocus()
    await user.keyboard('Solo com 35% de umidade.')
    await user.tab()
    expect(screen.getByRole('button', { name: 'Extrair dados do relato' })).toHaveFocus()
    await user.keyboard('{Enter}')
    await screen.findByText(/Extração concluída/)

    const yes = within(screen.getByRole('group', { name: 'Insetos observados' })).getByRole(
      'radio',
      { name: 'Sim' },
    )
    yes.focus()
    await user.keyboard(' ')
    expect(yes).toBeChecked()
  })

  it('permite rolar as tabelas largas pelo teclado', () => {
    renderApp('/resultados', analysisResponse)

    expect(screen.getByRole('region', { name: 'Comparação por hipótese' })).toHaveAttribute(
      'tabindex',
      '0',
    )
  })
})
