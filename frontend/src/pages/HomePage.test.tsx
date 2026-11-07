import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { renderApp } from '../test/helpers'

describe('Página inicial', () => {
  it('apresenta o sistema, os agentes e o caráter experimental', () => {
    renderApp('/')

    expect(screen.getByRole('heading', { level: 1, name: 'AgroDecision' })).toBeInTheDocument()
    for (const agent of ['Simbólico', 'Bayesiano', 'Neuro-simbólico', 'LLM']) {
      expect(screen.getByRole('heading', { level: 3, name: agent })).toBeInTheDocument()
    }
    expect(screen.getByRole('heading', { name: 'Protótipo experimental' })).toBeInTheDocument()
    expect(screen.getAllByText(/não substitu/i).length).toBeGreaterThan(0)
  })

  it('apresenta o LLM como agente e os recursos de linguagem natural', () => {
    renderApp('/')

    const section = screen.getByRole('region', { name: 'Linguagem natural, com um modelo local' })
    expect(section).toHaveTextContent('Além de atuar como agente')
    expect(screen.getByText(/não define a hipótese final/)).toBeVisible()
    for (const feature of ['Preenchimento por relato', 'Explicação dos resultados']) {
      expect(screen.getByRole('heading', { level: 3, name: feature })).toBeInTheDocument()
    }
    expect(
      screen.getByRole('heading', { name: 'Quatro agentes, um mesmo caso' }),
    ).toBeInTheDocument()
  })

  it('leva ao formulário e move o foco para o título da nova página', async () => {
    const user = userEvent.setup()
    renderApp('/')

    await user.click(screen.getByRole('link', { name: 'Iniciar nova análise' }))

    const heading = screen.getByRole('heading', { level: 1, name: 'Nova análise' })
    expect(heading).toHaveFocus()
    expect(document.title).toBe('Nova análise | AgroDecision')
  })

  it('não rouba o foco na carga inicial', () => {
    renderApp('/')

    expect(document.body).toHaveFocus()
  })

  it('informa quando o endereço não existe', () => {
    renderApp('/inexistente')

    expect(screen.getByRole('heading', { name: 'Página não encontrada' })).toBeInTheDocument()
  })
})
