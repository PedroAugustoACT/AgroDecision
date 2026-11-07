import logging
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.agents.bayesian import train_network
from app.coordinator import AgentExecutionError, AnalysisCoordinator
from app.main import app
from app.models.agent import AgentResult, BayesianResult
from app.models.analysis import AgriculturalAnalysisResponse, TrainingProvenance
from app.models.case import AgriculturalCase
from app.models.neurosymbolic import NeuroSymbolicResult

FULL = "/cases/analyze"
SYMBOLIC = "/cases/analyze/symbolic"
BAYESIAN = "/cases/analyze/bayesian"
NEUROSYMBOLIC = "/cases/analyze/neurosymbolic"
ANALYSIS_PATHS = [FULL, SYMBOLIC, BAYESIAN, NEUROSYMBOLIC]

INTERNAL_DETAIL = r"C:\interno\segredo.json"


def make_case(**overrides) -> dict:
    case = {
        "case_id": "CASE-001",
        "crop": "tomateiro",
        "soil_moisture": 20,
        "temperature": 38,
        "days_since_last_irrigation": 6,
        "nutritional_indicator": "normal",
        "insects_observed": False,
        "spots_observed": False,
    }
    case.update(overrides)
    return case


def assert_rejected(response, field: str) -> None:
    assert response.status_code == 422
    locations = [error["loc"] for error in response.json()["detail"]]
    assert any(field in location for location in locations)


class FakeCoordinator:
    """Coordenador falso que registra as chamadas ou levanta um erro definido."""

    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.calls = 0

    def _call(self, case):
        self.calls += 1
        raise self.error or AssertionError("nenhum agente deveria ser executado")

    analyze = analyze_symbolic = analyze_bayesian = analyze_neurosymbolic = _call


@pytest.fixture(scope="module")
def client() -> Iterator[TestClient]:
    """Cliente com ciclo de vida real: treina a rede e usa os agentes reais."""
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def use_coordinator(monkeypatch: pytest.MonkeyPatch):
    """Substitui o coordenador da aplicação e devolve um cliente sem ``lifespan``."""

    def install(coordinator) -> TestClient:
        monkeypatch.setattr(app.state, "coordinator", coordinator, raising=False)
        return TestClient(app, raise_server_exceptions=False)

    return install


# --- Saúde ------------------------------------------------------------------


def test_health_keeps_its_contract(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readiness_reports_initialized_agents(client: TestClient) -> None:
    response = client.get("/health/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ready"}


# --- Análises com os agentes reais ------------------------------------------


def test_full_analysis_returns_the_consolidated_contract(client: TestClient) -> None:
    response = client.post(FULL, json=make_case())

    assert response.status_code == 200
    body = response.json()
    result = AgriculturalAnalysisResponse.model_validate(body)
    assert result.case_id == "CASE-001"
    assert result.crop == "tomateiro"
    assert result.symbolic_result.hypotheses == ["H1", "H2"]
    assert result.bayesian_result.most_likely_hypothesis == "H2"
    assert result.final_hypothesis == "H2"
    assert result.agreement == "partial_agreement"
    assert body["traceability"] == {
        "coordinator_version": "1.0.0",
        "bayesian_training": {
            "dataset_name": "tomato_cases",
            "dataset_version": "1.0",
            "dataset_seed": 42,
            "training_cases": 200,
            "synthetic": True,
        },
    }
    assert "sintético" in body["disclaimer"]


def test_symbolic_analysis_returns_hypotheses_and_evidences(client: TestClient) -> None:
    response = client.post(SYMBOLIC, json=make_case())

    assert response.status_code == 200
    result = AgentResult.model_validate(response.json())
    assert result.hypotheses == ["H1", "H2"]
    assert result.triggered_rules == ["RULE_WATER_001", "RULE_THERMAL_001"]
    assert result.evidences[0].observed_values == {
        "soil_moisture": 20.0,
        "days_since_last_irrigation": 6,
    }


def test_bayesian_analysis_returns_the_five_probabilities(client: TestClient) -> None:
    response = client.post(BAYESIAN, json=make_case())

    assert response.status_code == 200
    result = BayesianResult.model_validate(response.json())
    assert {item.hypothesis for item in result.hypotheses} == {
        "H0",
        "H1",
        "H2",
        "H3",
        "H4",
    }
    assert sum(item.probability for item in result.hypotheses) == pytest.approx(1.0)


def test_neurosymbolic_analysis_preserves_the_composing_results(
    client: TestClient,
) -> None:
    response = client.post(NEUROSYMBOLIC, json=make_case())

    assert response.status_code == 200
    result = NeuroSymbolicResult.model_validate(response.json())
    assert result.most_likely_hypothesis == "H2"
    assert result.symbolic_result.hypotheses == ["H1", "H2"]
    assert result.bayesian_result.agent_name == "bayesian"


def test_all_endpoints_agree_on_the_same_case(client: TestClient) -> None:
    payload = make_case()

    full = client.post(FULL, json=payload).json()

    assert full["symbolic_result"] == client.post(SYMBOLIC, json=payload).json()
    assert full["bayesian_result"] == client.post(BAYESIAN, json=payload).json()
    assert (
        full["neurosymbolic_result"] == client.post(NEUROSYMBOLIC, json=payload).json()
    )


def test_response_matches_the_coordinator_result(client: TestClient) -> None:
    payload = make_case()
    case = AgriculturalCase.model_validate(payload)

    response = client.post(FULL, json=payload)

    expected = app.state.coordinator.analyze(case)
    assert response.json() == expected.model_dump(mode="json")


@pytest.mark.parametrize("path", ANALYSIS_PATHS)
def test_optional_booleans_default_to_false(client: TestClient, path: str) -> None:
    payload = make_case()
    del payload["insects_observed"]
    del payload["spots_observed"]

    assert client.post(path, json=payload).status_code == 200


@pytest.mark.parametrize("path", ANALYSIS_PATHS)
def test_responses_do_not_expose_local_paths(client: TestClient, path: str) -> None:
    text = client.post(path, json=make_case()).text

    assert "tomato_cases.json" not in text
    assert "\\\\" not in text
    assert "expected_class" not in text


# --- Validação --------------------------------------------------------------


@pytest.fixture
def validation_client(use_coordinator) -> Iterator[TestClient]:
    """Cliente cujo coordenador falha se algum agente chegar a ser executado."""
    coordinator = FakeCoordinator()
    yield use_coordinator(coordinator)
    assert coordinator.calls == 0


@pytest.mark.parametrize("path", ANALYSIS_PATHS)
def test_expected_class_is_rejected(validation_client: TestClient, path: str) -> None:
    response = validation_client.post(path, json=make_case(expected_class="H1"))

    assert_rejected(response, "expected_class")


@pytest.mark.parametrize("path", ANALYSIS_PATHS)
@pytest.mark.parametrize(
    "field, value",
    [
        ("soil_moisture", "25"),
        ("temperature", "quente"),
        ("days_since_last_irrigation", 1.5),
        ("days_since_last_irrigation", "3"),
        ("insects_observed", "true"),
        ("spots_observed", 1),
        ("case_id", 123),
    ],
)
def test_invalid_types_are_rejected(
    validation_client: TestClient, path: str, field: str, value: object
) -> None:
    response = validation_client.post(path, json=make_case(**{field: value}))

    assert_rejected(response, field)


@pytest.mark.parametrize("path", ANALYSIS_PATHS)
@pytest.mark.parametrize(
    "field, value",
    [
        ("soil_moisture", -0.1),
        ("soil_moisture", 100.1),
        ("temperature", -10.1),
        ("temperature", 60.1),
        ("days_since_last_irrigation", -1),
        ("nutritional_indicator", "medio"),
        ("crop", "milho"),
        ("case_id", "   "),
    ],
)
def test_out_of_bounds_values_are_rejected(
    validation_client: TestClient, path: str, field: str, value: object
) -> None:
    response = validation_client.post(path, json=make_case(**{field: value}))

    assert_rejected(response, field)


@pytest.mark.parametrize("path", ANALYSIS_PATHS)
def test_unknown_field_is_rejected(validation_client: TestClient, path: str) -> None:
    assert_rejected(validation_client.post(path, json=make_case(ph=6.5)), "ph")


@pytest.mark.parametrize("path", ANALYSIS_PATHS)
def test_missing_field_is_rejected(validation_client: TestClient, path: str) -> None:
    payload = make_case()
    del payload["soil_moisture"]

    assert_rejected(validation_client.post(path, json=payload), "soil_moisture")


# --- Aplicação não inicializada ---------------------------------------------


@pytest.mark.parametrize("path", ANALYSIS_PATHS)
def test_analysis_is_unavailable_without_initialization(
    use_coordinator, path: str
) -> None:
    response = use_coordinator(None).post(path, json=make_case())

    assert response.status_code == 503
    assert response.json() == {
        "detail": "Serviço de análise indisponível: agentes não inicializados."
    }


def test_liveness_and_validation_work_without_initialization(use_coordinator) -> None:
    client = use_coordinator(None)

    assert client.get("/health").status_code == 200
    assert client.get("/health/ready").status_code == 503
    assert client.post("/cases/validate", json=make_case()).status_code == 200


# --- Falhas de execução -----------------------------------------------------


@pytest.mark.parametrize("path", ANALYSIS_PATHS)
def test_agent_failure_returns_controlled_500(use_coordinator, path: str) -> None:
    error = AgentExecutionError("bayesian")
    error.__cause__ = RuntimeError(INTERNAL_DETAIL)

    response = use_coordinator(FakeCoordinator(error)).post(path, json=make_case())

    assert response.status_code == 500
    assert response.json() == {"detail": "Falha na execução do agente bayesian."}


@pytest.mark.parametrize("path", ANALYSIS_PATHS)
def test_unexpected_error_returns_controlled_500_and_is_logged(
    use_coordinator, path: str, caplog: pytest.LogCaptureFixture
) -> None:
    coordinator = FakeCoordinator(KeyError(INTERNAL_DETAIL))

    with caplog.at_level(logging.ERROR):
        response = use_coordinator(coordinator).post(path, json=make_case())

    assert response.status_code == 500
    assert response.json() == {"detail": "Erro interno inesperado."}
    assert "segredo" not in response.text
    assert "segredo" in caplog.text


def test_failure_of_real_agent_reaches_the_client_as_500(
    use_coordinator, caplog: pytest.LogCaptureFixture
) -> None:
    class FailingAgent:
        def analyze(self, case):
            raise RuntimeError(INTERNAL_DETAIL)

    training = TrainingProvenance(
        dataset_name="tomato_cases",
        dataset_version="1.0",
        dataset_seed=42,
        training_cases=200,
        synthetic=True,
    )
    failing = FailingAgent()
    coordinator = AnalysisCoordinator(failing, failing, failing, training)  # type: ignore[arg-type]

    with caplog.at_level(logging.ERROR):
        response = use_coordinator(coordinator).post(FULL, json=make_case())

    assert response.status_code == 500
    assert response.json() == {"detail": "Falha na execução do agente neurosymbolic."}
    assert "segredo" in caplog.text


# --- Ciclo de vida ----------------------------------------------------------


def test_lifespan_trains_once_for_many_requests(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    trainings: list[int] = []

    def counting_train(cases):
        trainings.append(len(cases))
        return train_network(cases)

    monkeypatch.setattr("app.coordinator.factory.train_network", counting_train)

    with TestClient(app) as client:
        coordinator = app.state.coordinator
        for path in ANALYSIS_PATHS * 3:
            assert client.post(path, json=make_case()).status_code == 200
        assert app.state.coordinator is coordinator

    assert trainings == [200]


def test_shutdown_releases_the_coordinator_and_restart_initializes_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    trainings: list[int] = []

    def counting_train(cases):
        trainings.append(len(cases))
        return train_network(cases)

    monkeypatch.setattr("app.coordinator.factory.train_network", counting_train)
    previous = getattr(app.state, "coordinator", None)

    try:
        with TestClient(app) as client:
            assert client.get("/health/ready").status_code == 200
        assert app.state.coordinator is None

        unavailable = TestClient(app).post(FULL, json=make_case())
        assert unavailable.status_code == 503

        with TestClient(app) as client:
            assert client.post(FULL, json=make_case()).status_code == 200
        assert len(trainings) == 2
    finally:
        app.state.coordinator = previous


@pytest.mark.parametrize(
    "target",
    ["app.coordinator.factory.load_dataset", "app.coordinator.factory.train_network"],
)
def test_initialization_failure_blocks_analyses_and_is_logged(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, target: str
) -> None:
    def failing(*args, **kwargs):
        raise RuntimeError(INTERNAL_DETAIL)

    monkeypatch.setattr(target, failing)
    previous = getattr(app.state, "coordinator", None)

    try:
        with caplog.at_level(logging.ERROR), TestClient(app) as client:
            assert app.state.coordinator is None
            assert client.get("/health").status_code == 200
            assert client.get("/health/ready").status_code == 503
            for path in ANALYSIS_PATHS:
                response = client.post(path, json=make_case())
                assert response.status_code == 503
                assert "segredo" not in response.text
    finally:
        app.state.coordinator = previous

    assert "Falha ao inicializar os agentes" in caplog.text
    assert "segredo" in caplog.text


# --- OpenAPI ----------------------------------------------------------------


@pytest.mark.parametrize(
    "path, schema",
    [
        (FULL, "AgriculturalAnalysisResponse"),
        (SYMBOLIC, "AgentResult"),
        (BAYESIAN, "BayesianResult"),
        (NEUROSYMBOLIC, "NeuroSymbolicResult"),
    ],
)
def test_openapi_documents_typed_contracts(path: str, schema: str) -> None:
    operation = app.openapi()["paths"][path]["post"]

    def ref(status: str) -> str:
        content = operation["responses"][status]["content"]["application/json"]
        return content["schema"]["$ref"].rsplit("/", 1)[-1]

    assert ref("200") == schema
    assert ref("500") == "ErrorResponse"
    assert ref("503") == "ErrorResponse"
    assert "422" in operation["responses"]
    body = operation["requestBody"]["content"]["application/json"]["schema"]
    assert body["$ref"].rsplit("/", 1)[-1] == "AgriculturalCase"


def test_openapi_does_not_expose_the_label() -> None:
    document = app.openapi()

    assert "LabeledCase" not in document["components"]["schemas"]
    assert "expected_class" not in str(document)
