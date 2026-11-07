import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { analysisResponse, baselineResponse, renderApp } from '../test/helpers'
import type { AgriculturalAnalysisResponse } from '../types/api'

function section(name: string) {
  return within(screen.getByRole('region', { name }))
}

function withChanges(changes: (data: AgriculturalAnalysisResponse) => void) {
  const data = structuredClone(analysisResponse)
  changes(data)
  return data
}

describe('Página de resultados', () => {
  it('orienta o usuário quando não há análise', () => {
    renderApp('/resultados')

    expect(screen.getByRole('heading', { name: 'Nenhum resultado disponível' })).toBeVisible()
    expect(screen.getByRole('link', { name: /formulário de análise/ })).toHaveAttribute(
      'href',
      '/analise',
    )
  })

  it('exibe os resultados dos três agentes e o aviso literal da API', () => {
    renderApp('/resultados', analysisResponse)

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

  it('destaca o resultado neuro-simbólico sem tratar a pontuação como probabilidade', () => {
    renderApp('/resultados', analysisResponse)
    const neuro = section('Resultado neuro-simbólico')

    expect(neuro.getByText('Hipótese final').nextSibling).toHaveTextContent(
      'H2 – Estresse térmico',
    )
    expect(neuro.getByText('Pontuação', { selector: 'dt' }).nextSibling).toHaveTextContent(/^0,709$/)
    expect(neuro.getByText('Peso simbólico aplicado').nextSibling).toHaveTextContent(/^0,30$/)
    expect(neuro.getByText('Simbólico × Bayesiano').nextSibling).toHaveTextContent(
      'Concordância parcial',
    )
    expect(neuro.getByText(/não é uma probabilidade calibrada/)).toBeInTheDocument()
    expect(neuro.getByText(analysisResponse.neurosymbolic_result.explanation)).toBeInTheDocument()
  })

  it('mostra o peso efetivamente aplicado quando só a baseline foi ativada', () => {
    renderApp('/resultados', baselineResponse)

    expect(
      section('Resultado neuro-simbólico').getByText('Peso simbólico aplicado').nextSibling,
    ).toHaveTextContent(/^0,15$/)
  })

  it('exibe as evidências simbólicas, com regras e valores observados', () => {
    renderApp('/resultados', analysisResponse)
    const symbolic = section('Resultado simbólico')

    expect(symbolic.getByRole('heading', { name: 'H1 – Estresse hídrico' })).toBeInTheDocument()
    expect(symbolic.getByRole('heading', { name: 'H2 – Estresse térmico' })).toBeInTheDocument()
    expect(symbolic.getByText('RULE_WATER_001')).toBeInTheDocument()
    expect(symbolic.getByText('RULE_THERMAL_001')).toBeInTheDocument()
    expect(
      symbolic.getByText('Temperatura acima do limiar definido para o experimento.'),
    ).toBeInTheDocument()
    expect(symbolic.getByText('Umidade do solo').nextSibling).toHaveTextContent('20%')
    expect(symbolic.getByText('Dias desde a última irrigação').nextSibling).toHaveTextContent(
      '6 dias',
    )
    expect(symbolic.getByText('Temperatura').nextSibling).toHaveTextContent('38 °C')
  })

  it('não afirma que a planta está saudável quando H0 é ativada', () => {
    renderApp('/resultados', baselineResponse)

    expect(section('Resultado simbólico').getByText(/Não afirma que a planta/)).toBeInTheDocument()
  })

  it('exibe as cinco probabilidades Bayesianas, inclusive as baixas', () => {
    renderApp('/resultados', analysisResponse)
    const rows = section('Resultado Bayesiano').getAllByRole('row').slice(1)

    expect(rows.map((row) => row.textContent)).toEqual([
      'H2 – Estresse térmico79,86%',
      'H1 – Estresse hídrico19,04%',
      'H4 – Possível estresse biótico0,88%',
      'H0 – Sem estresse identificado0,12%',
      'H3 – Possível deficiência nutricional0,09%',
    ])
    expect(section('Resultado Bayesiano').getByRole('table')).toHaveAccessibleName(
      /Maior valor: H2 – Estresse térmico, com 79,86%/,
    )
    expect(section('Resultado Bayesiano').getByText('Indicadores bióticos').nextSibling).toHaveTextContent(
      'nenhum',
    )
  })

  it('compara os agentes sem eleger um top-1 para o simbólico', () => {
    renderApp('/resultados', analysisResponse)
    const comparison = section('Comparação entre agentes')

    const main = within(comparison.getByRole('table', { name: 'Hipótese principal de cada agente' }))
    expect(main.getByRole('row', { name: /^Simbólico/ })).toHaveTextContent(
      'H1, H2 (sem hipótese principal)',
    )
    expect(main.getByRole('row', { name: /^Bayesiano/ })).toHaveTextContent('79,86%')
    expect(main.getByRole('row', { name: /^Neuro-simbólico/ })).toHaveTextContent('0,709')

    const byHypothesis = within(comparison.getByRole('table', { name: 'Comparação por hipótese' }))
    expect(byHypothesis.getByRole('row', { name: /^H1/ })).toHaveTextContent('Ativada')
    expect(byHypothesis.getByRole('row', { name: /^H4/ })).toHaveTextContent('Não ativada')
    expect(byHypothesis.getAllByRole('row')).toHaveLength(6)
    expect(comparison.getByText(/entre os agentes simbólico e Bayesiano/)).toBeInTheDocument()
  })

  it('sinaliza divergência e hipótese final diferente da rede', () => {
    renderApp(
      '/resultados',
      withChanges((data) => {
        data.agreement = 'divergence'
        data.neurosymbolic_result.agreement = 'divergence'
        data.bayesian_result.most_likely_hypothesis = 'H1'
      }),
    )

    const comparison = section('Comparação entre agentes')
    expect(comparison.getByText(/Divergência entre os agentes/)).toBeInTheDocument()
    expect(comparison.getByText(/difere da mais provável da rede/)).toBeInTheDocument()
  })

  it('sinaliza pontuações próximas', () => {
    renderApp(
      '/resultados',
      withChanges((data) => {
        data.neurosymbolic_result.final_close_hypotheses = ['H2', 'H1']
      }),
    )

    expect(section('Resultado neuro-simbólico').getByText('Pontuações próximas:')).toBeVisible()
  })

  it('exibe a rastreabilidade em uma seção expansível', async () => {
    const user = userEvent.setup()
    renderApp('/resultados', analysisResponse)
    const traceability = section('Rastreabilidade')
    expect(traceability.getByText('Seed')).not.toBeVisible()

    await user.click(traceability.getByText('Mostrar dados para reproduzir a análise'))

    expect(traceability.getByText('Versão do coordenador').nextSibling).toHaveTextContent('1.0.0')
    expect(traceability.getByText('Dataset').nextSibling).toHaveTextContent('tomato_cases')
    expect(traceability.getByText('Versão do dataset').nextSibling).toHaveTextContent('1.0')
    expect(traceability.getByText('Seed').nextSibling).toHaveTextContent('42')
    expect(traceability.getByText('Casos de treinamento').nextSibling).toHaveTextContent('200')
    expect(traceability.getByText('Dataset sintético').nextSibling).toHaveTextContent('Sim')
    expect(traceability.getByText('Agente neurosymbolic').nextSibling).toHaveTextContent(
      'Versão 1.0.0',
    )
  })

  it('volta ao formulário ou inicia uma nova análise', async () => {
    const user = userEvent.setup()
    renderApp('/resultados', analysisResponse)

    await user.click(screen.getByRole('link', { name: 'Voltar ao formulário' }))
    expect(screen.getByRole('heading', { level: 1, name: 'Nova análise' })).toHaveFocus()

    await user.type(screen.getByLabelText('Identificador do caso'), 'X')
    await user.click(screen.getByRole('link', { name: 'Resultados' }))
    await user.click(screen.getByRole('button', { name: 'Iniciar nova análise' }))

    expect(screen.getByLabelText('Identificador do caso')).toHaveValue('')
    await user.click(screen.getByRole('link', { name: 'Resultados' }))
    expect(screen.getByRole('heading', { name: 'Nenhum resultado disponível' })).toBeVisible()
  })
})
