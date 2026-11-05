import pytest

from app.agents.symbolic import SymbolicAgent
from app.agents.symbolic import thresholds
from app.models.agent import AgentResult, Evidence, HypothesisCode
from app.models.case import AgriculturalCase
from app.models.dataset import EXPECTED_CLASSES, LabeledCase

WATER = "RULE_WATER_001"
THERMAL = "RULE_THERMAL_001"
NUTRITION = "RULE_NUTRITION_001"
BIOTIC = "RULE_BIOTIC_001"
BASELINE = "RULE_BASELINE_001"

agent = SymbolicAgent()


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


def analyze(**overrides) -> AgentResult:
    return agent.analyze(make_case(**overrides))


def evidence_for(result: AgentResult, rule_id: str) -> Evidence:
    return next(e for e in result.evidences if e.rule_id == rule_id)


# --- RULE_WATER_001 ----------------------------------------------------------


def test_water_rule_triggers_with_low_moisture_and_long_interval() -> None:
    result = analyze(soil_moisture=25, days_since_last_irrigation=4)

    assert result.triggered_rules == [WATER]
    assert result.hypotheses == ["H1"]


def test_water_rule_boundary_values() -> None:
    # Limites: umidade < 30 (estrito) e dias >= 3 (inclusivo).
    assert analyze(soil_moisture=29.9, days_since_last_irrigation=3).triggered_rules == [
        WATER
    ]
    assert WATER not in analyze(
        soil_moisture=30, days_since_last_irrigation=5
    ).triggered_rules
    assert WATER not in analyze(
        soil_moisture=10, days_since_last_irrigation=2
    ).triggered_rules


def test_water_rule_does_not_trigger_with_only_low_moisture() -> None:
    result = analyze(soil_moisture=10, days_since_last_irrigation=1)

    assert WATER not in result.triggered_rules


def test_water_rule_does_not_trigger_with_only_long_interval() -> None:
    result = analyze(soil_moisture=60, days_since_last_irrigation=10)

    assert WATER not in result.triggered_rules


# --- RULE_THERMAL_001 --------------------------------------------------------


def test_thermal_rule_triggers_above_threshold() -> None:
    result = analyze(temperature=35.1)

    assert result.triggered_rules == [THERMAL]
    assert result.hypotheses == ["H2"]


@pytest.mark.parametrize("temperature", [35.0, 34.9, 20, -5])
def test_thermal_rule_does_not_trigger_at_or_below_threshold(
    temperature: float,
) -> None:
    assert THERMAL not in analyze(temperature=temperature).triggered_rules


# --- RULE_NUTRITION_001 ------------------------------------------------------


def test_nutrition_rule_triggers_with_low_indicator() -> None:
    result = analyze(nutritional_indicator="baixo")

    assert result.triggered_rules == [NUTRITION]
    assert result.hypotheses == ["H3"]


@pytest.mark.parametrize("indicator", ["normal", "alto", "desconhecido"])
def test_nutrition_rule_does_not_trigger_with_other_indicators(
    indicator: str,
) -> None:
    assert NUTRITION not in analyze(nutritional_indicator=indicator).triggered_rules


# --- RULE_BIOTIC_001 ---------------------------------------------------------


@pytest.mark.parametrize(
    "insects, spots",
    [(True, False), (False, True), (True, True)],
    ids=["insects-only", "spots-only", "both"],
)
def test_biotic_rule_triggers_with_insects_or_spots(
    insects: bool, spots: bool
) -> None:
    result = analyze(insects_observed=insects, spots_observed=spots)

    assert result.triggered_rules == [BIOTIC]
    assert result.hypotheses == ["H4"]


def test_biotic_rule_does_not_trigger_without_observations() -> None:
    result = analyze(insects_observed=False, spots_observed=False)

    assert BIOTIC not in result.triggered_rules


# --- RULE_BASELINE_001 (H0) --------------------------------------------------


def test_baseline_triggers_when_no_stress_rule_is_triggered() -> None:
    result = analyze()

    assert result.triggered_rules == [BASELINE]
    assert result.hypotheses == ["H0"]


@pytest.mark.parametrize(
    "overrides",
    [
        {"soil_moisture": 10, "days_since_last_irrigation": 5},
        {"temperature": 40},
        {"nutritional_indicator": "baixo"},
        {"insects_observed": True},
        {"spots_observed": True},
    ],
    ids=["water", "thermal", "nutrition", "insects", "spots"],
)
def test_baseline_does_not_trigger_when_any_stress_rule_is_triggered(
    overrides: dict,
) -> None:
    result = analyze(**overrides)

    assert BASELINE not in result.triggered_rules
    assert "H0" not in result.hypotheses
    assert len(result.triggered_rules) == 1


def test_unknown_nutritional_indicator_is_not_treated_as_low() -> None:
    # Dado desconhecido não gera evidência de estresse; resulta apenas em baseline.
    result = analyze(nutritional_indicator="desconhecido")

    assert result.hypotheses == ["H0"]


def test_baseline_summary_does_not_claim_healthy_plant() -> None:
    summary = analyze().summary.lower()

    assert "não indica ausência de problemas" in summary
    assert "saudável" not in summary


# --- Múltiplas hipóteses -----------------------------------------------------

WATER_ARGS = {"soil_moisture": 20.0, "days_since_last_irrigation": 6}
THERMAL_ARGS = {"temperature": 38.5}
NUTRITION_ARGS = {"nutritional_indicator": "baixo"}
BIOTIC_ARGS = {"insects_observed": True, "spots_observed": True}


@pytest.mark.parametrize(
    "overrides, rules, hypotheses",
    [
        ({**WATER_ARGS, **THERMAL_ARGS}, [WATER, THERMAL], ["H1", "H2"]),
        ({**WATER_ARGS, **NUTRITION_ARGS}, [WATER, NUTRITION], ["H1", "H3"]),
        ({**THERMAL_ARGS, **BIOTIC_ARGS}, [THERMAL, BIOTIC], ["H2", "H4"]),
        (
            {**WATER_ARGS, **THERMAL_ARGS, **NUTRITION_ARGS, **BIOTIC_ARGS},
            [WATER, THERMAL, NUTRITION, BIOTIC],
            ["H1", "H2", "H3", "H4"],
        ),
    ],
    ids=["H1+H2", "H1+H3", "H2+H4", "H1+H2+H3+H4"],
)
def test_multiple_hypotheses_preserve_all_evidences(
    overrides: dict, rules: list[str], hypotheses: list[HypothesisCode]
) -> None:
    case = make_case(**overrides)

    result = agent.analyze(case)

    assert result.triggered_rules == rules
    assert result.hypotheses == hypotheses
    assert [e.rule_id for e in result.evidences] == rules
    assert [e.hypothesis for e in result.evidences] == hypotheses
    for evidence in result.evidences:
        for field, value in evidence.observed_values.items():
            assert value == getattr(case, field)


# --- Formato e rastreabilidade ----------------------------------------------


def test_result_has_expected_format() -> None:
    result = analyze(soil_moisture=25, days_since_last_irrigation=4)

    assert result.agent_name == "symbolic"
    assert result.agent_version
    assert result.case_id == "CASE-TEST"
    assert result.summary
    assert not hasattr(result, "probabilities")
    assert not hasattr(result, "confidence")


def test_water_evidence_describes_rule_and_observed_values() -> None:
    result = analyze(soil_moisture=25, days_since_last_irrigation=4)

    evidence = evidence_for(result, WATER)
    assert evidence.hypothesis == "H1"
    assert evidence.observed_values == {
        "soil_moisture": 25.0,
        "days_since_last_irrigation": 4,
    }
    assert "umidade do solo" in evidence.description


@pytest.mark.parametrize(
    "overrides, rule_id, expected_values",
    [
        ({"temperature": 36.5}, THERMAL, {"temperature": 36.5}),
        (
            {"nutritional_indicator": "baixo"},
            NUTRITION,
            {"nutritional_indicator": "baixo"},
        ),
        (
            {"insects_observed": True},
            BIOTIC,
            {"insects_observed": True, "spots_observed": False},
        ),
    ],
    ids=["thermal", "nutrition", "biotic"],
)
def test_observed_values_match_the_input(
    overrides: dict, rule_id: str, expected_values: dict
) -> None:
    assert evidence_for(analyze(**overrides), rule_id).observed_values == (
        expected_values
    )


def test_baseline_evidence_lists_inspected_attributes() -> None:
    evidence = evidence_for(analyze(), BASELINE)

    assert evidence.hypothesis == "H0"
    assert set(evidence.observed_values) == {
        "soil_moisture",
        "days_since_last_irrigation",
        "temperature",
        "nutritional_indicator",
        "insects_observed",
        "spots_observed",
    }


def test_same_input_produces_same_result() -> None:
    case = make_case(**WATER_ARGS, **THERMAL_ARGS)

    assert agent.analyze(case) == agent.analyze(case)
    assert SymbolicAgent().analyze(case) == agent.analyze(case)


def test_input_is_not_modified() -> None:
    case = make_case(**WATER_ARGS, **BIOTIC_ARGS)
    before = case.model_dump()

    agent.analyze(case)

    assert case.model_dump() == before


@pytest.mark.parametrize("invalid_input", [None, {"soil_moisture": 10}, "case", 42])
def test_agent_rejects_incompatible_input_types(invalid_input: object) -> None:
    with pytest.raises(TypeError, match="AgriculturalCase"):
        agent.analyze(invalid_input)  # type: ignore[arg-type]


def test_agent_rejects_labeled_case() -> None:
    labeled = LabeledCase(**make_case().model_dump(), expected_class="H0")

    with pytest.raises(TypeError, match="to_input_case"):
        agent.analyze(labeled)  # type: ignore[arg-type]


def test_label_does_not_influence_result() -> None:
    attributes = make_case(**WATER_ARGS).model_dump()

    results = [
        agent.analyze(
            LabeledCase(**attributes, expected_class=label).to_input_case()
        )
        for label in EXPECTED_CLASSES
    ]

    assert all(result == results[0] for result in results)
    assert results[0].hypotheses == ["H1"]


# --- Contrato e limiares -----------------------------------------------------


def test_thresholds_are_centralized() -> None:
    assert thresholds.SOIL_MOISTURE_LOW_THRESHOLD == 30
    assert thresholds.DAYS_SINCE_IRRIGATION_HIGH_THRESHOLD == 3
    assert thresholds.TEMPERATURE_HIGH_THRESHOLD == 35
    assert thresholds.LOW_NUTRITIONAL_INDICATOR == "baixo"


def test_hypothesis_codes_match_dataset_classes() -> None:
    from typing import get_args

    assert get_args(HypothesisCode) == EXPECTED_CLASSES


def test_agent_result_rejects_inconsistent_traceability() -> None:
    evidence = Evidence(
        rule_id=WATER,
        hypothesis="H1",
        description="x",
        observed_values={"soil_moisture": 10.0},
    )

    with pytest.raises(ValueError, match="triggered_rules"):
        AgentResult(
            agent_name="symbolic",
            agent_version="1",
            case_id="X",
            triggered_rules=[THERMAL],
            hypotheses=["H1"],
            evidences=[evidence],
            summary="x",
        )
    with pytest.raises(ValueError, match="hypotheses"):
        AgentResult(
            agent_name="symbolic",
            agent_version="1",
            case_id="X",
            triggered_rules=[WATER],
            hypotheses=["H2"],
            evidences=[evidence],
            summary="x",
        )



# --- Regressão: sem duplicações no objeto nem no JSON -----------------------


def test_each_triggered_rule_produces_exactly_one_evidence() -> None:
    case = make_case(**WATER_ARGS, **THERMAL_ARGS, **NUTRITION_ARGS, **BIOTIC_ARGS)

    result = agent.analyze(case)

    expected = [WATER, THERMAL, NUTRITION, BIOTIC]
    assert result.triggered_rules == expected
    assert [e.rule_id for e in result.evidences] == expected
    assert result.hypotheses == ["H1", "H2", "H3", "H4"]


def test_json_serialization_has_no_duplicated_keys_or_evidences() -> None:
    import json

    def reject_duplicate_keys(pairs: list[tuple[str, object]]) -> dict:
        keys = [key for key, _ in pairs]
        assert len(keys) == len(set(keys)), f"chaves duplicadas: {keys}"
        return dict(pairs)

    result = analyze(**BIOTIC_ARGS)

    payload = json.loads(
        result.model_dump_json(), object_pairs_hook=reject_duplicate_keys
    )

    assert payload["triggered_rules"] == [BIOTIC]
    assert [e["rule_id"] for e in payload["evidences"]] == [BIOTIC]
    # O ID aparece uma vez em triggered_rules e uma vez na evidência (não é duplicação).
    assert result.model_dump_json().count(f'"{BIOTIC}"') == 2
