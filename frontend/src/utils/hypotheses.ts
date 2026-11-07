import type { AgreementStatus, HypothesisCode } from '../types/api'

export const HYPOTHESIS_LABELS: Record<HypothesisCode, string> = {
  H0: 'Sem estresse identificado',
  H1: 'Estresse hídrico',
  H2: 'Estresse térmico',
  H3: 'Possível deficiência nutricional',
  H4: 'Possível estresse biótico',
}

export function hypothesisName(code: HypothesisCode): string {
  return `${code} – ${HYPOTHESIS_LABELS[code]}`
}

// `agreement` compara somente o agente simbólico e o Bayesiano.
export const AGREEMENT_INFO: Record<
  AgreementStatus,
  { label: string; symbol: string; description: string }
> = {
  agreement: {
    label: 'Concordância',
    symbol: '=',
    description:
      'A hipótese mais provável da rede Bayesiana e as regras simbólicas apontam exatamente a mesma hipótese.',
  },
  partial_agreement: {
    label: 'Concordância parcial',
    symbol: '≈',
    description:
      'A hipótese mais provável da rede Bayesiana está entre as hipóteses simbólicas, que indicam também outras.',
  },
  divergence: {
    label: 'Divergência',
    symbol: '≠',
    description:
      'A hipótese mais provável da rede Bayesiana não está entre as hipóteses simbólicas. Nenhuma das abordagens é descartada.',
  },
}
