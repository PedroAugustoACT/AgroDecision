import { Link, useNavigate } from 'react-router-dom'
import { PageHeading } from '../components/layout/PageHeading'
import { BayesianSection } from '../components/results/BayesianSection'
import { ComparisonSection } from '../components/results/ComparisonSection'
import { ExplanationSection } from '../components/results/ExplanationSection'
import { LLMAgentSection } from '../components/results/LLMAgentSection'
import { NeuroSymbolicSection } from '../components/results/NeuroSymbolicSection'
import { SymbolicSection } from '../components/results/SymbolicSection'
import { TraceabilitySection } from '../components/results/TraceabilitySection'
import { useAnalysisSession } from '../hooks/useAnalysisSession'
import styles from './ResultsPage.module.css'

export function ResultsPage() {
  const navigate = useNavigate()
  const { result, llmAgentResult, startNewAnalysis } = useAnalysisSession()

  if (!result) {
    return (
      <>
        <PageHeading documentTitle="Resultados">Nenhum resultado disponível</PageHeading>
        <p>
          Ainda não há uma análise concluída nesta sessão.{' '}
          <Link to="/analise">Preencher o formulário de análise</Link>
        </p>
      </>
    )
  }

  function handleNewAnalysis() {
    startNewAnalysis()
    navigate('/analise')
  }

  return (
    <>
      <PageHeading documentTitle={`Resultado do caso ${result.case_id}`}>
        Resultado da análise
      </PageHeading>
      <p className={styles.caseLine}>
        Análise concluída para o caso <strong>{result.case_id}</strong> ({result.crop}).
      </p>

      <div role="note" aria-label="Aviso experimental" className={styles.disclaimer}>
        <p>
          <strong>Aviso experimental:</strong> {result.disclaimer}
        </p>
      </div>

      <div className={styles.sections}>
        <NeuroSymbolicSection result={result} />
        <SymbolicSection result={result.symbolic_result} />
        <BayesianSection result={result.bayesian_result} />
        <LLMAgentSection />
        <ComparisonSection result={result} llmResult={llmAgentResult} />
        <TraceabilitySection result={result} />
        <ExplanationSection result={result} />
      </div>

      <div className={styles.actions}>
        <Link className="button" to="/analise">
          Voltar ao formulário
        </Link>
        <button type="button" className="button button-primary" onClick={handleNewAnalysis}>
          Iniciar nova análise
        </button>
      </div>
    </>
  )
}
