"""Conversão determinística do resultado simbólico (multi-hipótese) em top-1.

O agente simbólico pode ativar várias regras no mesmo caso, e a especificação
técnica v1.0 **não define prioridade entre elas**: apenas afirma que "mais de uma
regra pode ser ativada". Portanto, nenhuma ordem aqui expressa superioridade de
uma hipótese sobre outra. A conversão serve apenas para permitir a comparação
multiclasse com os demais agentes.

Estratégias (todas dependem somente do resultado do agente, nunca do rótulo):

``rule_order`` (principal, definida antes da avaliação)
    Escolhe a hipótese da primeira regra ativada na ordem de avaliação já existente
    em ``ALL_RULES`` (``RULE_WATER_001`` > ``RULE_THERMAL_001`` >
    ``RULE_NUTRITION_001`` > ``RULE_BIOTIC_001``, isto é, H1 > H2 > H3 > H4). É
    apenas um critério de desempate determinístico baseado na ordem de listagem da
    especificação. Se só a baseline foi ativada, o resultado é H0.

``reverse_rule_order`` (análise de sensibilidade)
    Mesma ideia, com a ordem invertida (H4 > H3 > H2 > H1). Existe para mostrar o
    quanto o resultado top-1 depende da convenção de desempate adotada.

Limitação: com várias regras ativadas, o top-1 descarta as demais hipóteses e a
escolha é arbitrária. Por isso a avaliação multirrótulo (``metrics.py``) é a forma
principal de avaliar o agente simbólico, e o top-1 é apenas um instrumento de
comparação.
"""

from typing import Final

from app.agents.symbolic.rules import ALL_RULES
from app.models.agent import AgentResult, HypothesisCode

RULE_ORDER: Final = "rule_order"
REVERSE_RULE_ORDER: Final = "reverse_rule_order"
STRATEGIES: Final[tuple[str, ...]] = (RULE_ORDER, REVERSE_RULE_ORDER)
DEFAULT_STRATEGY: Final = RULE_ORDER

_RULE_POSITION: Final[dict[str, int]] = {
    rule.rule_id: position for position, rule in enumerate(ALL_RULES)
}


def symbolic_top1(
    result: AgentResult, strategy: str = DEFAULT_STRATEGY
) -> HypothesisCode:
    """Converte um ``AgentResult`` em uma única hipótese, de forma determinística.

    Raises:
        ValueError: se a estratégia for desconhecida ou o resultado não tiver
            nenhuma evidência.
    """
    if strategy not in STRATEGIES:
        raise ValueError(f"Estratégia desconhecida: {strategy!r}; use {STRATEGIES}")
    if not result.evidences:
        raise ValueError("O resultado simbólico não contém evidências.")

    stress = [e for e in result.evidences if e.hypothesis != "H0"]
    if not stress:
        return "H0"

    def position(evidence_rule_id: str) -> int:
        return _RULE_POSITION[evidence_rule_id]

    if strategy == RULE_ORDER:
        chosen = min(stress, key=lambda e: position(e.rule_id))
    else:
        chosen = max(stress, key=lambda e: position(e.rule_id))
    return chosen.hypothesis

