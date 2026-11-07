import { describe, expect, it } from 'vitest'
import { EMPTY_FORM, toAgriculturalCase, validateCase } from './validation'
import type { CaseFormValues } from './validation'

const VALID: CaseFormValues = {
  case_id: 'CASE-001',
  soil_moisture: '20',
  temperature: '38',
  days_since_last_irrigation: '6',
  nutritional_indicator: 'normal',
  insects_observed: false,
  spots_observed: true,
}

describe('validateCase', () => {
  it('aceita um caso válido', () => {
    expect(validateCase(VALID)).toEqual({})
  })

  it('exige todos os campos obrigatórios', () => {
    expect(Object.keys(validateCase(EMPTY_FORM))).toEqual([
      'case_id',
      'soil_moisture',
      'temperature',
      'days_since_last_irrigation',
      'nutritional_indicator',
    ])
  })

  it('rejeita identificador só com espaços', () => {
    expect(validateCase({ ...VALID, case_id: '   ' }).case_id).toBeDefined()
  })

  it.each(['0', '100', '45,5', '45.5'])('aceita a umidade %s', (soil_moisture) => {
    expect(validateCase({ ...VALID, soil_moisture }).soil_moisture).toBeUndefined()
  })

  it.each(['-0.1', '100,1', 'abc', '1e2', '5,5,5'])('rejeita a umidade %s', (soil_moisture) => {
    expect(validateCase({ ...VALID, soil_moisture }).soil_moisture).toBeDefined()
  })

  it.each(['-10', '60', '-3,5'])('aceita a temperatura %s', (temperature) => {
    expect(validateCase({ ...VALID, temperature }).temperature).toBeUndefined()
  })

  it.each(['-10.5', '60,1', 'quente'])('rejeita a temperatura %s', (temperature) => {
    expect(validateCase({ ...VALID, temperature }).temperature).toBeDefined()
  })

  it.each(['0', '3', ' 7 '])('aceita %s dias desde a irrigação', (days) => {
    const errors = validateCase({ ...VALID, days_since_last_irrigation: days })
    expect(errors.days_since_last_irrigation).toBeUndefined()
  })

  it.each(['-1', '2,5', '1.0', 'dois', '99999999999999999'])(
    'rejeita %s dias desde a irrigação',
    (days) => {
      const errors = validateCase({ ...VALID, days_since_last_irrigation: days })
      expect(errors.days_since_last_irrigation).toBeDefined()
    },
  )
})

describe('toAgriculturalCase', () => {
  it('converte os valores e fixa a cultura, sem rótulo do dataset', () => {
    expect(
      toAgriculturalCase({ ...VALID, case_id: ' CASE-001 ', soil_moisture: '45,5' }),
    ).toStrictEqual({
      case_id: 'CASE-001',
      crop: 'tomateiro',
      soil_moisture: 45.5,
      temperature: 38,
      days_since_last_irrigation: 6,
      nutritional_indicator: 'normal',
      insects_observed: false,
      spots_observed: true,
    })
  })
})
