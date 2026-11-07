import type { AgriculturalAnalysisResponse } from '../../types/api'
import { formatBoolean } from '../../utils/format'
import styles from './Results.module.css'

export function TraceabilitySection({ result }: { result: AgriculturalAnalysisResponse }) {
  const { coordinator_version: coordinatorVersion, bayesian_training: training } =
    result.traceability
  const agents = [result.symbolic_result, result.bayesian_result, result.neurosymbolic_result]

  return (
    <section aria-labelledby="secao-rastreabilidade">
      <h2 id="secao-rastreabilidade">Rastreabilidade</h2>
      <details className={styles.details}>
        <summary>Mostrar dados para reproduzir a análise</summary>
        <dl className={styles.facts}>
          <div>
            <dt>Versão do coordenador</dt>
            <dd>{coordinatorVersion}</dd>
          </div>
          <div>
            <dt>Dataset</dt>
            <dd>{training.dataset_name}</dd>
          </div>
          <div>
            <dt>Versão do dataset</dt>
            <dd>{training.dataset_version}</dd>
          </div>
          <div>
            <dt>Seed</dt>
            <dd>{training.dataset_seed}</dd>
          </div>
          <div>
            <dt>Casos de treinamento</dt>
            <dd>{training.training_cases}</dd>
          </div>
          <div>
            <dt>Dataset sintético</dt>
            <dd>{formatBoolean(training.synthetic)}</dd>
          </div>
          {agents.map((agent) => (
            <div key={agent.agent_name}>
              <dt>Agente {agent.agent_name}</dt>
              <dd>Versão {agent.agent_version}</dd>
            </div>
          ))}
        </dl>
      </details>
    </section>
  )
}
