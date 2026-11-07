import type { AgentResult } from '../../types/api'
import { fieldLabel, formatObservedValue } from '../../utils/format'
import { hypothesisName } from '../../utils/hypotheses'
import styles from './Results.module.css'

export function SymbolicSection({ result }: { result: AgentResult }) {
  return (
    <section aria-labelledby="secao-simbolico">
      <h2 id="secao-simbolico">Resultado simbólico</h2>
      <p className={styles.sectionIntro}>
        Saída multirrótulo: cada regra ativada aponta uma hipótese, e várias podem ser ativadas ao
        mesmo tempo, sem ordem de preferência entre elas.
      </p>

      {result.hypotheses.length === 0 ? (
        <p>Nenhuma regra foi ativada.</p>
      ) : (
        <ul className={styles.hypothesisList}>
          {result.hypotheses.map((hypothesis) => (
            <li key={hypothesis} className={styles.card}>
              <h3>{hypothesisName(hypothesis)}</h3>
              {result.evidences
                .filter((evidence) => evidence.hypothesis === hypothesis)
                .map((evidence) => (
                  <div key={evidence.rule_id} className={styles.evidence}>
                    <p>
                      <span className={styles.factLabel}>Regra ativada: </span>
                      <code className={styles.ruleId}>{evidence.rule_id}</code>
                    </p>
                    <p>{evidence.description}</p>
                    <p className={styles.factLabel}>Valores observados</p>
                    <dl className={styles.facts}>
                      {Object.entries(evidence.observed_values).map(([key, value]) => (
                        <div key={key}>
                          <dt>{fieldLabel(key)}</dt>
                          <dd>{formatObservedValue(key, value)}</dd>
                        </div>
                      ))}
                    </dl>
                  </div>
                ))}
            </li>
          ))}
        </ul>
      )}

      {result.hypotheses.includes('H0') && (
        <p className={styles.callout}>
          H0 indica apenas que as regras não detectaram evidências. Não afirma que a planta esteja
          saudável.
        </p>
      )}
    </section>
  )
}
