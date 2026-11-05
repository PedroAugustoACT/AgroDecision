import pytest

from app.agents.bayesian.discretizer import (
    BIOTIC_INDICATORS,
    HYPOTHESIS,
    IRRIGATION_INTERVAL,
    NUTRITIONAL_INDICATOR,
    OBSERVABLE_STATES,
    SOIL_MOISTURE,
    TEMPERATURE,
    discretize_biotic_indicators,
    discretize_case,
    discretize_irrigation_interval,
    discretize_soil_moisture,
    discretize_temperature,
)
from app.agents.bayesian.trainer import build_training_frame
from app.models.case import AgriculturalCase


def make_case(**overrides) -> AgriculturalCase:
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


@pytest.mark.parametrize(
    "value, expected",
    [
        (0, "baixa"),
        (29.9, "baixa"),
        (30, "normal"),
        (50, "normal"),
        (70, "normal"),
        (70.1, "alta"),
        (100, "alta"),
    ],
)
def test_soil_moisture_discretization(value: float, expected: str) -> None:
    assert discretize_soil_moisture(value) == expected


@pytest.mark.parametrize(
    "value, expected",
    [(-10, "normal"), (34.9, "normal"), (35, "normal"), (35.1, "elevada"), (60, "elevada")],
)
def test_temperature_discretization(value: float, expected: str) -> None:
    assert discretize_temperature(value) == expected


@pytest.mark.parametrize(
    "days, expected",
    [(0, "recente"), (2, "recente"), (3, "elevado"), (10, "elevado")],
)
def test_irrigation_interval_discretization(days: int, expected: str) -> None:
    assert discretize_irrigation_interval(days) == expected


@pytest.mark.parametrize(
    "insects, spots, expected",
    [
        (False, False, "nenhum"),
        (True, False, "insetos"),
        (False, True, "manchas"),
        (True, True, "ambos"),
    ],
)
def test_biotic_indicators_combinations(
    insects: bool, spots: bool, expected: str
) -> None:
    assert discretize_biotic_indicators(insects, spots) == expected


@pytest.mark.parametrize("indicator", ["baixo", "normal", "alto", "desconhecido"])
def test_nutritional_indicator_is_used_directly(indicator: str) -> None:
    states = discretize_case(make_case(nutritional_indicator=indicator))

    assert states[NUTRITIONAL_INDICATOR] == indicator


def test_discretize_case_returns_all_observable_variables() -> None:
    states = discretize_case(
        make_case(
            soil_moisture=20,
            days_since_last_irrigation=5,
            temperature=40,
            nutritional_indicator="baixo",
            insects_observed=True,
        )
    )

    assert states == {
        SOIL_MOISTURE: "baixa",
        IRRIGATION_INTERVAL: "elevado",
        TEMPERATURE: "elevada",
        NUTRITIONAL_INDICATOR: "baixo",
        BIOTIC_INDICATORS: "insetos",
    }


def test_all_dataset_cases_map_to_declared_states(labeled_cases) -> None:
    for labeled in labeled_cases:
        states = discretize_case(labeled.to_input_case())
        for variable, state in states.items():
            assert state in OBSERVABLE_STATES[variable]


def test_training_and_inference_use_the_same_discretization(labeled_cases) -> None:
    frame = build_training_frame(labeled_cases)

    for position, labeled in enumerate(labeled_cases):
        row = frame.iloc[position].to_dict()
        assert row.pop(HYPOTHESIS) == labeled.expected_class
        assert row == discretize_case(labeled.to_input_case())
