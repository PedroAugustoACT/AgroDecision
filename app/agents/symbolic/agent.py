"""Agente simbólico: aplica regras explícitas a um caso agrícola."""

from app.agents.symbolic.rules import ALL_RULES, Rule
from app.models.agent import AgentResult, Evidence, HypothesisCode
from app.models.case import AgriculturalCase

AGENT_NAME = "symbolic"
AGENT_VERSION = "1.0.0"

_SCOPE_NOTICE = (
    "Resultado experimental sobre dados sintéticos; não constitui diagnóstico "
    "agronômico."
)


def build_result(case_id: str, evidences: list[Evidence], summary: str) -> AgentResult:
    """Monta o resultado; cada hipótese aparece uma vez, na ordem das evidências."""
    hypotheses: list[HypothesisCode] = []
    for evidence in evidences:
        if evidence.hypothesis not in hypotheses:
            hypotheses.append(evidence.hypothesis)
    return AgentResult(
        agent_name=AGENT_NAME,
        agent_version=AGENT_VERSION,
        case_id=case_id,
        triggered_rules=[evidence.rule_id for evidence in evidences],
        hypotheses=hypotheses,
        evidences=evidences,
        summary=summary,
    )


class SymbolicAgent:
    """Agente determinístico, sem estado, baseado em regras explícitas.

    Recebe exclusivamente um ``AgriculturalCase``. Não calcula probabilidades,
    não acessa o dataset e nunca vê o rótulo ``expected_class``.
    """

    def analyze(self, case: AgriculturalCase) -> AgentResult:
        """Avalia todas as regras e retorna as evidências das que foram ativadas.

        Raises:
            TypeError: se ``case`` não for exatamente um ``AgriculturalCase``
                (por exemplo, um ``LabeledCase``; use ``to_input_case()``).
        """
        if type(case) is not AgriculturalCase:
            raise TypeError(
                "SymbolicAgent.analyze() espera um AgriculturalCase; recebido: "
                f"{type(case).__name__}. Para casos rotulados, use to_input_case()."
            )

        evidences = [
            self._build_evidence(rule, case)
            for rule in ALL_RULES
            if rule.condition(case)
        ]
        return build_result(case.case_id, evidences, self._build_summary(evidences))

    @staticmethod
    def _build_evidence(rule: Rule, case: AgriculturalCase) -> Evidence:
        return Evidence(
            rule_id=rule.rule_id,
            hypothesis=rule.hypothesis,
            description=rule.description,
            observed_values={
                field: getattr(case, field) for field in rule.observed_fields
            },
        )

    @staticmethod
    def _build_summary(evidences: list[Evidence]) -> str:
        rules = ", ".join(evidence.rule_id for evidence in evidences)
        hypotheses = ", ".join(evidence.hypothesis for evidence in evidences)
        if hypotheses == "H0":
            return (
                f"Regra ativada: {rules}. Nenhuma regra de estresse foi ativada; "
                "isso não indica ausência de problemas. " + _SCOPE_NOTICE
            )
        return (
            f"Regras ativadas: {rules}. Hipóteses com evidências: {hypotheses}. "
            + _SCOPE_NOTICE
        )

