import { Link } from 'react-router-dom'
import { PageHeading } from '../components/layout/PageHeading'
import styles from './HomePage.module.css'

const AGENTS = [
  {
    name: 'Simbólico',
    description:
      'Aplica regras explícitas sobre os atributos observados e mostra quais regras foram ativadas e por quê.',
  },
  {
    name: 'Bayesiano',
    description:
      'Calcula uma probabilidade para cada uma das cinco hipóteses, usando uma rede Bayesiana treinada com dados sintéticos.',
  },
  {
    name: 'Neuro-simbólico',
    description:
      'Combina a distribuição Bayesiana com o suporte das regras simbólicas em uma pontuação por hipótese.',
  },
]

export function HomePage() {
  return (
    <>
      <div className={styles.hero}>
        <PageHeading documentTitle="Início">AgroDecision</PageHeading>
        <p className={styles.lead}>
          Ferramenta experimental que auxilia na interpretação de condições observadas no cultivo de
          tomateiro, comparando três formas de análise sobre o mesmo caso.
        </p>
        <Link className="button button-primary" to="/analise">
          Iniciar nova análise
        </Link>
      </div>

      <section aria-labelledby="agentes" className={styles.section}>
        <h2 id="agentes">Três agentes, um mesmo caso</h2>
        <ol className={styles.agents}>
          {AGENTS.map((agent) => (
            <li key={agent.name}>
              <h3>{agent.name}</h3>
              <p>{agent.description}</p>
            </li>
          ))}
        </ol>
      </section>

      <section aria-labelledby="limites" className={styles.section}>
        <h2 id="limites">Protótipo experimental</h2>
        <p className={styles.limits}>
          Os dados, as regras e os pesos são sintéticos e não foram validados agronomicamente. Os
          resultados não são diagnósticos nem recomendações e não substituem a avaliação técnica
          agronômica.
        </p>
      </section>
    </>
  )
}
