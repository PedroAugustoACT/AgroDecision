"""Apoio aos testes dos agentes: o caso agrícola base."""

from app.models.case import AgriculturalCase


def make_case(**overrides) -> AgriculturalCase:
    """Caso base sem nenhuma regra ativada; os testes alteram só o necessário."""
    attributes = {
        "case_id": "CASE-TEST",
        "crop": "tomateiro",
        "soil_moisture": 55.0,
        "temperature": 25.0,
        "days_since_last_irrigation": 1,
        "nutritional_indicator": "normal",
        "insects_observed": False,
        "spots_observed": False,
    }
    attributes.update(overrides)
    return AgriculturalCase(**attributes)
