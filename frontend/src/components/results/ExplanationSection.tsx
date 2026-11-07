import { useEffect, useRef, useState } from 'react'
import { useAnalysisSession } from '../../hooks/useAnalysisSession'
import { useSingleRequest } from '../../hooks/useSingleRequest'
import { ApiError, explainResult } from '../../services/api'
import type { AgriculturalAnalysisResponse } from '../../types/api'
import styles from './Results.module.css'

/** A explicação só é pedida por ação do usuário e complementa os blocos estruturados. */
export function ExplanationSection({ result }: { result: AgriculturalAnalysisResponse }) {
  const { explanation, setExplanation } = useAnalysisSession()
  const { state, submit } = useSingleRequest(explainResult)
  const [focusRequest, setFocusRequest] = useState(0)
  const textRef = useRef<HTMLDivElement>(null)
  const isLoading = state.status === 'loading'

  useEffect(() => {
    // O botão sai da tela com a explicação: o foco acompanha o conteúdo novo.
    if (focusRequest > 0) textRef.current?.focus()
  }, [focusRequest])

  async function handleGenerate() {
    if (isLoading) return
    const outcome = await submit(result)
    if (outcome === null || outcome instanceof ApiError) return
    setExplanation(outcome)
    setFocusRequest((request) => request + 1)
  }

  return (
    <section aria-labelledby="secao-explicacao">
      <h2 id="secao-explicacao">Explicação em linguagem natural</h2>
      <p className={styles.sectionIntro}>
        Texto opcional, escrito por um modelo de linguagem executado neste computador a partir dos
        resultados acima. Ele não altera hipóteses, probabilidades nem pontuações.
      </p>

      {!explanation && (
        <button
          type="button"
          className="button"
          aria-disabled={isLoading}
          onClick={handleGenerate}
        >
          {isLoading ? 'Gerando explicação…' : 'Gerar explicação'}
        </button>
      )}

      <p role="status" className={styles.explanationStatus}>
        {isLoading && 'Gerando a explicação. Isso pode levar até dois minutos…'}
        {explanation && 'Explicação gerada.'}
      </p>
      <div role="alert">
        {state.status === 'error' && (
          <div className={styles.explanationFailure}>
            <h3>
              <span aria-hidden="true">⚠ </span>
              Não foi possível gerar a explicação
            </h3>
            <p>{state.error.message}</p>
            <p>Os resultados dos agentes acima continuam válidos e disponíveis.</p>
          </div>
        )}
      </div>

      {explanation && (
        <div
          ref={textRef}
          tabIndex={-1}
          role="group"
          aria-label="Texto da explicação"
          className={styles.explanation}
        >
          {explanation.explanation.split('\n\n').map((paragraph) => (
            <p key={paragraph}>{paragraph}</p>
          ))}
          <p className={styles.explanationSource}>
            Gerado pelo modelo local {explanation.model}. Em caso de diferença, prevalecem os
            resultados estruturados acima.
          </p>
        </div>
      )}
    </section>
  )
}
