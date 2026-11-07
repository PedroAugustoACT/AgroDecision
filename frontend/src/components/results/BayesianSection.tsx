import type { BayesianResult } from '../../types/api'
import { fieldLabel, formatProbability } from '../../utils/format'
import { hypothesisName } from '../../utils/hypotheses'
import styles from './Results.module.css'

export function BayesianSection({ result }: { result: BayesianResult }) {
  const top = result.hypotheses[0]

  return (
    <section aria-labelledby="secao-bayesiano">
      <h2 id="secao-bayesiano">Resultado Bayesiano</h2>
      <p className={styles.sectionIntro}>
        Probabilidades posteriores das cinco hipóteses, da maior para a menor. Indicam o quanto o
        caso se parece com os padrões do dataset sintético; não são estimativas agronômicas reais.
      </p>

      {/* As barras repetem os valores da tabela: quem não as enxerga não perde informação. */}
      <table className={`${styles.table} ${styles.distribution}`}>
        <caption>
          Distribuição de probabilidades. Maior valor: {hypothesisName(top.hypothesis)}, com{' '}
          {formatProbability(top.probability)}.
        </caption>
        <thead>
          <tr>
            <th scope="col">Hipótese</th>
            <th scope="col" className={styles.number}>
              Probabilidade
            </th>
          </tr>
        </thead>
        <tbody>
          {result.hypotheses.map((item) => (
            <tr key={item.hypothesis}>
              <th scope="row">
                {hypothesisName(item.hypothesis)}
                <span className={styles.barTrack} aria-hidden="true">
                  <span
                    className={styles.barFill}
                    style={{ width: `${item.probability * 100}%` }}
                  />
                </span>
              </th>
              <td className={styles.number}>{formatProbability(item.probability)}</td>
            </tr>
          ))}
        </tbody>
      </table>

      <h3>Estados observados pela rede</h3>
      <dl className={styles.facts}>
        {Object.entries(result.observed_states).map(([key, value]) => (
          <div key={key}>
            <dt>{fieldLabel(key)}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
    </section>
  )
}
