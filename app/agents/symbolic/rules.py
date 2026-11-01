"""Regras simbólicas explícitas do agente simbólico.

Cada regra possui um identificador estável, uma condição legível sobre um
``AgriculturalCase`` e os campos cujos valores justificam sua ativação.
"""

from collections.abc import Callable
from dataclasses import dataclass

from app.agents.symbolic.thresholds import (
    DAYS_SINCE_IRRIGATION_HIGH_THRESHOLD,
    LOW_NUTRITIONAL_INDICATOR,
    SOIL_MOISTURE_LOW_THRESHOLD,
    TEMPERATURE_HIGH_THRESHOLD,
)
from app.models.agent import HypothesisCode
from app.models.case import AgriculturalCase


@dataclass(frozen=True)
class Rule:
    """Regra simbólica: se ``condition(case)`` for verdadeira, gera evidência."""

    rule_id: str
    hypothesis: HypothesisCode
    description: str
    condition: Callable[[AgriculturalCase], bool]
    observed_fields: tuple[str, ...]


def _water_stress(case: AgriculturalCase) -> bool:
    return (
        case.soil_moisture < SOIL_MOISTURE_LOW_THRESHOLD
        and case.days_since_last_irrigation >= DAYS_SINCE_IRRIGATION_HIGH_THRESHOLD
    )


def _thermal_stress(case: AgriculturalCase) -> bool:
    return case.temperature > TEMPERATURE_HIGH_THRESHOLD


def _low_nutritional_indicator(case: AgriculturalCase) -> bool:
    return case.nutritional_indicator == LOW_NUTRITIONAL_INDICATOR


def _biotic_stress(case: AgriculturalCase) -> bool:
    return case.insects_observed or case.spots_observed


RULE_WATER_001 = Rule(
    rule_id="RULE_WATER_001",
    hypothesis="H1",
    description=(
        "Indicadores de baixa umidade do solo associados a um intervalo elevado "
        "desde a última irrigação."
    ),
    condition=_water_stress,
    observed_fields=("soil_moisture", "days_since_last_irrigation"),
)

RULE_THERMAL_001 = Rule(
    rule_id="RULE_THERMAL_001",
    hypothesis="H2",
    description="Temperatura acima do limiar definido para o experimento.",
    condition=_thermal_stress,
    observed_fields=("temperature",),
)

RULE_NUTRITION_001 = Rule(
    rule_id="RULE_NUTRITION_001",
    hypothesis="H3",
    description="Indicador nutricional classificado como baixo.",
    condition=_low_nutritional_indicator,
    observed_fields=("nutritional_indicator",),
)

RULE_BIOTIC_001 = Rule(
    rule_id="RULE_BIOTIC_001",
    hypothesis="H4",
    description="Presença observada de insetos ou manchas.",
    condition=_biotic_stress,
    observed_fields=("insects_observed", "spots_observed"),
)

# Regras que indicam possível estresse (H1 a H4).
STRESS_RULES: tuple[Rule, ...] = (
    RULE_WATER_001,
    RULE_THERMAL_001,
    RULE_NUTRITION_001,
    RULE_BIOTIC_001,
)


def _no_stress_rule_triggered(case: AgriculturalCase) -> bool:
    return not any(rule.condition(case) for rule in STRESS_RULES)


RULE_BASELINE_001 = Rule(
    rule_id="RULE_BASELINE_001",
    hypothesis="H0",
    description=(
        "Nenhuma das regras simbólicas implementadas identificou indicadores "
        "fortes de estresse."
    ),
    condition=_no_stress_rule_triggered,
    # Mostra todos os atributos inspecionados pelas regras de estresse.
    observed_fields=(
        "soil_moisture",
        "days_since_last_irrigation",
        "temperature",
        "nutritional_indicator",
        "insects_observed",
        "spots_observed",
    ),
)

# Ordem de avaliação e de apresentação das evidências.
ALL_RULES: tuple[Rule, ...] = (*STRESS_RULES, RULE_BASELINE_001)

