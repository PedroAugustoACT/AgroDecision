import type { ObservedValue } from '../types/api'

const LOCALE = 'pt-BR'

const percentFormat = new Intl.NumberFormat(LOCALE, {
  style: 'percent',
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
})

const scoreFormat = new Intl.NumberFormat(LOCALE, {
  minimumFractionDigits: 3,
  maximumFractionDigits: 3,
})

const weightFormat = new Intl.NumberFormat(LOCALE, {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
})

const MIN_VISIBLE_PROBABILITY = 0.0001
const MIN_VISIBLE_SCORE = 0.001

/** Probabilidades muito baixas não são arredondadas para um zero enganoso. */
export function formatProbability(value: number): string {
  if (value > 0 && value < MIN_VISIBLE_PROBABILITY) {
    return `< ${percentFormat.format(MIN_VISIBLE_PROBABILITY)}`
  }
  return percentFormat.format(value)
}

/** Pontuações ficam em decimal, e não em %, para não sugerir probabilidade calibrada. */
export function formatScore(value: number): string {
  if (value > 0 && value < MIN_VISIBLE_SCORE) {
    return `< ${scoreFormat.format(MIN_VISIBLE_SCORE)}`
  }
  return scoreFormat.format(value)
}

export function formatWeight(value: number): string {
  return weightFormat.format(value)
}

export function formatBoolean(value: boolean): string {
  return value ? 'Sim' : 'Não'
}

const FIELD_LABELS: Record<string, string> = {
  soil_moisture: 'Umidade do solo',
  temperature: 'Temperatura',
  days_since_last_irrigation: 'Dias desde a última irrigação',
  nutritional_indicator: 'Indicador nutricional',
  insects_observed: 'Insetos observados',
  spots_observed: 'Manchas observadas',
  irrigation_interval: 'Intervalo de irrigação',
  biotic_indicators: 'Indicadores bióticos',
}

export function fieldLabel(key: string): string {
  return FIELD_LABELS[key] ?? key
}

export function formatObservedValue(key: string, value: ObservedValue): string {
  if (typeof value === 'boolean') return formatBoolean(value)
  if (typeof value === 'string') return value
  const number = value.toLocaleString(LOCALE)
  if (key === 'soil_moisture') return `${number}%`
  if (key === 'temperature') return `${number} °C`
  if (key === 'days_since_last_irrigation') return value === 1 ? '1 dia' : `${number} dias`
  return number
}
