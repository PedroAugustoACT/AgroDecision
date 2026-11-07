"""Inferência simbólica sobre fatos incompletos, em lógica de três valores.

As regras foram escritas para casos completos e não são alteradas aqui. Para um fato
desconhecido, a condição original é avaliada sobre os valores possíveis do campo:

- ``fired``: verdadeira em todos os preenchimentos, logo vale qualquer que seja o dado;
- ``not_fired``: falsa em todos, logo o dado que falta não muda a conclusão;
- ``undetermined``: depende do dado que falta, que passa a ser uma pergunta ao usuário.

Para campos numéricos bastam os extremos, pois as condições são limiares simples.
"""

from collections.abc import Mapping, Sequence
from itertools import product
from typing import Any, Final, get_args

from app.agents.neurosymbolic.report_schemas import RuleAssessment
from app.agents.symbolic.agent import AGENT_NAME, AGENT_VERSION
from app.agents.symbolic.rules import ALL_RULES, Rule
from app.models.agent import AgentResult, Evidence, HypothesisCode
from app.models.case import AgriculturalCase, NutritionalIndicator

# Extremos aceitos por ``AgriculturalCase``; dias não têm máximo, 10 000 representa "muitos".
FIELD_DOMAINS: Final[dict[str, tuple[Any, ...]]] = {
    "soil_moisture": (0.0, 100.0),
    "temperature": (-10.0, 60.0),
    "days_since_last_irrigation": (0, 10_000),
    "nutritional_indicator": get_args(NutritionalIndicator),
    "insects_observed": (False, True),
    "spots_observed": (False, True),
}


def _complete_case(facts: Mapping[str, Any], filled: Mapping[str, Any]) -> AgriculturalCase:
    """Caso auxiliar: os campos que a regra não lê não influenciam a condição."""
    values = {
        field: facts[field] if facts[field] is not None else domain[0]
        for field, domain in FIELD_DOMAINS.items()
    }
    return AgriculturalCase(
        case_id="parcial", crop="tomateiro", **{**values, **filled}
    )


def assess_rule(rule: Rule, facts: Mapping[str, Any]) -> RuleAssessment:
    missing = [field for field in rule.observed_fields if facts[field] is None]
    outcomes = {
        rule.condition(_complete_case(facts, dict(zip(missing, combination))))
        for combination in product(*(FIELD_DOMAINS[field] for field in missing))
    }
    if len(outcomes) > 1:
        status, needed = "undetermined", missing
    else:
        status, needed = ("fired" if True in outcomes else "not_fired"), []
    return RuleAssessment(
        rule_id=rule.rule_id,
        hypothesis=rule.hypothesis,
        status=status,
        missing_fields=needed,
    )


def assess_rules(facts: Mapping[str, Any]) -> list[RuleAssessment]:
    return [assess_rule(rule, facts) for rule in ALL_RULES]


def partial_symbolic_result(
    assessments: Sequence[RuleAssessment], facts: Mapping[str, Any], case_id: str
) -> AgentResult:
    """Resultado simbólico só com as regras certamente ativadas."""
    rules = {rule.rule_id: rule for rule in ALL_RULES}
    evidences = []
    for assessment in assessments:
        if assessment.status != "fired":
            continue
        rule = rules[assessment.rule_id]
        evidences.append(
            Evidence(
                rule_id=rule.rule_id,
                hypothesis=rule.hypothesis,
                description=rule.description,
                observed_values={
                    field: facts[field]
                    for field in rule.observed_fields
                    if facts[field] is not None
                },
            )
        )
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
        summary="Regras avaliadas sobre fatos possivelmente incompletos.",
    )
