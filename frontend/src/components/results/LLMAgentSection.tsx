import { useAnalysisSession } from '../../hooks/useAnalysisSession'
import { useSingleRequest } from '../../hooks/useSingleRequest'
import { analyzeWithLlmAgent, ApiError } from '../../services/api'
import { hypothesisName } from '../../utils/hypotheses'
import styles from './Results.module.css'

/** Quarto agente. Depende do Ollama, então roda por ação do usuário, sem travar a análise. */
export function LLMAgentSection() {
  const { submittedCase, llmAgentResult, setLlmAgentResult } = useAnalysisSession()
  const { state, submit } = useSingleRequest(analyzeWithLlmAgent)
  const isLoading = state.status === 'loading'

  async function handleRun() {
    if (isLoading || !submittedCase) return
    const outcome = await submit(submittedCase)
    if (outcome === null || outcome instanceof ApiError) return
    setLlmAgentResult(outcome)
  }

  return (
    <section aria-labelledby="secao-llm">
      <h2 id="secao-llm">Resultado do agente LLM</h2>
      <p className={styles.sectionIntro}>
        Um modelo de linguagem executado neste computador compara o caso com protocolos sintéticos e
        justifica sua conclusão. É uma opinião ao lado das demais: não define a hipótese final.
      </p>

      {!llmAgentResult && submittedCase && (
        <button type="button" className="button" aria-disabled={isLoading} onClick={handleRun}>
          {isLoading ? 'Executando agente LLM…' : 'Executar agente LLM'}
        </button>
      )}
      {!llmAgentResult && !submittedCase && (
        <p>O agente LLM fica disponível logo após enviar um caso pelo formulário.</p>
      )}

      <p role="status" className={styles.explanationStatus}>
        {isLoading && 'Executando o agente LLM. Isso pode levar até dois minutos…'}
        {llmAgentResult && 'Agente LLM concluído.'}
      </p>
      <div role="alert">
        {state.status === 'error' && (
          <div className={styles.explanationFailure}>
            <h3>
              <span aria-hidden="true">⚠ </span>
              Agente LLM indisponível
            </h3>
            <p>{state.error.message}</p>
            <p>Os resultados dos demais agentes continuam válidos e disponíveis.</p>
          </div>
        )}
      </div>

      {llmAgentResult && (
        <>
          <p>
            <strong>Hipótese apontada:</strong>{' '}
            {hypothesisName(llmAgentResult.most_likely_hypothesis)}
          </p>
          <ul className={styles.hypothesisList}>
            {llmAgentResult.assessments.map((assessment) => (
              <li key={assessment.hypothesis} className={styles.card}>
                <h3>{hypothesisName(assessment.hypothesis)}</h3>
                <p>{assessment.justification}</p>
                <p className={styles.explanationSource}>
                  Protocolo {assessment.citation.protocol_id}, critério{' '}
                  {assessment.citation.criterion_id}: “{assessment.citation.criterion_text}”
                </p>
              </li>
            ))}
          </ul>
          <p className={styles.explanationSource}>
            Modelo {llmAgentResult.model}, protocolos versão {llmAgentResult.protocols_version}.{' '}
            {llmAgentResult.disclaimer}
          </p>
        </>
      )}
    </section>
  )
}
