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
      'Combina a distribuição Bayesiana com o suporte das regras. A partir de um relato, o modelo de linguagem extrai os fatos e as regras e a rede raciocinam sobre eles.',
  },
  {
    name: 'LLM',
    description:
      'Compara o caso com protocolos sintéticos e justifica sua conclusão citando os critérios. É uma opinião ao lado das demais e não define a hipótese final.',
  },
]

const LLM_FEATURES = [
  {
    name: 'Preenchimento por relato',
    description:
      'Identifica os dados citados em um texto livre e preenche o formulário. Você revisa e confirma tudo antes da análise.',
  },
  {
    name: 'Explicação dos resultados',
    description:
      'Descreve em linguagem natural os resultados já calculados pelos agentes, sob demanda, ao final da tela de resultados.',
  },
]

export function HomePage() {
  return (
    <>
      <div className={styles.hero}>
        <PageHeading documentTitle="Início">AgroDecision</PageHeading>
        <p className={styles.lead}>
          Ferramenta experimental que auxilia na interpretação de condições observadas no cultivo de
          tomateiro, comparando quatro formas de análise sobre o mesmo caso.
        </p>
        <Link className="button button-primary" to="/analise">
          Iniciar nova análise
        </Link>
      </div>

      <section aria-labelledby="agentes" className={styles.section}>
        <h2 id="agentes">Quatro agentes, um mesmo caso</h2>
        <ol className={styles.agents}>
          {AGENTS.map((agent) => (
            <li key={agent.name}>
              <h3>{agent.name}</h3>
              <p>{agent.description}</p>
            </li>
          ))}
        </ol>
      </section>

      <section aria-labelledby="assistente" className={styles.section}>
        <h2 id="assistente">Linguagem natural, com um modelo local</h2>
        <p className={styles.limits}>
          O modelo de linguagem é executado neste computador. Além de atuar como agente, ele ajuda
          na comunicação com o sistema, sem alterar probabilidades nem pontuações. Sem ele, a
          análise pelo formulário funciona normalmente.
        </p>
        <ul className={styles.features}>
          {LLM_FEATURES.map((feature) => (
            <li key={feature.name}>
              <h3>{feature.name}</h3>
              <p>{feature.description}</p>
            </li>
          ))}
        </ul>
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
