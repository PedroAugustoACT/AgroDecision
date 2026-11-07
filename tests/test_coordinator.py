import logging
import pathlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from pgmpy.parameter_estimator import DiscreteBayesianEstimator
from pydantic import ValidationError

from app import coordinator as coordinator_package
from app.agents.bayesian import BayesianAgent, train_network
from app.agents.neurosymbolic import NeuroSymbolicAgent
from app.agents.symbolic import SymbolicAgent
from app.coordinator import (
    AgentExecutionError,
    AnalysisCoordinator,
    build_coordinator,
)
from app.coordinator.coordinator import COORDINATOR_VERSION, DISCLAIMER
from app.models.analysis import AgriculturalAnalysisResponse, TrainingProvenance
from app.models.case import AgriculturalCase
from app.models.dataset import LabeledCase

TRAINING = TrainingProvenance(
    dataset_name="tomato_cases",
    dataset_version="1.0",
    dataset_seed=42,
    training_cases=200,
    synthetic=True,
)
INTERNAL_DETAIL = r"C:\interno\segredo.json"


def make_case(**overrides) -> AgriculturalCase:
    attributes = {
        "case_id": "CASE-TEST",
        "crop": "tomateiro",
        "soil_moisture": 20.0,
        "temperature": 38.0,
        "days_since_last_irrigation": 6,
        "nutritional_indicator": "normal",
        "insects_observed": False,
        "spots_observed": False,
    }
    attributes.update(overrides)
    return AgriculturalCase(**attributes)


class SpyAgent:
    """Delega ao agente real e registra os casos recebidos."""

    def __init__(self, agent) -> None:
        self.agent = agent
        self.received: list[object] = []

    def analyze(self, case):
        self.received.append(case)
        return self.agent.analyze(case)


class FailingAgent:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error or RuntimeError(INTERNAL_DETAIL)

    def analyze(self, case):
        raise self.error


class Spies:
    """Coordenador com agentes reais observados por espiões."""

    def __init__(self, trained_network) -> None:
        self.symbolic = SpyAgent(SymbolicAgent())
        self.bayesian = SpyAgent(BayesianAgent(trained_network))
        self.neurosymbolic = SpyAgent(NeuroSymbolicAgent(self.symbolic, self.bayesian))  # type: ignore[arg-type]
        self.coordinator = AnalysisCoordinator(
            self.symbolic,  # type: ignore[arg-type]
            self.bayesian,  # type: ignore[arg-type]
            self.neurosymbolic,  # type: ignore[arg-type]
            TRAINING,
        )

    @property
    def calls(self) -> tuple[int, int, int]:
        return (
            len(self.symbolic.received),
            len(self.bayesian.received),
            len(self.neurosymbolic.received),
        )


@pytest.fixture
def spies(trained_network) -> Spies:
    return Spies(trained_network)


@pytest.fixture(scope="module")
def real_coordinator() -> AnalysisCoordinator:
    return build_coordinator()


# --- Inicialização ----------------------------------------------------------


def test_factory_builds_all_agents_with_the_reference_dataset(real_coordinator) -> None:
    result = real_coordinator.analyze(make_case())

    assert result.symbolic_result.agent_name == "symbolic"
    assert result.bayesian_result.agent_name == "bayesian"
    assert result.neurosymbolic_result.agent_name == "neurosymbolic"
    assert result.traceability.coordinator_version == COORDINATOR_VERSION
    assert result.traceability.bayesian_training == TRAINING


def test_factory_trains_a_single_network_shared_by_the_agents(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    trainings: list[int] = []
    constructed: list[BayesianAgent] = []

    def counting_train(cases):
        trainings.append(len(cases))
        return train_network(cases)

    def counting_agent(model):
        constructed.append(BayesianAgent(model))
        return constructed[-1]

    monkeypatch.setattr("app.coordinator.factory.train_network", counting_train)
    monkeypatch.setattr("app.coordinator.factory.BayesianAgent", counting_agent)

    coordinator = build_coordinator()
    for _ in range(3):
        coordinator.analyze(make_case())

    assert trainings == [200]
    assert len(constructed) == 1


def test_factory_propagates_dataset_failure(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        build_coordinator(tmp_path / "inexistente.json")


def test_factory_propagates_training_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    def failing_train(cases):
        raise ValueError("treinamento inválido")

    monkeypatch.setattr("app.coordinator.factory.train_network", failing_train)

    with pytest.raises(ValueError, match="treinamento inválido"):
        build_coordinator()


# --- Análise completa -------------------------------------------------------


def test_full_analysis_consolidates_the_three_results(real_coordinator) -> None:
    case = make_case()

    result = real_coordinator.analyze(case)

    assert isinstance(result, AgriculturalAnalysisResponse)
    assert result.case_id == "CASE-TEST"
    assert result.crop == "tomateiro"
    assert result.symbolic_result.hypotheses == ["H1", "H2"]
    assert len(result.bayesian_result.hypotheses) == 5
    assert result.final_hypothesis == result.neurosymbolic_result.most_likely_hypothesis
    assert result.agreement == result.neurosymbolic_result.agreement
    assert result.disclaimer == DISCLAIMER


def test_full_analysis_runs_each_agent_exactly_once(spies: Spies) -> None:
    case = make_case()

    spies.coordinator.analyze(case)

    assert spies.calls == (1, 1, 1)
    assert spies.symbolic.received == [case]
    assert spies.bayesian.received == [case]


def test_full_analysis_preserves_the_original_results(spies: Spies) -> None:
    case = make_case()

    result = spies.coordinator.analyze(case)

    assert result.symbolic_result == SymbolicAgent().analyze(case)
    assert result.bayesian_result == spies.bayesian.agent.analyze(case)
    assert result.symbolic_result is result.neurosymbolic_result.symbolic_result
    assert result.bayesian_result is result.neurosymbolic_result.bayesian_result


def test_coordinator_does_not_recompute_what_the_hybrid_agent_returned(
    trained_network,
) -> None:
    integrated = NeuroSymbolicAgent(
        SymbolicAgent(), BayesianAgent(trained_network)
    ).analyze(make_case())

    class FixedAgent:
        def analyze(self, case):
            return integrated

    coordinator = AnalysisCoordinator(
        FailingAgent(),  # type: ignore[arg-type]
        FailingAgent(),  # type: ignore[arg-type]
        FixedAgent(),  # type: ignore[arg-type]
        TRAINING,
    )

    assert coordinator.analyze(make_case()).neurosymbolic_result == integrated


def test_all_dataset_cases_are_analyzed(real_coordinator, labeled_cases) -> None:
    results = [real_coordinator.analyze(c.to_input_case()) for c in labeled_cases]

    assert len({result.case_id for result in results}) == 200
    assert {r.agreement for r in results} == {
        "agreement",
        "partial_agreement",
        "divergence",
    }


# --- Agentes individuais ----------------------------------------------------


def test_symbolic_analysis_runs_only_the_symbolic_agent(spies: Spies) -> None:
    case = make_case()

    result = spies.coordinator.analyze_symbolic(case)

    assert spies.calls == (1, 0, 0)
    assert result == SymbolicAgent().analyze(case)


def test_bayesian_analysis_runs_only_the_bayesian_agent(spies: Spies) -> None:
    case = make_case()

    result = spies.coordinator.analyze_bayesian(case)

    assert spies.calls == (0, 1, 0)
    assert result == spies.bayesian.agent.analyze(case)


def test_neurosymbolic_analysis_runs_each_agent_once(spies: Spies) -> None:
    result = spies.coordinator.analyze_neurosymbolic(make_case())

    assert spies.calls == (1, 1, 1)
    assert result.symbolic_result.agent_name == "symbolic"
    assert result.bayesian_result.agent_name == "bayesian"


# --- Erros ------------------------------------------------------------------


@pytest.mark.parametrize(
    "method, agent_name",
    [
        ("analyze", "neurosymbolic"),
        ("analyze_symbolic", "symbolic"),
        ("analyze_bayesian", "bayesian"),
        ("analyze_neurosymbolic", "neurosymbolic"),
    ],
)
def test_agent_failure_is_propagated_with_a_safe_message(
    method: str, agent_name: str, caplog: pytest.LogCaptureFixture
) -> None:
    cause = RuntimeError(INTERNAL_DETAIL)
    coordinator = AnalysisCoordinator(
        FailingAgent(cause),  # type: ignore[arg-type]
        FailingAgent(cause),  # type: ignore[arg-type]
        FailingAgent(cause),  # type: ignore[arg-type]
        TRAINING,
    )

    with caplog.at_level(logging.ERROR), pytest.raises(AgentExecutionError) as info:
        getattr(coordinator, method)(make_case())

    assert info.value.agent_name == agent_name
    assert info.value.__cause__ is cause
    assert INTERNAL_DETAIL not in str(info.value)
    assert INTERNAL_DETAIL in caplog.text
    assert "CASE-TEST" in caplog.text


@pytest.mark.parametrize("failing", ["symbolic", "bayesian"])
def test_failure_inside_the_hybrid_analysis_yields_no_partial_result(
    trained_network, failing: str
) -> None:
    agents = {
        "symbolic": SymbolicAgent(),
        "bayesian": BayesianAgent(trained_network),
    }
    agents[failing] = FailingAgent()  # type: ignore[assignment]
    hybrid = NeuroSymbolicAgent(agents["symbolic"], agents["bayesian"])  # type: ignore[arg-type]
    coordinator = AnalysisCoordinator(
        agents["symbolic"],  # type: ignore[arg-type]
        agents["bayesian"],  # type: ignore[arg-type]
        hybrid,
        TRAINING,
    )

    with pytest.raises(AgentExecutionError):
        coordinator.analyze(make_case())


def test_invalid_agent_output_is_an_agent_failure() -> None:
    class InvalidAgent:
        def analyze(self, case):
            TrainingProvenance.model_validate({})

    coordinator = AnalysisCoordinator(
        InvalidAgent(),  # type: ignore[arg-type]
        FailingAgent(),  # type: ignore[arg-type]
        FailingAgent(),  # type: ignore[arg-type]
        TRAINING,
    )

    with pytest.raises(AgentExecutionError) as info:
        coordinator.analyze_symbolic(make_case())

    assert isinstance(info.value.__cause__, ValidationError)


@pytest.mark.parametrize(
    "method",
    ["analyze", "analyze_symbolic", "analyze_bayesian", "analyze_neurosymbolic"],
)
def test_labeled_case_is_rejected_before_any_agent_runs(
    spies: Spies, method: str
) -> None:
    labeled = LabeledCase(**make_case().model_dump(), expected_class="H1")

    with pytest.raises(TypeError, match="to_input_case"):
        getattr(spies.coordinator, method)(labeled)

    assert spies.calls == (0, 0, 0)


# --- Contrato ---------------------------------------------------------------


@pytest.mark.parametrize(
    "changes, message",
    [
        ({"case_id": "OUTRO"}, "case_id"),
        ({"final_hypothesis": "H0"}, "final_hypothesis"),
        ({"agreement": "divergence"}, "agreement"),
    ],
)
def test_response_rejects_inconsistent_summary_fields(
    real_coordinator, changes: dict, message: str
) -> None:
    payload = real_coordinator.analyze(make_case()).model_dump()

    with pytest.raises(ValidationError, match=message):
        AgriculturalAnalysisResponse(**{**payload, **changes})


def test_response_rejects_individual_results_not_used_in_the_fusion(
    real_coordinator,
) -> None:
    payload = real_coordinator.analyze(make_case()).model_dump()
    other = real_coordinator.analyze_symbolic(make_case(temperature=25.0))

    with pytest.raises(ValidationError, match="fusão"):
        AgriculturalAnalysisResponse(**{**payload, "symbolic_result": other.model_dump()})


# --- Ciclo de execução ------------------------------------------------------


def test_analysis_does_not_retrain_or_read_files(
    real_coordinator: AnalysisCoordinator, monkeypatch: pytest.MonkeyPatch
) -> None:
    def forbidden(*args, **kwargs):
        raise AssertionError("acesso proibido durante a análise")

    monkeypatch.setattr(pathlib.Path, "read_text", forbidden)
    monkeypatch.setattr(pathlib.Path, "open", forbidden)
    monkeypatch.setattr(DiscreteBayesianEstimator, "fit", forbidden)

    assert real_coordinator.analyze(make_case()).final_hypothesis


def test_shared_coordinator_is_consistent_under_concurrent_calls(
    real_coordinator: AnalysisCoordinator, labeled_cases
) -> None:
    cases = [labeled.to_input_case() for labeled in labeled_cases]
    expected = [real_coordinator.analyze(case) for case in cases]

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(real_coordinator.analyze, cases * 3))

    assert results == expected * 3


def test_input_case_is_not_modified(real_coordinator) -> None:
    case = make_case()
    before = case.model_dump()

    real_coordinator.analyze(case)

    assert case.model_dump() == before


# --- Independência ----------------------------------------------------------


def test_coordinator_does_not_depend_on_the_http_layer() -> None:
    package_dir = Path(coordinator_package.__file__).parent

    for module in package_dir.glob("*.py"):
        source = module.read_text(encoding="utf-8")
        for name in ("import fastapi", "from fastapi", "starlette", "app.api"):
            assert name not in source, f"{module.name} referencia {name}"


def test_coordinator_does_not_implement_agent_logic() -> None:
    source = (Path(coordinator_package.__file__).parent / "coordinator.py").read_text(
        encoding="utf-8"
    )

    for name in ("fuse(", "discretize", "ALL_RULES", "VariableElimination"):
        assert name not in source
