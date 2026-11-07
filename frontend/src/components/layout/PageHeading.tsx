import { useEffect, useRef } from 'react'
import type { ReactNode } from 'react'
import { useLocation } from 'react-router-dom'

interface PageHeadingProps {
  children: ReactNode
  /** Título da aba do navegador, sem o nome do sistema. */
  documentTitle: string
}

/**
 * Título da página. Em cada navegação interna recebe o foco, para que leitores
 * de tela anunciem a nova página; a carga inicial mantém o foco padrão.
 */
export function PageHeading({ children, documentTitle }: PageHeadingProps) {
  const headingRef = useRef<HTMLHeadingElement>(null)
  const { key } = useLocation()
  const isInitialLoad = useRef(key === 'default')

  useEffect(() => {
    document.title = `${documentTitle} | AgroDecision`
  }, [documentTitle])

  useEffect(() => {
    if (!isInitialLoad.current) headingRef.current?.focus()
  }, [])

  return (
    <h1 ref={headingRef} tabIndex={-1}>
      {children}
    </h1>
  )
}
