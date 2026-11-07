import { describe, expect, it } from 'vitest'
import { formatObservedValue, formatProbability, formatScore, formatWeight } from './format'

// Intl usa espaço rígido em alguns separadores.
const normalize = (text: string) => text.replace(/\s/g, ' ')

describe('formatProbability', () => {
  it('mostra porcentagem com duas casas', () => {
    expect(normalize(formatProbability(0.7986439))).toBe('79,86%')
    expect(normalize(formatProbability(1))).toBe('100,00%')
  })

  it('não arredonda valores muito baixos para zero', () => {
    expect(normalize(formatProbability(0.00001))).toBe('< 0,01%')
    expect(normalize(formatProbability(0))).toBe('0,00%')
  })
})

describe('formatScore', () => {
  it('mostra decimal, sem símbolo de porcentagem', () => {
    expect(formatScore(0.7090507)).toBe('0,709')
  })

  it('não arredonda valores muito baixos para zero', () => {
    expect(formatScore(0.0004)).toBe('< 0,001')
  })
})

describe('formatWeight', () => {
  it('mostra duas casas', () => {
    expect(formatWeight(0.15)).toBe('0,15')
  })
})

describe('formatObservedValue', () => {
  it('apresenta unidades e booleanos em texto', () => {
    expect(formatObservedValue('soil_moisture', 20.5)).toBe('20,5%')
    expect(formatObservedValue('temperature', 38)).toBe('38 °C')
    expect(formatObservedValue('days_since_last_irrigation', 1)).toBe('1 dia')
    expect(formatObservedValue('days_since_last_irrigation', 6)).toBe('6 dias')
    expect(formatObservedValue('insects_observed', true)).toBe('Sim')
    expect(formatObservedValue('nutritional_indicator', 'baixo')).toBe('baixo')
  })
})
