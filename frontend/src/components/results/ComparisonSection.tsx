import { HYPOTHESIS_CODES } from '../../types/api'
import type { AgriculturalAnalysisResponse, LLMAgentResult } from '../../types/api'
import { formatProbability, formatScore } from '../../utils/format'
import { AGREEMENT_INFO, hypothesisName } from '../../utils/hypotheses'
import { ScrollableTable } from './ScrollableTable'
import styles from './Results.module.css'

interface ComparisonSectionProps {
  result: AgriculturalAnalysisResponse
  llmResult: LLMAgentResult | null
}

export function ComparisonSection({ result, llmResult }: ComparisonSectionProps) {
  const { symbolic_result: symbolic, bayesian_result: bayesian } = result
  const integrated = result.neurosymbolic_result
  const agreement = AGREEMENT_INFO[result.agreement]
  const bayesianTop = bayesian.most_likely_hypothesis

  const probabilityOf = (code: string) =>
    bayesian.hypotheses.find((item) => item.hypothesis === code)?.probability ?? 0
  const scoreOf = (code: string) =>
    integrated.hypotheses.find((item) => item.hypothesis === code)?.score ?? 0

  return (
    <section aria-labelledby="secao-comparacao">
      <h2 id="secao-comparacao">Comparação entre agentes</h2>

      <p className={styles.agreementLine}>
        <strong>
          <span aria-hidden="true">{agreement.symbol} </span>
          {agreement.label} entre os agentes simbólico e Bayesiano.
        </strong>{' '}
        {agreement.description}
      </p>
      {result.final_hypothesis !== bayesianTop && (
        <p>
          A hipótese final ({result.final_hypothesis}) difere da mais provável da rede Bayesiana (
          {bayesianTop}).
        </p>
      )}

      <ScrollableTable label="Hipótese principal de cada agente">
        <caption>Hipótese principal de cada agente</caption>
        <thead>
          <tr>
            <th scope="col">Agente</th>
            <th scope="col">Tipo de saída</th>
            <th scope="col">Resultado</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <th scope="row">Simbólico</th>
            <td>Multirrótulo: hipóteses ativadas</td>
            <td>
              {symbolic.hypotheses.length > 0 ? symbolic.hypotheses.join(', ') : 'Nenhuma'} (sem
              hipótese principal)
            </td>
          </tr>
          <tr>
            <th scope="row">Bayesiano</th>
            <td>Distribuição de probabilidades</td>
            <td>
              {hypothesisName(bayesianTop)} ({formatProbability(probabilityOf(bayesianTop))})
            </td>
          </tr>
          <tr>
            <th scope="row">Neuro-simbólico</th>
            <td>Pontuação combinada</td>
            <td>
              {hypothesisName(result.final_hypothesis)} (
              {formatScore(scoreOf(result.final_hypothesis))})
            </td>
          </tr>
          <tr>
            <th scope="row">LLM</th>
            <td>Opinião baseada em protocolos</td>
            <td>
              {llmResult
                ? `${hypothesisName(llmResult.most_likely_hypothesis)} (não define a hipótese final)`
                : 'Não executado'}
            </td>
          </tr>
        </tbody>
      </ScrollableTable>

      <ScrollableTable label="Comparação por hipótese">
        <caption>Comparação por hipótese</caption>
        <thead>
          <tr>
            <th scope="col">Hipótese</th>
            <th scope="col">Regras simbólicas</th>
            <th scope="col" className={styles.number}>
              Probabilidade Bayesiana
            </th>
            <th scope="col" className={styles.number}>
              Pontuação neuro-simbólica
            </th>
          </tr>
        </thead>
        <tbody>
          {HYPOTHESIS_CODES.map((code) => (
            <tr key={code}>
              <th scope="row">{hypothesisName(code)}</th>
              <td>
                {symbolic.hypotheses.includes(code) ? (
                  <strong>
                    <span aria-hidden="true">✓ </span>Ativada
                  </strong>
                ) : (
                  'Não ativada'
                )}
              </td>
              <td className={styles.number}>{formatProbability(probabilityOf(code))}</td>
              <td className={styles.number}>{formatScore(scoreOf(code))}</td>
            </tr>
          ))}
        </tbody>
      </ScrollableTable>
    </section>
  )
}
