import type { AgriculturalAnalysisResponse } from '../../types/api'
import { formatProbability, formatScore, formatWeight } from '../../utils/format'
import { AGREEMENT_INFO, hypothesisName } from '../../utils/hypotheses'
import { ScrollableTable } from './ScrollableTable'
import styles from './Results.module.css'

export function NeuroSymbolicSection({ result }: { result: AgriculturalAnalysisResponse }) {
  const integrated = result.neurosymbolic_result
  const finalScore = integrated.hypotheses.find(
    (item) => item.hypothesis === result.final_hypothesis,
  )
  const agreement = AGREEMENT_INFO[result.agreement]
  const weight = integrated.symbolic_weight_applied

  return (
    <section aria-labelledby="secao-neuro">
      <h2 id="secao-neuro">Resultado neuro-simbólico</h2>
      <p className={styles.sectionIntro}>
        Combina a distribuição Bayesiana com o suporte das regras simbólicas. A pontuação serve
        para comparar as hipóteses deste caso: não é uma probabilidade calibrada nem uma medida de
        certeza agronômica.
      </p>

      <div className={styles.verdict}>
        <p className={styles.verdictLabel}>Hipótese final</p>
        <p className={styles.verdictValue}>{hypothesisName(result.final_hypothesis)}</p>
        <dl className={styles.verdictFacts}>
          <div>
            <dt>Pontuação</dt>
            <dd>{finalScore ? formatScore(finalScore.score) : 'Não informada'}</dd>
          </div>
          <div>
            <dt>Simbólico × Bayesiano</dt>
            <dd>
              <span aria-hidden="true">{agreement.symbol} </span>
              {agreement.label}
            </dd>
          </div>
          <div>
            <dt>Peso simbólico aplicado</dt>
            <dd>{formatWeight(weight)}</dd>
          </div>
        </dl>
      </div>

      {integrated.final_close_hypotheses.length > 1 && (
        <p className={styles.callout}>
          <strong>Pontuações próximas:</strong> {integrated.final_close_hypotheses.join(', ')}. A
          diferença entre essas hipóteses é pequena, portanto a decisão é ambígua.
        </p>
      )}

      <h3>Explicação do agente</h3>
      <p>{integrated.explanation}</p>

      <details className={styles.details}>
        <summary>Composição das pontuações</summary>
        <p>
          Pontuação = {formatWeight(1 - weight)} × probabilidade Bayesiana + {formatWeight(weight)}{' '}
          × suporte simbólico.
        </p>
        <ScrollableTable label="Composição das pontuações por hipótese">
          <caption>Composição da pontuação de cada hipótese, da maior para a menor</caption>
          <thead>
            <tr>
              <th scope="col">Hipótese</th>
              <th scope="col">Pontuação</th>
              <th scope="col">Probabilidade Bayesiana</th>
              <th scope="col">Suporte simbólico</th>
              <th scope="col">Regras de suporte</th>
            </tr>
          </thead>
          <tbody>
            {integrated.hypotheses.map((item) => (
              <tr key={item.hypothesis}>
                <th scope="row">{hypothesisName(item.hypothesis)}</th>
                <td className={styles.number}>{formatScore(item.score)}</td>
                <td className={styles.number}>{formatProbability(item.bayesian_probability)}</td>
                <td className={styles.number}>{formatScore(item.symbolic_support)}</td>
                <td>
                  {item.supporting_rules.length > 0 ? (
                    item.supporting_rules.map((rule) => (
                      <code key={rule} className={styles.ruleId}>
                        {rule}
                      </code>
                    ))
                  ) : (
                    'Nenhuma'
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </ScrollableTable>
      </details>
    </section>
  )
}
