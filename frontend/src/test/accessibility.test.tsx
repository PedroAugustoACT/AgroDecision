import { screen } from '@testing-library/react'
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

  it('permite rolar as tabelas largas pelo teclado', () => {
    renderApp('/resultados', analysisResponse)

    expect(screen.getByRole('region', { name: 'Comparação por hipótese' })).toHaveAttribute(
      'tabindex',
      '0',
    )
  })
})
