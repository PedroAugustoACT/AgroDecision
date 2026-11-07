import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'

const tokens = readFileSync('src/styles/tokens.css', 'utf-8')

function tokenColor(name: string): string {
  const match = tokens.match(new RegExp(`--color-${name}:\\s*(#[0-9a-f]{6})`))
  if (!match) throw new Error(`Token de cor não encontrado: ${name}`)
  return match[1]
}

function relativeLuminance(hex: string): number {
  const [r, g, b] = [1, 3, 5]
    .map((start) => parseInt(hex.slice(start, start + 2), 16) / 255)
    .map((channel) =>
      channel <= 0.04045 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4,
    )
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}

function contrast(foreground: string, background: string): number {
  const [lighter, darker] = [
    relativeLuminance(tokenColor(foreground)),
    relativeLuminance(tokenColor(background)),
  ].sort((a, b) => b - a)
  return (lighter + 0.05) / (darker + 0.05)
}

describe('Contraste dos tokens de cor', () => {
  it.each([
    ['ink', 'paper'],
    ['ink', 'surface'],
    ['ink-muted', 'paper'],
    ['ink-muted', 'surface'],
    ['link', 'paper'],
    ['link', 'surface'],
    ['green', 'surface'],
    ['on-green', 'green'],
    ['tomato', 'surface'],
    ['tomato', 'paper'],
    ['error', 'surface'],
    ['error', 'paper'],
    ['error', 'error-surface'],
    ['ink', 'error-surface'],
    ['warning-ink', 'warning-surface'],
    ['warning-ink', 'surface'],
  ])('texto %s sobre %s atinge 4,5:1', (foreground, background) => {
    expect(contrast(foreground, background)).toBeGreaterThanOrEqual(4.5)
  })

  it.each([
    ['control-border', 'surface'],
    ['control-border', 'paper'],
    ['green', 'track'],
    ['focus', 'paper'],
    ['focus', 'surface'],
    ['warning-border', 'warning-surface'],
  ])('componente %s sobre %s atinge 3:1', (foreground, background) => {
    expect(contrast(foreground, background)).toBeGreaterThanOrEqual(3)
  })
})
