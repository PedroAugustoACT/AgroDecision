"""Testes com o Ollama REAL. Opcionais e fora da execução comum.

Para executar, com o Ollama ligado e o modelo instalado:

    $env:RUN_OLLAMA_TESTS = "1"; python -m pytest tests/test_llm_ollama_integration.py -v

Sem a variável, ou se o modelo não estiver disponível, os testes são ignorados.
Nenhum modelo é baixado.
"""

import os
from collections.abc import Iterator

import pytest

from app.agents.llm import LLMAgent, load_protocols
from app.coordinator import build_coordinator
from app.llm.client import OllamaClient
from app.llm.config import OllamaSettings
from app.llm.prompts import FIXED_LIMITATIONS
from app.llm.service import LLMService
from app.models.case import AgriculturalCase

pytestmark = [
    pytest.mark.ollama,
    pytest.mark.skipif(
        os.environ.get("RUN_OLLAMA_TESTS") != "1",
        reason="defina RUN_OLLAMA_TESTS=1 para usar o Ollama real",
    ),
]


@pytest.fixture(scope="module")
def service() -> Iterator[LLMService]:
    real_service = LLMService(OllamaClient(OllamaSettings(timeout_seconds=120)))
    status = real_service.status()
    if status.status != "available":
        pytest.skip(f"Ollama ou modelo indisponível: {status.status}")
    yield real_service
    real_service.close()


def test_real_model_extracts_explicit_values(service):
    response = service.extract(
        "A umidade do solo está em 35%. Faz quatro dias que não realizo irrigação."
    )

    assert response.extracted_data.soil_moisture == 35
    assert response.extracted_data.days_since_last_irrigation == 4


def test_real_model_output_does_not_invent_a_percentage(service):
    response = service.extract("O solo está muito seco.")

    assert response.extracted_data.soil_moisture is None
    assert response.extracted_data.insects_observed is None
    assert response.extracted_data.spots_observed is None


def test_real_model_explanation_passes_the_fidelity_check(service):
    analysis = build_coordinator().analyze(
        AgriculturalCase(
            case_id="CASE-REAL",
            crop="tomateiro",
            soil_moisture=13.5,
            temperature=22.3,
            days_since_last_irrigation=5,
            nutritional_indicator="normal",
            insects_observed=True,
        )
    )
    before = analysis.model_dump()

    response = service.explain(analysis)

    assert analysis.final_hypothesis in response.explanation
    assert response.explanation.endswith(FIXED_LIMITATIONS)
    assert analysis.model_dump() == before


def test_real_llm_agent_returns_a_verified_citation(service):
    agent = LLMAgent(service.client, load_protocols())
    case = AgriculturalCase(
        case_id="CASE-REAL",
        crop="tomateiro",
        soil_moisture=55,
        temperature=40,
        days_since_last_irrigation=1,
        nutritional_indicator="normal",
    )

    result = agent.analyze(case)

    known = {
        criterion.criterion_id
        for protocol in load_protocols().protocols
        for criterion in protocol.criteria
    }
    assert {item.citation.criterion_id for item in result.assessments} <= known


def test_real_report_analysis_leaves_missing_facts_undetermined(service):
    coordinator = build_coordinator(llm_service=service)

    result = coordinator.analyze_report("A umidade do solo está em 20%.")

    statuses = {item.rule_id: item.status for item in result.rule_assessments}
    assert statuses["RULE_WATER_001"] == "undetermined"
    assert "days_since_last_irrigation" in result.decisive_fields
