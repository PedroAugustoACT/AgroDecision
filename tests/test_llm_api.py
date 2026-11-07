"""Testes dos endpoints de LLM e do isolamento dos agentes. Ollama simulado."""

import ast
from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.llm.client import OllamaClient
from app.llm.schemas import MAX_REPORT_LENGTH
from app.llm.service import LLMService
from app.main import app
from tests.llm_helpers import (
    FakeOllama,
    TEST_MODEL,
    claim,
    explanation_output,
    extraction_output,
    make_service,
    make_settings,
)

ROOT = Path(__file__).resolve().parents[1]
EXTRACT = "/cases/extract"
EXPLAIN = "/cases/explain"
ANALYZE = "/cases/analyze"
CASE = {
    "case_id": "CASE-001",
    "crop": "tomateiro",
    "soil_moisture": 13.5,
    "temperature": 22.3,
    "days_since_last_irrigation": 5,
    "nutritional_indicator": "normal",
    "insects_observed": True,
    "spots_observed": False,
}


class FailingCoordinator:
    """Falha se qualquer agente for executado."""

    def __getattr__(self, name):
        raise AssertionError(f"coordenador acionado: {name}")


@pytest.fixture(scope="module")
def client() -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def use_ollama(client):
    """Troca o serviço da aplicação por um com Ollama simulado."""
    original = app.state.llm_service

    def install(ollama) -> FakeOllama:
        app.state.llm_service = make_service(ollama)
        return ollama

    yield install
    app.state.llm_service = original


@pytest.fixture
def no_agents(client):
    original = app.state.coordinator
    app.state.coordinator = FailingCoordinator()
    yield
    app.state.coordinator = original


@pytest.fixture(scope="module")
def analysis(client) -> dict:
    return client.post(ANALYZE, json=CASE).json()


def coherent_explanation(analysis: dict) -> str:
    score = analysis["neurosymbolic_result"]["hypotheses"][0]["score"]
    probability = analysis["bayesian_result"]["hypotheses"][0]["probability"]
    return explanation_output(
        final_result=(
            f"A hipótese final é {analysis['final_hypothesis']}, "
            f"pontuação {score:.3f}.".replace("0.", "0,")
        ),
        probabilities=(
            f"O agente Bayesiano indica {analysis['final_hypothesis']}, "
            f"com {probability * 100:.2f}%.".replace(".", ",", 1)
        ),
    )


def test_extract_returns_all_fields_for_review(client, use_ollama, no_agents):
    use_ollama(
        FakeOllama(
            extraction_output(
                soil_moisture=claim(None, "O solo está seco"),
                days_since_last_irrigation=claim(
                    4, "faz quatro dias que não realizo irrigação"
                ),
            )
        )
    )

    response = client.post(
        EXTRACT,
        json={"text": "O solo está seco e faz quatro dias que não realizo irrigação."},
    )

    assert response.status_code == 200
    assert response.json() == {
        "extracted_data": {
            "soil_moisture": None,
            "temperature": None,
            "days_since_last_irrigation": 4,
            "nutritional_indicator": None,
            "insects_observed": None,
            "spots_observed": None,
        },
        "field_sources": {
            "soil_moisture": {
                "status": "needs_confirmation",
                "source_text": "O solo está seco",
                "note": "O relato menciona este dado, mas sem um valor que possa ser usado.",
            },
            "temperature": {"status": "not_reported", "source_text": None, "note": None},
            "days_since_last_irrigation": {
                "status": "identified",
                "source_text": "faz quatro dias que não realizo irrigação",
                "note": None,
            },
            "nutritional_indicator": {
                "status": "not_reported",
                "source_text": None,
                "note": None,
            },
            "insects_observed": {"status": "not_reported", "source_text": None, "note": None},
            "spots_observed": {"status": "not_reported", "source_text": None, "note": None},
        },
        "model": TEST_MODEL,
    }


@pytest.mark.parametrize(
    "body",
    [
        {"text": ""},
        {"text": "   \n "},
        {"text": "x" * (MAX_REPORT_LENGTH + 1)},
        {"text": 123},
        {},
        {"text": "ok", "case_id": "X"},
    ],
)
def test_extract_rejects_invalid_input_without_calling_the_model(client, use_ollama, body):
    ollama = use_ollama(FakeOllama(extraction_output()))

    response = client.post(EXTRACT, json=body)

    assert response.status_code == 422
    assert ollama.requests == []


def test_extract_accepts_the_maximum_length(client, use_ollama):
    use_ollama(FakeOllama(extraction_output()))

    response = client.post(EXTRACT, json={"text": "x" * MAX_REPORT_LENGTH})

    assert response.status_code == 200


FAILURES = [
    (httpx.ConnectError("recusada"), 503, "llm_unavailable"),
    (httpx.ReadTimeout("lento"), 504, "llm_timeout"),
    (httpx.Response(404, json={"error": "not found"}), 503, "llm_model_not_found"),
    (httpx.Response(500, json={"error": "x"}), 503, "llm_unavailable"),
    ("não é json", 502, "llm_invalid_response"),
]


@pytest.mark.parametrize(("failure", "status", "code"), FAILURES)
def test_extract_failures_are_controlled(client, use_ollama, failure, status, code):
    use_ollama(FakeOllama(failure))

    response = client.post(EXTRACT, json={"text": "O solo está seco."})

    assert response.status_code == status
    assert response.json()["code"] == code
    assert set(response.json()) == {"detail", "code"}


@pytest.mark.parametrize(("failure", "status", "code"), FAILURES)
def test_explain_failures_are_controlled(
    client, use_ollama, analysis, failure, status, code
):
    use_ollama(FakeOllama(failure))

    response = client.post(EXPLAIN, json=analysis)

    assert response.status_code == status
    assert response.json()["code"] == code


def test_failures_keep_cors_headers_for_the_frontend(client, use_ollama):
    use_ollama(FakeOllama(httpx.ConnectError("recusada")))

    response = client.post(
        EXTRACT,
        json={"text": "O solo está seco."},
        headers={"Origin": "http://localhost:5173"},
    )

    assert response.status_code == 503
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_explain_does_not_run_the_agents(client, use_ollama, analysis, no_agents):
    ollama = use_ollama(FakeOllama(coherent_explanation(analysis)))

    response = client.post(EXPLAIN, json=analysis)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["case_id"] == analysis["case_id"]
    assert body["model"] == TEST_MODEL
    assert body["explanation"]
    assert body["metadata"]["attempts"] == 1
    assert set(body["metadata"]) == {
        "attempts",
        "duration_ms",
        "prompt_tokens",
        "completion_tokens",
    }
    assert len(ollama.requests) == 1


def test_explain_response_does_not_repeat_agent_results(client, use_ollama, analysis):
    use_ollama(FakeOllama(coherent_explanation(analysis)))

    body = client.post(EXPLAIN, json=analysis).json()

    assert set(body) == {"case_id", "explanation", "model", "metadata"}


@pytest.mark.parametrize(
    "tamper",
    [
        lambda body: body.update(final_hypothesis="H4"),
        lambda body: body.update(agreement="divergence"),
        lambda body: body.pop("disclaimer"),
        lambda body: body.update(extra="x"),
    ],
)
def test_explain_rejects_inconsistent_analysis(client, use_ollama, analysis, tamper):
    ollama = use_ollama(FakeOllama(explanation_output()))
    body = {**analysis}
    tamper(body)

    response = client.post(EXPLAIN, json=body)

    assert response.status_code == 422
    assert ollama.requests == []


def test_invalid_explanation_is_not_presented(client, use_ollama, analysis):
    use_ollama(FakeOllama(explanation_output(final_result="H4 é a resposta.")))

    response = client.post(EXPLAIN, json=analysis)

    assert response.status_code == 502
    assert "explanation" not in response.json()


def test_disabled_integration_answers_503_and_keeps_analysis(client, use_ollama):
    original = app.state.llm_service
    app.state.llm_service = None
    try:
        extraction = client.post(EXTRACT, json={"text": "O solo está seco."})
        analysis_response = client.post(ANALYZE, json=CASE)
        status = client.get("/health/llm")
    finally:
        app.state.llm_service = original

    assert extraction.status_code == 503
    assert extraction.json()["code"] == "llm_disabled"
    assert analysis_response.status_code == 200
    assert status.json() == {"status": "disabled", "model": None}


@pytest.mark.parametrize(
    ("ollama", "expected"),
    [
        (FakeOllama(httpx.Response(200, json={"models": [{"name": TEST_MODEL}]})), "available"),
        (FakeOllama(httpx.Response(200, json={"models": []})), "model_not_found"),
        (FakeOllama(httpx.ConnectError("recusada")), "unavailable"),
    ],
)
def test_llm_status_is_a_separate_diagnostic(client, use_ollama, ollama, expected):
    use_ollama(ollama)

    response = client.get("/health/llm")

    assert response.status_code == 200
    assert response.json() == {"status": expected, "model": TEST_MODEL}


class TestAgentIsolation:
    @pytest.fixture
    def ollama_down(self, use_ollama):
        return use_ollama(FakeOllama(httpx.ConnectError("recusada")))

    def test_analysis_works_with_ollama_down_and_never_calls_it(self, client, ollama_down):
        response = client.post(ANALYZE, json=CASE)

        assert response.status_code == 200
        assert response.json()["final_hypothesis"] == "H1"
        assert ollama_down.requests == []

    @pytest.mark.parametrize("path", ["/health", "/health/ready"])
    def test_health_does_not_depend_on_ollama(self, client, ollama_down, path):
        response = client.get(path)

        assert response.status_code == 200
        assert ollama_down.requests == []

    def test_startup_does_not_contact_ollama(self, monkeypatch):
        calls = []

        def record(self, *args, **kwargs):
            calls.append(args)
            raise AssertionError("o Ollama não deve ser chamado na inicialização")

        monkeypatch.setattr(OllamaClient, "_request", record)
        with TestClient(app) as test_client:
            assert test_client.get("/health/ready").status_code == 200

        assert calls == []

    def test_invalid_llm_configuration_does_not_stop_the_api(self, monkeypatch, caplog):
        monkeypatch.setenv("OLLAMA_BASE_URL", "https://externo.example.com")

        with TestClient(app) as test_client:
            ready = test_client.get("/health/ready")
            extraction = test_client.post(EXTRACT, json={"text": "Solo seco."})

        assert ready.status_code == 200
        assert extraction.json()["code"] == "llm_disabled"
        assert "Configuração do LLM inválida" in caplog.text

    def test_disabled_setting_does_not_create_the_service(self, monkeypatch):
        monkeypatch.setenv("OLLAMA_ENABLED", "false")

        with TestClient(app) as test_client:
            assert test_client.get("/health/llm").json()["status"] == "disabled"
            assert test_client.post(ANALYZE, json=CASE).status_code == 200

    @pytest.mark.parametrize(
        "package",
        [
            "app/agents/symbolic",
            "app/agents/bayesian",
            "app/agents/neurosymbolic/agent.py",
            "app/agents/neurosymbolic/fusion.py",
            "app/models",
            "app/data",
        ],
    )
    def test_deterministic_agents_do_not_import_the_llm_layer(self, package):
        target = ROOT / package
        paths = [target] if target.is_file() else target.rglob("*.py")
        for path in paths:
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                names = []
                if isinstance(node, ast.Import):
                    names = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom):
                    names = [node.module or ""]
                assert not any(name.startswith("app.llm") for name in names), path

    def test_llm_layer_does_not_import_agents_or_coordinator(self):
        for path in (ROOT / "app/llm").rglob("*.py"):
            source = path.read_text(encoding="utf-8")
            assert "app.agents" not in source, path
            assert "app.coordinator" not in source, path


def test_service_builder_uses_only_the_settings():
    service = LLMService(OllamaClient(make_settings(model="outro:1b")))

    assert service._client.model == "outro:1b"
