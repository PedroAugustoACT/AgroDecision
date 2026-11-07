import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { UserEvent } from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { analysisResponse, jsonResponse, mockFetch, renderApp } from '../test/helpers'
import { extractionResponse } from '../test/llmFixtures'

const REPORT = 'O solo está seco e faz quatro dias que não irrigo.'

const assistedMode = () =>
  screen.getByRole('radio', { name: 'Preenchimento assistido por relato textual' })
const manualMode = () => screen.getByRole('radio', { name: 'Preenchimento manual' })
const reportField = () => screen.getByLabelText('Descreva o que observou no cultivo')
const extractButton = () => screen.getByRole('button', { name: /Extrair dados|Extraindo/ })
const analyzeButton = () => screen.getByRole('button', { name: 'Analisar caso' })
const insects = () => screen.getByRole('group', { name: 'Insetos observados' })
const spots = () => screen.getByRole('group', { name: 'Manchas observadas' })

function urlsOf(fetchMock: ReturnType<typeof mockFetch>): string[] {
  return (fetchMock.mock.calls as unknown as [string][]).map(([url]) => url)
}

async function extractReport(user: UserEvent, report = REPORT) {
  await user.click(assistedMode())
  await user.click(reportField())
  await user.paste(report)
  await user.click(extractButton())
  await screen.findByText(/Extração concluída/)
}

function mockExtractionThenAnalysis(extraction = extractionResponse()) {
  return mockFetch(async () => jsonResponse(extraction))
}

describe('Modo de preenchimento', () => {
  it('começa no modo manual, sem o relato e com o formulário comum', () => {
    renderApp('/analise')

    expect(manualMode()).toBeChecked()
    expect(screen.queryByLabelText('Descreva o que observou no cultivo')).not.toBeInTheDocument()
    expect(screen.getByLabelText('Insetos observados')).toHaveAttribute('type', 'checkbox')
  })

  it('alterna para o relato sem esconder o formulário estruturado', async () => {
    const user = userEvent.setup()
    renderApp('/analise')

    await user.click(assistedMode())

    expect(reportField()).toBeVisible()
    expect(screen.getByRole('form', { name: 'Dados do caso' })).toBeVisible()
  })

  it('volta ao modo manual sem perder o relato nem os dados', async () => {
    const user = userEvent.setup()
    mockExtractionThenAnalysis(extractionResponse({ days_since_last_irrigation: 4 }))
    renderApp('/analise')
    await extractReport(user)
    await user.type(screen.getByLabelText('Temperatura (°C)'), '30')

    await user.click(manualMode())

    expect(screen.queryByLabelText('Descreva o que observou no cultivo')).not.toBeInTheDocument()
    expect(screen.getByLabelText('Dias desde a última irrigação')).toHaveValue('4')
    expect(screen.getByLabelText('Temperatura (°C)')).toHaveValue('30')

    await user.click(assistedMode())
    expect(reportField()).toHaveValue(REPORT)
  })
})

describe('Extração do relato', () => {
  it('envia somente o texto ao endpoint de extração', async () => {
    const user = userEvent.setup()
    const fetchMock = mockExtractionThenAnalysis()
    renderApp('/analise')

    await extractReport(user, `  ${REPORT}  `)

    expect(urlsOf(fetchMock)).toEqual(['http://localhost:8000/cases/extract'])
    const [, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit]
    expect(JSON.parse(init.body as string)).toEqual({ text: REPORT })
  })

  it('exige um relato antes de chamar a API e leva o foco ao campo', async () => {
    const user = userEvent.setup()
    const fetchMock = mockExtractionThenAnalysis()
    renderApp('/analise')
    await user.click(assistedMode())

    await user.click(extractButton())

    expect(fetchMock).not.toHaveBeenCalled()
    expect(reportField()).toHaveFocus()
    expect(reportField()).toBeInvalid()
    expect(reportField()).toHaveAccessibleDescription(/Erro: Descreva as observações/)
  })

  it('recusa relatos acima do limite', async () => {
    const user = userEvent.setup()
    const fetchMock = mockExtractionThenAnalysis()
    renderApp('/analise')
    await user.click(assistedMode())
    await user.click(reportField())
    await user.paste('x'.repeat(2001))

    await user.click(extractButton())

    expect(fetchMock).not.toHaveBeenCalled()
    expect(reportField()).toHaveAccessibleDescription(/no máximo 2000 caracteres/)
  })

  it('anuncia o carregamento e ignora um segundo clique', async () => {
    const user = userEvent.setup()
    let finish: (response: Response) => void = () => {}
    const fetchMock = mockFetch(
      () => new Promise<Response>((resolve) => (finish = resolve)),
    )
    renderApp('/analise')
    await user.click(assistedMode())
    await user.click(reportField())
    await user.paste(REPORT)

    await user.click(extractButton())
    await user.click(extractButton())

    const panel = within(screen.getByRole('region', { name: 'Relato das observações' }))
    expect(panel.getByRole('status')).toHaveTextContent('Extraindo os dados do relato')
    expect(extractButton()).toHaveAttribute('aria-disabled', 'true')
    expect(extractButton()).toHaveFocus()
    expect(fetchMock).toHaveBeenCalledTimes(1)

    finish(jsonResponse(extractionResponse()))
    expect(await panel.findByRole('status')).toHaveTextContent(/Extração concluída/)
  })

  it('não permite iniciar a análise durante a extração', async () => {
    const user = userEvent.setup()
    const fetchMock = mockFetch(() => new Promise<Response>(() => {}))
    renderApp('/analise')
    await user.click(assistedMode())
    await user.click(reportField())
    await user.paste(REPORT)
    await user.click(extractButton())

    await user.click(analyzeButton())

    expect(analyzeButton()).toHaveAttribute('aria-disabled', 'true')
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it('preenche os campos identificados e mostra de onde vieram', async () => {
    const user = userEvent.setup()
    mockExtractionThenAnalysis(
      extractionResponse({
        soil_moisture: 27.5,
        temperature: 31,
        days_since_last_irrigation: 4,
        nutritional_indicator: 'baixo',
        insects_observed: true,
        spots_observed: false,
      }),
    )
    renderApp('/analise')

    await extractReport(user)

    const moisture = screen.getByLabelText('Umidade do solo (%)')
    expect(moisture).toHaveValue('27,5')
    expect(moisture).toHaveAccessibleDescription(
      /Origem: identificado no relato. Trecho do relato: “trecho de soil_moisture”/,
    )
    expect(screen.getByLabelText('Temperatura (°C)')).toHaveValue('31')
    expect(screen.getByLabelText('Dias desde a última irrigação')).toHaveValue('4')
    expect(screen.getByLabelText('Indicador nutricional')).toHaveValue('baixo')
    expect(within(insects()).getByRole('radio', { name: 'Sim' })).toBeChecked()
    expect(within(spots()).getByRole('radio', { name: 'Não' })).toBeChecked()
  })

  it('gera o identificador do caso pela aplicação', async () => {
    const user = userEvent.setup()
    mockExtractionThenAnalysis()
    renderApp('/analise')

    await extractReport(user)
    const caseId = screen.getByLabelText<HTMLInputElement>('Identificador do caso')
    expect(caseId.value).toMatch(/^RELATO-/)
  })

  it('marca como pendentes os campos não mencionados, sem assumir valores', async () => {
    const user = userEvent.setup()
    mockExtractionThenAnalysis(extractionResponse({ days_since_last_irrigation: 4 }))
    renderApp('/analise')

    await extractReport(user)

    const moisture = screen.getByLabelText('Umidade do solo (%)')
    expect(moisture).toHaveValue('')
    expect(moisture).toHaveAccessibleDescription(/Pendente: não mencionado no relato/)
    expect(screen.getByLabelText('Indicador nutricional')).toHaveValue('')
    for (const group of [insects(), spots()]) {
      expect(within(group).getByRole('radio', { name: 'Sim' })).not.toBeChecked()
      expect(within(group).getByRole('radio', { name: 'Não' })).not.toBeChecked()
      expect(group).toHaveAccessibleDescription(/Pendente: não mencionado no relato/)
    }
    expect(screen.getByText(/1 de 6 campos identificados no relato, 5 pendentes/)).toBeVisible()
  })

  it('explica os campos que requerem confirmação', async () => {
    const user = userEvent.setup()
    mockExtractionThenAnalysis(
      extractionResponse(
        {},
        {
          soil_moisture: {
            status: 'needs_confirmation',
            source_text: 'O solo está seco',
            note: 'O relato menciona este dado, mas sem um valor que possa ser usado.',
          },
        },
      ),
    )
    renderApp('/analise')

    await extractReport(user)

    expect(screen.getByLabelText('Umidade do solo (%)')).toHaveAccessibleDescription(
      /Pendente: requer confirmação. O relato menciona este dado.*“O solo está seco”/,
    )
  })

  it('identifica o campo corrigido pelo usuário', async () => {
    const user = userEvent.setup()
    mockExtractionThenAnalysis(extractionResponse({ soil_moisture: 35 }))
    renderApp('/analise')
    await extractReport(user)

    const moisture = screen.getByLabelText('Umidade do solo (%)')
    await user.clear(moisture)
    await user.type(moisture, '40')

    expect(moisture).toHaveValue('40')
    expect(moisture).toHaveAccessibleDescription(/Origem: informado ou corrigido por você/)
  })

  it('identifica o campo pendente preenchido pelo usuário', async () => {
    const user = userEvent.setup()
    mockExtractionThenAnalysis()
    renderApp('/analise')
    await extractReport(user)

    await user.type(screen.getByLabelText('Temperatura (°C)'), '30')

    expect(screen.getByLabelText('Temperatura (°C)')).toHaveAccessibleDescription(
      /Origem: informado ou corrigido por você/,
    )
  })

  it('não substitui o que o usuário digitou antes da extração', async () => {
    const user = userEvent.setup()
    mockExtractionThenAnalysis(extractionResponse({ soil_moisture: 35 }))
    renderApp('/analise')
    await user.type(screen.getByLabelText('Umidade do solo (%)'), '50')
    await user.type(screen.getByLabelText('Identificador do caso'), 'MEU-CASO')

    await extractReport(user)

    expect(screen.getByLabelText('Umidade do solo (%)')).toHaveValue('50')
    expect(screen.getByLabelText('Identificador do caso')).toHaveValue('MEU-CASO')
    expect(screen.getByText(/1 mantidos como informados por você/)).toBeVisible()
  })

  it('preserva o que o usuário digita enquanto a extração está em andamento', async () => {
    const user = userEvent.setup()
    let finish: (response: Response) => void = () => {}
    mockFetch(() => new Promise<Response>((resolve) => (finish = resolve)))
    renderApp('/analise')
    await user.click(assistedMode())
    await user.click(reportField())
    await user.paste(REPORT)
    await user.click(extractButton())

    await user.type(screen.getByLabelText('Temperatura (°C)'), '22')
    finish(jsonResponse(extractionResponse({ soil_moisture: 35 })))
    await screen.findByText(/Extração concluída/)

    expect(screen.getByLabelText('Temperatura (°C)')).toHaveValue('22')
    expect(screen.getByLabelText('Umidade do solo (%)')).toHaveValue('35')
  })

  it('limpar dados remove relato, valores e origens', async () => {
    const user = userEvent.setup()
    mockExtractionThenAnalysis(extractionResponse({ soil_moisture: 35 }))
    renderApp('/analise')
    await extractReport(user)

    await user.click(screen.getByRole('button', { name: 'Limpar dados' }))

    expect(reportField()).toHaveValue('')
    expect(screen.getByLabelText('Umidade do solo (%)')).toHaveValue('')
    expect(screen.getByLabelText('Insetos observados')).toHaveAttribute('type', 'checkbox')
    expect(screen.queryByText(/Extração concluída/)).not.toBeInTheDocument()
  })
})

describe('Confirmação antes da análise', () => {
  it('a extração nunca executa a análise', async () => {
    const user = userEvent.setup()
    const fetchMock = mockExtractionThenAnalysis(
      extractionResponse({
        soil_moisture: 20,
        temperature: 38,
        days_since_last_irrigation: 6,
        nutritional_indicator: 'normal',
        insects_observed: false,
        spots_observed: false,
      }),
    )
    renderApp('/analise')

    await extractReport(user)

    expect(fetchMock).toHaveBeenCalledTimes(1)
    expect(urlsOf(fetchMock)[0]).toContain('/cases/extract')
    expect(screen.getByRole('heading', { level: 1, name: 'Nova análise' })).toBeVisible()
  })

  it('bloqueia a análise enquanto houver campos pendentes', async () => {
    const user = userEvent.setup()
    const fetchMock = mockExtractionThenAnalysis(
      extractionResponse({
        soil_moisture: 20,
        temperature: 38,
        days_since_last_irrigation: 6,
        nutritional_indicator: 'normal',
      }),
    )
    renderApp('/analise')
    await extractReport(user)

    await user.click(analyzeButton())

    const summary = screen.getByRole('group', { name: /Corrija 2 campos/ })
    expect(summary).toHaveFocus()
    expect(within(summary).getByRole('link', { name: /foram observados insetos/ })).toHaveAttribute(
      'href',
      '#campo-insects_observed',
    )
    expect(fetchMock).toHaveBeenCalledTimes(1)
    expect(insects()).toHaveAccessibleDescription(/Erro: Confirme se foram observados insetos/)
  })

  it('o link do resumo leva o foco à primeira opção da observação', async () => {
    const user = userEvent.setup()
    mockExtractionThenAnalysis()
    renderApp('/analise')
    await extractReport(user)
    await user.click(analyzeButton())

    await user.click(screen.getByRole('link', { name: /foram observadas manchas/ }))

    expect(within(spots()).getByRole('radio', { name: 'Sim' })).toHaveFocus()
  })

  it('analisa depois da revisão, com exatamente o contrato do caso', async () => {
    const user = userEvent.setup()
    const fetchMock = mockFetch(async () => jsonResponse(extractionResponse()))
    fetchMock.mockImplementationOnce(async () =>
      jsonResponse(
        extractionResponse({ days_since_last_irrigation: 6, spots_observed: true }),
      ),
    )
    renderApp('/analise')
    await extractReport(user)

    const caseId = screen.getByLabelText('Identificador do caso')
    await user.clear(caseId)
    await user.type(caseId, analysisResponse.case_id)
    await user.type(screen.getByLabelText('Umidade do solo (%)'), '20,5')
    await user.type(screen.getByLabelText('Temperatura (°C)'), '38')
    await user.selectOptions(screen.getByLabelText('Indicador nutricional'), 'normal')
    await user.click(within(insects()).getByRole('radio', { name: 'Não' }))

    fetchMock.mockImplementationOnce(async () => jsonResponse(analysisResponse))
    await user.click(analyzeButton())

    await screen.findByRole('heading', { name: 'Resultado da análise' })
    expect(urlsOf(fetchMock)[1]).toContain('/cases/analyze')
    const [, init] = fetchMock.mock.calls[1] as unknown as [string, RequestInit]
    expect(JSON.parse(init.body as string)).toEqual({
      case_id: analysisResponse.case_id,
      crop: 'tomateiro',
      soil_moisture: 20.5,
      temperature: 38,
      days_since_last_irrigation: 6,
      nutritional_indicator: 'normal',
      insects_observed: false,
      spots_observed: true,
    })
  })

  it('as observações são opcionais só antes de uma extração', async () => {
    const user = userEvent.setup()
    mockExtractionThenAnalysis()
    renderApp('/analise')
    expect(screen.getByRole('group', { name: 'Observações visuais (opcional)' })).toBeVisible()
    expect(screen.getByText(/exceto as observações visuais/)).toBeVisible()

    await extractReport(user)

    expect(screen.getByRole('group', { name: 'Observações visuais' })).toBeVisible()
    expect(screen.getByText('Responda Sim ou Não para cada observação.')).toBeVisible()
    expect(screen.queryByText(/exceto as observações visuais/)).not.toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Limpar dados' }))

    expect(screen.getByRole('group', { name: 'Observações visuais (opcional)' })).toBeVisible()
  })

  it('o erro de confirmação some quando o usuário responde', async () => {
    const user = userEvent.setup()
    mockExtractionThenAnalysis()
    renderApp('/analise')
    await extractReport(user)
    await user.click(analyzeButton())

    await user.click(within(insects()).getByRole('radio', { name: 'Sim' }))

    expect(insects()).not.toHaveAccessibleDescription(/Erro/)
    expect(insects()).toHaveAccessibleDescription(/Origem: informado ou corrigido por você/)
  })
})

describe('Falhas da extração', () => {
  it.each([
    [503, 'llm_unavailable', /Ollama\) não está disponível/],
    [503, 'llm_model_not_found', /não está instalado no Ollama/],
    [503, 'llm_disabled', /está desativada/],
    [504, 'llm_timeout', /não respondeu a tempo/],
    [502, 'llm_invalid_response', /resposta inválida, que foi descartada/],
  ])('HTTP %s com %s mostra mensagem clara', async (status, code, message) => {
    const user = userEvent.setup()
    mockFetch(async () => jsonResponse({ detail: 'segredo interno', code }, status))
    renderApp('/analise')
    await user.click(assistedMode())
    await user.click(reportField())
    await user.paste(REPORT)

    await user.click(extractButton())

    const alert = await screen.findByText(message)
    expect(alert).toBeVisible()
    expect(screen.queryByText(/segredo interno/)).not.toBeInTheDocument()
    expect(screen.getByLabelText('Umidade do solo (%)')).toHaveValue('')
  })

  it('resposta fora do contrato não é aplicada ao formulário', async () => {
    const user = userEvent.setup()
    mockFetch(async () => jsonResponse({ extracted_data: { soil_moisture: 15 } }))
    renderApp('/analise')
    await user.click(assistedMode())
    await user.click(reportField())
    await user.paste(REPORT)

    await user.click(extractButton())

    await screen.findByText(/resposta inválida/)
    expect(screen.getByLabelText('Umidade do solo (%)')).toHaveValue('')
  })

  it('mantém o formulário disponível e a análise funcionando sem o Ollama', async () => {
    const user = userEvent.setup()
    const fetchMock = mockFetch(async () =>
      jsonResponse({ detail: 'x', code: 'llm_unavailable' }, 503),
    )
    renderApp('/analise')
    await user.click(assistedMode())
    await user.click(reportField())
    await user.paste(REPORT)
    await user.click(extractButton())
    await screen.findByText(/não está disponível/)

    await user.type(screen.getByLabelText('Identificador do caso'), analysisResponse.case_id)
    await user.type(screen.getByLabelText('Umidade do solo (%)'), '20')
    await user.type(screen.getByLabelText('Temperatura (°C)'), '38')
    await user.type(screen.getByLabelText('Dias desde a última irrigação'), '6')
    await user.selectOptions(screen.getByLabelText('Indicador nutricional'), 'normal')
    fetchMock.mockImplementationOnce(async () => jsonResponse(analysisResponse))
    await user.click(analyzeButton())

    await waitFor(() =>
      expect(screen.getByRole('heading', { name: 'Resultado da análise' })).toBeVisible(),
    )
  })
})
