"""Discretização dos atributos agrícolas em estados da Rede Bayesiana.

A mesma função é usada no treinamento e na inferência, o que garante que os
estados observados na inferência sejam exatamente os vistos no treinamento.
"""

from collections.abc import Mapping
from itertools import product
from typing import Any, Final

from app.agents.bayesian.thresholds import (
    IRRIGATION_INTERVAL_HIGH_FROM_DAYS,
    SOIL_MOISTURE_HIGH_ABOVE,
    SOIL_MOISTURE_LOW_BELOW,
    TEMPERATURE_HIGH_ABOVE,
)
from app.models.case import AgriculturalCase

# Nomes dos nós da rede.
HYPOTHESIS: Final = "hypothesis"
SOIL_MOISTURE: Final = "soil_moisture"
IRRIGATION_INTERVAL: Final = "irrigation_interval"
TEMPERATURE: Final = "temperature"
NUTRITIONAL_INDICATOR: Final = "nutritional_indicator"
BIOTIC_INDICATORS: Final = "biotic_indicators"

# Estados possíveis das variáveis observáveis (a ordem define a ordem nas CPDs).
OBSERVABLE_STATES: Final[dict[str, tuple[str, ...]]] = {
    SOIL_MOISTURE: ("baixa", "normal", "alta"),
    IRRIGATION_INTERVAL: ("recente", "elevado"),
    TEMPERATURE: ("normal", "elevada"),
    NUTRITIONAL_INDICATOR: ("baixo", "normal", "alto", "desconhecido"),
    BIOTIC_INDICATORS: ("nenhum", "insetos", "manchas", "ambos"),
}


def discretize_soil_moisture(value: float) -> str:
    if value < SOIL_MOISTURE_LOW_BELOW:
        return "baixa"
    if value > SOIL_MOISTURE_HIGH_ABOVE:
        return "alta"
    return "normal"


def discretize_temperature(value: float) -> str:
    return "elevada" if value > TEMPERATURE_HIGH_ABOVE else "normal"


def discretize_irrigation_interval(days: int) -> str:
    return "elevado" if days >= IRRIGATION_INTERVAL_HIGH_FROM_DAYS else "recente"


def discretize_biotic_indicators(insects_observed: bool, spots_observed: bool) -> str:
    if insects_observed and spots_observed:
        return "ambos"
    if insects_observed:
        return "insetos"
    if spots_observed:
        return "manchas"
    return "nenhum"


def discretize_case(case: AgriculturalCase) -> dict[str, str]:
    """Converte um caso nos estados discretos das variáveis observáveis."""
    return {
        SOIL_MOISTURE: discretize_soil_moisture(case.soil_moisture),
        IRRIGATION_INTERVAL: discretize_irrigation_interval(
            case.days_since_last_irrigation
        ),
        TEMPERATURE: discretize_temperature(case.temperature),
        NUTRITIONAL_INDICATOR: case.nutritional_indicator,
        BIOTIC_INDICATORS: discretize_biotic_indicators(
            case.insects_observed, case.spots_observed
        ),
    }



def possible_biotic_states(
    insects_observed: bool | None, spots_observed: bool | None
) -> tuple[str, ...]:
    """Estados compatíveis com o que se sabe; ``None`` significa desconhecido."""
    insects = (False, True) if insects_observed is None else (insects_observed,)
    spots = (False, True) if spots_observed is None else (spots_observed,)
    return tuple(
        discretize_biotic_indicators(*combination)
        for combination in product(insects, spots)
    )


def discretize_known_facts(facts: Mapping[str, Any]) -> dict[str, str]:
    """Estados das variáveis conhecidas, sem incluir os indicadores bióticos."""
    states = {}
    if facts["soil_moisture"] is not None:
        states[SOIL_MOISTURE] = discretize_soil_moisture(facts["soil_moisture"])
    if facts["days_since_last_irrigation"] is not None:
        states[IRRIGATION_INTERVAL] = discretize_irrigation_interval(
            facts["days_since_last_irrigation"]
        )
    if facts["temperature"] is not None:
        states[TEMPERATURE] = discretize_temperature(facts["temperature"])
    if facts["nutritional_indicator"] is not None:
        states[NUTRITIONAL_INDICATOR] = facts["nutritional_indicator"]
    return states
