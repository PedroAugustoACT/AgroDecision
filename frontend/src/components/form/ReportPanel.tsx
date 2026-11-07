import type { Ref } from 'react'
import type { RequestState } from '../../hooks/useSingleRequest'
import { MAX_REPORT_LENGTH } from '../../utils/validation'
import styles from './ReportPanel.module.css'

const REPORT_ID = 'campo-relato'
const HINT_ID = `${REPORT_ID}-dica`
const COUNT_ID = `${REPORT_ID}-contagem`
const ERROR_ID = `${REPORT_ID}-erro`

interface ReportPanelProps {
  text: string
  error?: string
  state: RequestState
  isLocked: boolean
  summary: string
  textareaRef: Ref<HTMLTextAreaElement>
  onTextChange: (text: string) => void
  onExtract: () => void
}

/** Relato textual que preenche o formulário abaixo; nunca dispara a análise. */
export function ReportPanel({
  text,
  error,
  state,
  isLocked,
  summary,
  textareaRef,
  onTextChange,
  onExtract,
}: ReportPanelProps) {
  const isExtracting = state.status === 'loading'
  const isBusy = isExtracting || isLocked
  const describedBy = [HINT_ID, COUNT_ID, ...(error ? [ERROR_ID] : [])].join(' ')

  return (
    <section className={styles.panel} aria-labelledby="titulo-relato">
      <h2 id="titulo-relato">Relato das observações</h2>
      <label htmlFor={REPORT_ID}>Descreva o que observou no cultivo</label>
      <p id={HINT_ID} className={styles.hint}>
        Um modelo de linguagem executado neste computador identifica os dados citados e preenche o
        formulário abaixo. Nada é analisado até você revisar e confirmar. Exemplo: “O solo está com
        25% de umidade e faz quatro dias que não irrigo”.
      </p>
      <textarea
        ref={textareaRef}
        id={REPORT_ID}
        name="relato"
        rows={5}
        value={text}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy}
        onChange={(event) => onTextChange(event.target.value)}
      />
      <p id={COUNT_ID} className={styles.hint}>
        {text.trim().length} de {MAX_REPORT_LENGTH} caracteres
      </p>
      {error && (
        <p id={ERROR_ID} className={styles.error}>
          <span aria-hidden="true">⚠ </span>
          Erro: {error}
        </p>
      )}

      {/* aria-disabled mantém o foco no botão durante a extração. */}
      <button
        type="button"
        className="button"
        aria-disabled={isBusy}
        onClick={onExtract}
      >
        {isExtracting ? 'Extraindo…' : 'Extrair dados do relato'}
      </button>

      <p role="status" className={styles.status}>
        {isExtracting ? 'Extraindo os dados do relato. Isso pode levar até um minuto…' : summary}
      </p>
      <div role="alert">
        {state.status === 'error' && (
          <div className={styles.failure}>
            <h3>
              <span aria-hidden="true">⚠ </span>
              Não foi possível extrair os dados
            </h3>
            <p>{state.error.message}</p>
            <p>Você pode continuar preenchendo o formulário manualmente.</p>
          </div>
        )}
      </div>
    </section>
  )
}
