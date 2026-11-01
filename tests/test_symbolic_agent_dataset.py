"""Integração do agente simbólico com o dataset sintético existente.

O agente recebe apenas ``AgriculturalCase`` (via ``to_input_case()``); o rótulo
``expected_class`` não é enviado. Não se exige aqui que o agente acerte os
rótulos: o objetivo é validar o funcionamento e a rastreabilidade.
"""

import pytest

from app.agents.symbolic import SymbolicAgent
from app.data.generator import DEFAULT_OUTPUT_PATH, load_dataset
from app.models.case import AgriculturalCase
from app.models.dataset import TomatoDataset


@pytest.fixture(scope="module")
def dataset() -> TomatoDataset:
    return load_dataset(DEFAULT_OUTPUT_PATH)


def test_agent_processes_all_200_cases(dataset: TomatoDataset) -> None:
    agent = SymbolicAgent()

    results = []
    for labeled in dataset.cases:
        case = labeled.to_input_case()
        assert type(case) is AgriculturalCase
        results.append((case, agent.analyze(case)))

    assert len(results) == 200
    assert len({result.case_id for _, result in results}) == 200


def test_results_are_valid_and_traceable_for_every_case(
    dataset: TomatoDataset,
) -> None:
    agent = SymbolicAgent()

    for labeled in dataset.cases:
        case = labeled.to_input_case()
        result = agent.analyze(case)

        assert result.case_id == case.case_id
        assert result.hypotheses
        assert result.triggered_rules
        assert len(result.evidences) == len(result.triggered_rules)
        # H0 só aparece sozinha, como baseline.
        if "H0" in result.hypotheses:
            assert result.hypotheses == ["H0"]
            assert result.triggered_rules == ["RULE_BASELINE_001"]
        for evidence in result.evidences:
            for field, value in evidence.observed_values.items():
                assert value == getattr(case, field)


def test_dataset_reaches_baseline_and_multiple_hypotheses(
    dataset: TomatoDataset,
) -> None:
    agent = SymbolicAgent()

    hypothesis_sets = [
        tuple(agent.analyze(case.to_input_case()).hypotheses)
        for case in dataset.cases
    ]
    seen = {h for hypotheses in hypothesis_sets for h in hypotheses}

    assert seen == {"H0", "H1", "H2", "H3", "H4"}
    assert any(len(hypotheses) > 1 for hypotheses in hypothesis_sets)


def test_dataset_analysis_is_deterministic(dataset: TomatoDataset) -> None:
    first = [SymbolicAgent().analyze(c.to_input_case()) for c in dataset.cases]
    second = [SymbolicAgent().analyze(c.to_input_case()) for c in dataset.cases]

    assert first == second

