import { describe, expect, it } from 'vitest'
import { extractionResponse } from '../test/llmFixtures'
import {
  applyExtraction,
  isPendingOrigin,
  summarizeExtraction,
  validateObservations,
} from './extraction'
import { EMPTY_FORM, validateReport } from './validation'

describe('applyExtraction', () => {
  it('converte valores para o formato do formulário', () => {
    const { values, origins } = applyExtraction(
      EMPTY_FORM,
      {},
      extractionResponse({
        soil_moisture: 27.5,
        days_since_last_irrigation: 0,
        spots_observed: true,
      }),
    )

    expect(values.soil_moisture).toBe('27,5')
    expect(values.days_since_last_irrigation).toBe('0')
    expect(values.spots_observed).toBe(true)
    expect(origins.soil_moisture).toEqual({
      kind: 'report',
      sourceText: 'trecho de soil_moisture',
    })
  })

  it('mantém booleanos desconhecidos como pendentes', () => {
    const { values, origins } = applyExtraction(EMPTY_FORM, {}, extractionResponse())

    expect(origins.insects_observed).toEqual({ kind: 'not_reported' })
    expect(validateObservations(origins)).toHaveProperty('insects_observed')
    expect(values.insects_observed).toBe(false)
  })

  it('uma nova extração substitui o que veio do relato, não o que foi corrigido', () => {
    const first = applyExtraction(
      EMPTY_FORM,
      {},
      extractionResponse({ soil_moisture: 30, temperature: 25 }),
    )
    const edited = {
      values: { ...first.values, temperature: '28' },
      origins: { ...first.origins, temperature: { kind: 'manual' as const } },
    }

    const second = applyExtraction(
      edited.values,
      edited.origins,
      extractionResponse({ temperature: 40 }),
    )

    expect(second.values.soil_moisture).toBe('')
    expect(second.origins.soil_moisture).toEqual({ kind: 'not_reported' })
    expect(second.values.temperature).toBe('28')
    expect(second.origins.temperature).toEqual({ kind: 'manual' })
  })

  it('considera manual a observação marcada antes da extração', () => {
    const { values, origins } = applyExtraction(
      { ...EMPTY_FORM, insects_observed: true },
      {},
      extractionResponse(),
    )

    expect(values.insects_observed).toBe(true)
    expect(origins.insects_observed).toEqual({ kind: 'manual' })
  })

  it('não troca um identificador já informado', () => {
    const { values } = applyExtraction(
      { ...EMPTY_FORM, case_id: 'MEU' },
      {},
      extractionResponse(),
    )

    expect(values.case_id).toBe('MEU')
  })
})

describe('Estados da extração', () => {
  it('identifica origens pendentes', () => {
    expect(isPendingOrigin({ kind: 'not_reported' })).toBe(true)
    expect(isPendingOrigin({ kind: 'needs_confirmation', sourceText: null, note: null })).toBe(true)
    expect(isPendingOrigin({ kind: 'manual' })).toBe(false)
    expect(isPendingOrigin({ kind: 'report', sourceText: 'x' })).toBe(false)
    expect(isPendingOrigin(undefined)).toBe(false)
  })

  it('sem relato, as observações continuam opcionais', () => {
    expect(validateObservations({})).toEqual({})
  })

  it('resume a contagem dos campos', () => {
    const { origins } = applyExtraction(
      EMPTY_FORM,
      {},
      extractionResponse({ soil_moisture: 30, temperature: 25 }),
    )

    expect(summarizeExtraction(origins)).toBe(
      'Extração concluída: 2 de 6 campos identificados no relato, 4 pendentes. Revise todos os campos antes de analisar.',
    )
  })
})

describe('validateReport', () => {
  it.each([
    ['', /Descreva/],
    ['   ', /Descreva/],
    ['x'.repeat(2001), /no máximo 2000/],
  ])('recusa relato inválido', (text, message) => {
    expect(validateReport(text)).toMatch(message)
  })

  it('aceita o limite, sem contar os espaços das pontas', () => {
    expect(validateReport(`  ${'x'.repeat(2000)}  `)).toBeUndefined()
  })
})
