import type { ReactNode } from 'react'
import styles from './Results.module.css'

/** Tabela com rolagem própria em telas estreitas, operável pelo teclado. */
export function ScrollableTable({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className={styles.tableScroll} role="region" aria-label={label} tabIndex={0}>
      <table className={styles.table}>{children}</table>
    </div>
  )
}
