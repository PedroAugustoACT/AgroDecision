import { render, screen } from '@testing-library/react'
import type { UserEvent } from '@testing-library/user-event'
import axe from 'axe-core'
import { MemoryRouter } from 'react-router-dom'
import { expect, vi } from 'vitest'
import App from '../App'
import { AnalysisProvider } from '../context/AnalysisProvider'
import type { AgriculturalAnalysisResponse, AgriculturalCase } from '../types/api'
import analysisFixture from './fixtures/analysisResponse.json'
import baselineFixture from './fixtures/baselineResponse.json'

// Respostas reais de POST /cases/analyze, capturadas do backend.
export const analysisResponse = analysisFixture as unknown as AgriculturalAnalysisResponse
export const baselineResponse = baselineFixture as unknown as AgriculturalAnalysisResponse

export function renderApp(
  route = '/',
  initialResult: AgriculturalAnalysisResponse | null = null,
  initialCase: AgriculturalCase | null = null,
) {
  return render(
    <MemoryRouter initialEntries={[route]}>
      <AnalysisProvider initialResult={initialResult} initialCase={initialCase}>
        <App />
      </AnalysisProvider>
    </MemoryRouter>,
  )
}

export function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

/** Substitui o `fetch` global: nenhum teste depende de um backend real. */
export function mockFetch(implementation: () => Promise<Response>) {
  const fetchMock = vi.fn(implementation)
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

/** Abre o modo de relato e pede a extração. */
export async function extractReport(user: UserEvent) {
  await user.click(screen.getByRole('radio', { name: /relato textual/ }))
  await user.type(screen.getByLabelText(/Descreva o que observou/), 'Solo seco.')
  await user.click(screen.getByRole('button', { name: 'Extrair dados do relato' }))
}

export async function fillValidCase(user: UserEvent) {
  await user.type(screen.getByLabelText('Identificador do caso'), 'CASE-001')
  await user.type(screen.getByLabelText('Umidade do solo (%)'), '20')
  await user.type(screen.getByLabelText('Temperatura (°C)'), '38')
  await user.type(screen.getByLabelText('Dias desde a última irrigação'), '6')
  await user.selectOptions(screen.getByLabelText('Indicador nutricional'), 'normal')
}

/** Os blocos estruturados e o aviso literal da API, com a resposta `analysisResponse`. */
export function expectAllResultBlocks() {
  for (const name of [
    'Resultado neuro-simbólico',
    'Resultado simbólico',
    'Resultado Bayesiano',
    'Comparação entre agentes',
    'Rastreabilidade',
  ]) {
    expect(screen.getByRole('heading', { level: 2, name })).toBeInTheDocument()
  }
  expect(screen.getByRole('note', { name: 'Aviso experimental' })).toHaveTextContent(
    analysisResponse.disclaimer,
  )
}

/** O jsdom não calcula layout: o contraste é verificado em styles/contrast.test.ts. */
export async function expectNoAxeViolations(container: Element) {
  const results = await axe.run(container, { rules: { 'color-contrast': { enabled: false } } })
  const summary = results.violations.map(
    (violation) => `${violation.id}: ${violation.nodes.map((node) => node.html).join(' | ')}`,
  )
  expect(summary).toEqual([])
}
