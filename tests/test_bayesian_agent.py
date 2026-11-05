import json
import pathlib
from pathlib import Path

import pytest
from pgmpy.parameter_estimator import DiscreteBayesianEstimator
from pydantic import ValidationError

from app.agents import bayesian as bayesian_package
from app.agents.bayesian import BayesianAgent
from app.agents.bayesian.discretizer import discretize_case
from app.agents.bayesian.network import build_network_structure
from app.evaluation.bayesian_exploratory import (
    NOTICE,
    evaluate_on_training_data,
    format_report,
)
from app.models.agent import BayesianResult, HypothesisProbability
from app.models.case import AgriculturalCase
from app.models.dataset import EXPECTED_CLASSES, LabeledCase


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


@pytest.fixture(scope="module")
def agent(trained_network) -> BayesianAgent:
    return BayesianAgent(trained_network)


def probabilities(result: BayesianResult) -> dict[str, float]:
    return {item.hypothesis: item.probability for item in result.hypotheses}


WATER = {"soil_moisture": 10.0, "days_since_last_irrigation": 6}
THERMAL = {"temperature": 40.0}
NUTRITION = {"nutritional_indicator": "baixo"}
BIOTIC = {"insects_observed": True, "spots_observed": True}

# --- Formato da distribuição ------------------------------------------------


def test_result_contains_the_five_hypotheses(agent: BayesianAgent) -> None:
    result = agent.analyze(make_case())

    assert sorted(item.hypothesis for item in result.hypotheses) == list(
        EXPECTED_CLASSES
    )
    assert result.agent_name == "bayesian"
    assert result.agent_version
    assert result.case_id == "CASE-TEST"


def test_probabilities_are_valid_and_normalized(agent: BayesianAgent) -> None:
    for overrides in ({}, WATER, THERMAL, NUTRITION, BIOTIC, {**WATER, **THERMAL}):
        values = [i.probability for i in agent.analyze(make_case(**overrides)).hypotheses]

        assert all(0.0 <= value <= 1.0 for value in values)
        assert sum(values) == pytest.approx(1.0, abs=1e-9)


def test_probabilities_are_sorted_in_descending_order(agent: BayesianAgent) -> None:
    result = agent.analyze(make_case(**WATER))

    values = [item.probability for item in result.hypotheses]
    assert values == sorted(values, reverse=True)


def test_most_likely_hypothesis_matches_returned_probabilities(
    agent: BayesianAgent,
) -> None:
    for overrides in ({}, WATER, THERMAL, NUTRITION, BIOTIC):
        result = agent.analyze(make_case(**overrides))

        distribution = probabilities(result)
        assert result.most_likely_hypothesis == max(
            distribution, key=lambda h: distribution[h]
        )
        assert result.most_likely_hypothesis == result.hypotheses[0].hypothesis


def test_result_has_no_confidence_or_symbolic_fields() -> None:
    fields = set(BayesianResult.model_fields)

    assert fields == {
        "agent_name",
        "agent_version",
        "case_id",
        "hypotheses",
        "most_likely_hypothesis",
        "observed_states",
    }


def test_result_is_json_serializable(agent: BayesianAgent) -> None:
    payload = json.loads(agent.analyze(make_case(**WATER)).model_dump_json())

    assert [item["hypothesis"] for item in payload["hypotheses"]].count("H1") == 1
    assert payload["most_likely_hypothesis"] == payload["hypotheses"][0]["hypothesis"]


# --- Comportamento probabilístico -------------------------------------------


def test_observed_states_are_recorded(agent: BayesianAgent) -> None:
    case = make_case(**WATER, **THERMAL)

    assert agent.analyze(case).observed_states == discretize_case(case)


@pytest.mark.parametrize(
    "hypothesis, overrides",
    [("H1", WATER), ("H2", THERMAL), ("H3", NUTRITION), ("H4", BIOTIC)],
)
def test_related_evidence_raises_the_related_hypothesis(
    agent: BayesianAgent, hypothesis: str, overrides: dict
) -> None:
    baseline = probabilities(agent.analyze(make_case()))
    with_evidence = probabilities(agent.analyze(make_case(**overrides)))

    assert with_evidence[hypothesis] > baseline[hypothesis]
    assert with_evidence[hypothesis] > 0.4


def test_case_without_indicators_favors_h0(agent: BayesianAgent) -> None:
    distribution = probabilities(agent.analyze(make_case()))

    assert distribution["H0"] == max(distribution.values())


def test_multiple_indicators_raise_multiple_hypotheses(agent: BayesianAgent) -> None:
    baseline = probabilities(agent.analyze(make_case()))
    combined = probabilities(agent.analyze(make_case(**WATER, **THERMAL)))

    assert combined["H1"] > baseline["H1"]
    assert combined["H2"] > baseline["H2"]
    assert combined["H0"] < baseline["H0"]
    # Duas hipóteses compartilham a massa de probabilidade.
    assert combined["H1"] + combined["H2"] > 0.6


def test_unknown_nutritional_indicator_is_a_valid_observation(
    agent: BayesianAgent,
) -> None:
    result = agent.analyze(make_case(nutritional_indicator="desconhecido"))

    assert result.observed_states["nutritional_indicator"] == "desconhecido"
    assert sum(probabilities(result).values()) == pytest.approx(1.0)


def test_same_input_produces_same_result(agent: BayesianAgent, trained_network) -> None:
    case = make_case(**WATER, **BIOTIC)

    assert agent.analyze(case) == agent.analyze(case)
    assert BayesianAgent(trained_network).analyze(case) == agent.analyze(case)


def test_input_is_not_modified(agent: BayesianAgent) -> None:
    case = make_case(**WATER, **THERMAL)
    before = case.model_dump()

    agent.analyze(case)

    assert case.model_dump() == before


# --- Entradas inválidas -----------------------------------------------------


@pytest.mark.parametrize("invalid_input", [None, {"soil_moisture": 10}, "case", 42])
def test_agent_rejects_incompatible_input_types(
    agent: BayesianAgent, invalid_input: object
) -> None:
    with pytest.raises(TypeError, match="AgriculturalCase"):
        agent.analyze(invalid_input)  # type: ignore[arg-type]


def test_expected_class_is_not_accepted_as_input(agent: BayesianAgent) -> None:
    labeled = LabeledCase(**make_case().model_dump(), expected_class="H1")

    with pytest.raises(TypeError, match="to_input_case"):
        agent.analyze(labeled)  # type: ignore[arg-type]
    with pytest.raises(ValidationError):
        AgriculturalCase(**labeled.model_dump())
    with pytest.raises(TypeError):
        agent.analyze(make_case(), "H1")  # type: ignore[call-arg]


def test_label_does_not_influence_inference(agent: BayesianAgent) -> None:
    attributes = make_case(**WATER).model_dump()

    results = [
        agent.analyze(LabeledCase(**attributes, expected_class=label).to_input_case())
        for label in EXPECTED_CLASSES
    ]

    assert all(result == results[0] for result in results)


def test_agent_rejects_untrained_or_invalid_model() -> None:
    with pytest.raises(ValueError, match="não treinado"):
        BayesianAgent(build_network_structure())
    with pytest.raises(TypeError):
        BayesianAgent("modelo")  # type: ignore[arg-type]


# --- Separação de responsabilidades -----------------------------------------


def test_inference_neither_reads_files_nor_retrains(
    agent: BayesianAgent, monkeypatch: pytest.MonkeyPatch
) -> None:
    def forbidden(*args, **kwargs):
        raise AssertionError("acesso proibido durante a inferência")

    monkeypatch.setattr(pathlib.Path, "read_text", forbidden)
    monkeypatch.setattr(pathlib.Path, "open", forbidden)
    monkeypatch.setattr(DiscreteBayesianEstimator, "fit", forbidden)

    assert agent.analyze(make_case(**WATER)).most_likely_hypothesis


def test_agent_modules_do_not_depend_on_dataset_symbolic_agent_or_api() -> None:
    package_dir = Path(bayesian_package.__file__).parent
    forbidden = ("app.agents.symbolic", "fastapi", "app.api", "app.data", "load_dataset")

    for module in ("agent.py", "discretizer.py", "network.py", "thresholds.py"):
        source = (package_dir / module).read_text(encoding="utf-8")
        for name in forbidden:
            assert name not in source, f"{module} referencia {name}"
    # Somente o treinamento menciona o rótulo.
    for module in ("agent.py", "discretizer.py", "network.py"):
        source = (package_dir / module).read_text(encoding="utf-8")
        assert "expected_class" not in source.replace("``expected_class``", "")


# --- Contrato de saída ------------------------------------------------------


def _items(pairs: list[tuple[str, float]]) -> list[HypothesisProbability]:
    return [HypothesisProbability(hypothesis=h, probability=p) for h, p in pairs]


def _result(**overrides) -> BayesianResult:
    pairs = [("H1", 0.6), ("H2", 0.2), ("H0", 0.1), ("H3", 0.06), ("H4", 0.04)]
    fields = {
        "agent_name": "bayesian",
        "agent_version": "1",
        "case_id": "X",
        "hypotheses": _items(pairs),
        "most_likely_hypothesis": "H1",
        "observed_states": {},
    }
    fields.update(overrides)
    return BayesianResult(**fields)


def test_result_model_accepts_valid_distribution() -> None:
    assert _result().most_likely_hypothesis == "H1"


@pytest.mark.parametrize(
    "overrides, message",
    [
        (
            {"hypotheses": _items([("H1", 0.7), ("H2", 0.2), ("H0", 0.1), ("H3", 0.1), ("H4", 0.1)])},
            "somar 1",
        ),
        (
            {"hypotheses": _items([("H1", 0.7), ("H2", 0.3)]), "most_likely_hypothesis": "H1"},
            "H0 a H4",
        ),
        (
            {"hypotheses": _items([("H2", 0.2), ("H1", 0.6), ("H0", 0.1), ("H3", 0.06), ("H4", 0.04)])},
            "decrescente",
        ),
        ({"most_likely_hypothesis": "H2"}, "most_likely_hypothesis"),
    ],
    ids=["soma", "faltam-hipoteses", "ordem", "mais-provavel"],
)
def test_result_model_rejects_inconsistent_distributions(
    overrides: dict, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        _result(**overrides)


@pytest.mark.parametrize("probability", [-0.1, 1.1, float("nan")])
def test_probability_must_be_between_zero_and_one(probability: float) -> None:
    with pytest.raises(ValidationError):
        HypothesisProbability(hypothesis="H1", probability=probability)


# --- Integração com o dataset -----------------------------------------------


def test_agent_processes_all_200_cases(agent: BayesianAgent, labeled_cases) -> None:
    results = []
    for labeled in labeled_cases:
        case = labeled.to_input_case()  # sem expected_class
        assert type(case) is AgriculturalCase
        results.append(agent.analyze(case))

    assert len(results) == 200
    assert len({result.case_id for result in results}) == 200
    for result in results:
        values = [item.probability for item in result.hypotheses]
        assert len(values) == 5
        assert sum(values) == pytest.approx(1.0, abs=1e-9)
        assert values == sorted(values, reverse=True)
        assert result.most_likely_hypothesis == result.hypotheses[0].hypothesis


def test_exploratory_report_is_consistent(agent: BayesianAgent, labeled_cases) -> None:
    report = evaluate_on_training_data(labeled_cases, agent)

    assert report.total_cases == 200
    assert sum(report.most_likely_counts.values()) == 200
    matrix_total = sum(sum(row.values()) for row in report.confusion_matrix.values())
    assert matrix_total == 200
    diagonal = sum(report.confusion_matrix[h][h] for h in EXPECTED_CLASSES)
    assert report.accuracy == pytest.approx(diagonal / 200)
    for expected in EXPECTED_CLASSES:
        assert sum(report.mean_probabilities[expected].values()) == pytest.approx(1.0)
        assert sum(report.confusion_matrix[expected].values()) == 40
    text = format_report(report)
    assert NOTICE in text
    assert "mesmos dados do treinamento" in text

