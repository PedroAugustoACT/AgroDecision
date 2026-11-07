import type { RequestState } from '../../hooks/useSingleRequest'
import type { ReportAnalysisResult, RuleStatus } from '../../types/api'
import { fieldLabel, formatScore } from '../../utils/format'
import { AGREEMENT_INFO, hypothesisName } from '../../utils/hypotheses'
import styles from './ReportPanel.module.css'

const RULE_STATUS_LABELS: Record<RuleStatus, string> = {
  fired: 'Ativada',
  not_fired: 'Não ativada',
  undetermined: 'Indeterminada',
}

interface ReportAnalysisProps {
  state: RequestState
  result: ReportAnalysisResult | null
  isLocked: boolean
  onRun: () => void
}

/** Agente neuro-simbólico sobre o relato: fatos do LLM, regras e rede em cadeia. */
export function ReportAnalysis({ state, result, isLocked, onRun }: ReportAnalysisProps) {
  const isLoading = state.status === 'loading'

  return (
    <section className={styles.panel} aria-labelledby="titulo-preliminar">
      <h2 id="titulo-preliminar">Análise neuro-simbólica preliminar</h2>
      <p className={styles.hint}>
        O modelo de linguagem extrai os fatos do relato; as regras e a rede Bayesiana raciocinam
        sobre eles, mesmo com dados ausentes. Não substitui a análise do caso confirmado.
      </p>
      <button
        type="button"
        className="button"
        aria-disabled={isLoading || isLocked}
        onClick={onRun}
      >
        {isLoading ? 'Analisando o relato…' : 'Analisar o relato agora'}
      </button>

      <p role="status" className={styles.status}>
        {isLoading && 'Analisando o relato. Isso pode levar até um minuto…'}
        {!isLoading && result && 'Análise preliminar concluída.'}
      </p>
      <div role="alert">
        {state.status === 'error' && (
          <div className={styles.failure}>
            <h3>
              <span aria-hidden="true">⚠ </span>
              Não foi possível analisar o relato
            </h3>
            <p>{state.error.message}</p>
          </div>
        )}
      </div>

      {result && (
        <>
          {result.tied_top ? (
            <p>
              <strong>Hipótese mais pontuada até aqui:</strong> nenhuma. O relato não traz fatos
              suficientes para distinguir as hipóteses.
            </p>
          ) : (
            <p>
              <strong>Hipótese mais pontuada até aqui:</strong>{' '}
              {hypothesisName(result.most_likely_hypothesis)} (
              {formatScore(result.hypotheses[0].score)})
            </p>
          )}
          <p>
            <strong>Relação entre regras e rede:</strong>{' '}
            {result.agreement
              ? AGREEMENT_INFO[result.agreement].label
              : 'não avaliada, pois nenhuma regra pôde ser decidida'}
            {result.agreement && !result.complete && ' (provisória)'}
          </p>
          <table className={styles.rules}>
            <caption>Situação das regras com os fatos disponíveis</caption>
            <thead>
              <tr>
                <th scope="col">Regra</th>
                <th scope="col">Situação</th>
                <th scope="col">Dados que faltam</th>
              </tr>
            </thead>
            <tbody>
              {result.rule_assessments.map((rule) => (
                <tr key={rule.rule_id}>
                  <th scope="row">{rule.rule_id}</th>
                  <td>{RULE_STATUS_LABELS[rule.status]}</td>
                  <td>{rule.missing_fields.map(fieldLabel).join(', ') || 'Nenhum'}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {result.decisive_fields.length > 0 && (
            <p>
              <strong>Para decidir as regras em aberto, informe:</strong>{' '}
              {result.decisive_fields.map(fieldLabel).join(', ')}.
            </p>
          )}
          <p className={styles.hint}>{result.disclaimer}</p>
        </>
      )}
    </section>
  )
}
