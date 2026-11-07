import { useRef } from 'react'
import type { MouseEvent } from 'react'
import { Link, NavLink, Outlet } from 'react-router-dom'
import styles from './Layout.module.css'

const NAV_ITEMS = [
  { to: '/', label: 'Início' },
  { to: '/analise', label: 'Análise' },
  { to: '/resultados', label: 'Resultados' },
]

export function Layout() {
  const mainRef = useRef<HTMLElement>(null)

  function skipToContent(event: MouseEvent) {
    event.preventDefault()
    mainRef.current?.focus()
  }

  return (
    <div className={styles.shell}>
      <a className={styles.skipLink} href="#conteudo" onClick={skipToContent}>
        Ir para o conteúdo principal
      </a>
      <header className={styles.header}>
        <div className={styles.headerInner}>
          <Link className={styles.brand} to="/">
            AgroDecision
          </Link>
          <p className={styles.stamp}>Protótipo experimental</p>
          <nav aria-label="Navegação principal" className={styles.nav}>
            <ul>
              {NAV_ITEMS.map((item) => (
                <li key={item.to}>
                  <NavLink to={item.to} end>
                    {item.label}
                  </NavLink>
                </li>
              ))}
            </ul>
          </nav>
        </div>
      </header>
      <main id="conteudo" ref={mainRef} tabIndex={-1} className={styles.main}>
        <Outlet />
      </main>
      <footer className={styles.footer}>
        <p>
          AgroDecision é um protótipo acadêmico baseado em dados sintéticos. Não substitui a
          avaliação técnica agronômica.
        </p>
      </footer>
    </div>
  )
}
