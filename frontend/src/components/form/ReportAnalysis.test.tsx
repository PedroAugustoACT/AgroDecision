import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { UserEvent } from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { jsonResponse, mockFetch, renderApp } from '../../test/helpers'
import { reportAnalysisResult } from '../../test/llmFixtures'

const runButton = () => screen.getByRole('button', { name: /Analisar o relato|Analisando o relato/ })
const section = () =>
  within(screen.getByRole('region', { name: 'Análise neuro-simbólica preliminar' }))

async function writeReport(user: UserEvent) {
  await user.click(screen.getByRole('radio', { name: /relato textual/ }))
  await user.click(screen.getByLabelText('Descreva o que observou no cultivo'))
  await user.paste('A umidade está em 20% e vi insetos.')
}

describe('Análise neuro-simbólica preliminar', () => {
  it('só aparece no modo de relato', async () => {
    const user = userEvent.setup()
    renderApp('/analise')

    expect(
      screen.queryByRole('region', { name: 'Análise neuro-simbólica preliminar' }),
    ).not.toBeInTheDocument()

    await user.click(screen.getByRole('radio', { name: /relato textual/ }))

    expect(runButton()).toBeVisible()
  })

  it('envia o relato e mostra regras, hipótese e dados decisivos', async () => {
    const user = userEvent.setup()
    const fetchMock = mockFetch(async () => jsonResponse(reportAnalysisResult))
    renderApp('/analise')
    await writeReport(user)

    await user.click(runButton())

    await section().findByText('Análise preliminar concluída.')
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit]
    expect(url).toBe('http://localhost:8000/cases/analyze/report')
    expect(JSON.parse(init.body as string)).toEqual({
      text: 'A umidade está em 20% e vi insetos.',
    })
    expect(section().getByText(/H4 – Possível estresse biótico/)).toBeVisible()
    const rule = section().getByRole('row', { name: /RULE_WATER_001/ })
    expect(rule).toHaveTextContent('Indeterminada')
    expect(section().getByRole('row', { name: /RULE_BIOTIC_001/ })).toHaveTextContent('Ativada')
    expect(section().getByText(/Para decidir as regras em aberto/)).toBeVisible()
    expect(section().getByText(/provisória/)).toBeVisible()
  })

  it('não preenche o formulário nem executa a análise do caso', async () => {
    const user = userEvent.setup()
    const fetchMock = mockFetch(async () => jsonResponse(reportAnalysisResult))
    renderApp('/analise')
    await writeReport(user)

    await user.click(runButton())
    await section().findByText('Análise preliminar concluída.')

    expect(fetchMock).toHaveBeenCalledTimes(1)
    expect(screen.getByLabelText('Umidade do solo (%)')).toHaveValue('')
    expect(screen.getByRole('heading', { level: 1, name: 'Nova análise' })).toBeVisible()
  })

  it('explica quando nenhuma regra pôde ser decidida', async () => {
    const user = userEvent.setup()
    mockFetch(async () => jsonResponse({ ...reportAnalysisResult, agreement: null }))
    renderApp('/analise')
    await writeReport(user)

    await user.click(runButton())

    await section().findByText(/nenhuma regra pôde ser decidida/)
  })

  it('não apresenta um desempate como conclusão', async () => {
    const user = userEvent.setup()
    mockFetch(async () =>
      jsonResponse({ ...reportAnalysisResult, tied_top: true, most_likely_hypothesis: 'H4' }),
    )
    renderApp('/analise')
    await writeReport(user)

    await user.click(runButton())

    await section().findByText(/fatos suficientes para distinguir as hipóteses/)
    expect(section().queryByText(/H4 – Possível estresse biótico/)).not.toBeInTheDocument()
  })

  it('exige um relato antes de chamar a API', async () => {
    const user = userEvent.setup()
    const fetchMock = mockFetch(async () => jsonResponse(reportAnalysisResult))
    renderApp('/analise')
    await user.click(screen.getByRole('radio', { name: /relato textual/ }))

    await user.click(runButton())

    expect(fetchMock).not.toHaveBeenCalled()
    expect(screen.getByLabelText('Descreva o que observou no cultivo')).toHaveFocus()
  })

  it('bloqueia a análise do caso enquanto o relato é analisado', async () => {
    const user = userEvent.setup()
    const fetchMock = mockFetch(() => new Promise<Response>(() => {}))
    renderApp('/analise')
    await writeReport(user)

    await user.click(runButton())
    await user.click(runButton())
    await user.click(screen.getByRole('button', { name: 'Analisar caso' }))

    expect(section().getByRole('status')).toHaveTextContent('Analisando o relato')
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it('informa falhas sem afetar o formulário', async () => {
    const user = userEvent.setup()
    mockFetch(async () => jsonResponse({ detail: 'x', code: 'llm_unavailable' }, 503))
    renderApp('/analise')
    await writeReport(user)

    await user.click(runButton())

    await section().findByText(/não está disponível/)
    expect(section().getByRole('alert')).toHaveTextContent('Não foi possível analisar o relato')
    expect(screen.getByRole('form', { name: 'Dados do caso' })).toBeVisible()
  })

  it('rejeita resposta fora do contrato', async () => {
    const user = userEvent.setup()
    mockFetch(async () => jsonResponse({ ...reportAnalysisResult, hypotheses: [] }))
    renderApp('/analise')
    await writeReport(user)

    await user.click(runButton())

    await section().findByText(/resposta inválida/)
  })

  it('limpar dados remove a análise preliminar', async () => {
    const user = userEvent.setup()
    mockFetch(async () => jsonResponse(reportAnalysisResult))
    renderApp('/analise')
    await writeReport(user)
    await user.click(runButton())
    await section().findByText('Análise preliminar concluída.')

    await user.click(screen.getByRole('button', { name: 'Limpar dados' }))

    expect(section().queryByText(/Hipótese mais pontuada/)).not.toBeInTheDocument()
  })
})
