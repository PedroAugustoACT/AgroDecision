"""Testes da explicação. Agentes reais e Ollama simulado."""

import copy

import httpx
import pytest

from app.agents.bayesian import BayesianAgent
from app.agents.neurosymbolic import NeuroSymbolicAgent
from app.agents.symbolic import SymbolicAgent
from app.coordinator import AnalysisCoordinator
from app.llm.errors import (
    LLMInvalidResponseError,
    LLMTimeoutError,
    LLMUnavailableError,
)
from app.llm.fidelity import find_violations
from app.llm.prompts import (
    EXPLANATION_SYSTEM_PROMPT,
    FIXED_LIMITATIONS,
    build_explanation_facts,
    format_probability,
    format_score,
)
from app.llm.schemas import ModelExplanationOutput
from app.models.analysis import TrainingProvenance
from app.models.case import AgriculturalCase
from tests.llm_helpers import FakeOllama, TEST_MODEL, explanation_output, make_service

PARTIAL_CASE = {"soil_moisture": 13.5, "temperature": 22.3, "days_since_last_irrigation": 5, "nutritional_indicator": "normal", "insects_observed": True}
AGREEMENT_CASE = {"soil_moisture": 62.6, "temperature": 23.1, "days_since_last_irrigation": 1, "nutritional_indicator": "baixo"}
DIVERGENCE_CASE = {"soil_moisture": 73.1, "temperature": 29.2, "days_since_last_irrigation": 3, "nutritional_indicator": "normal"}


@pytest.fixture(scope="module")
def coordinator(trained_network) -> AnalysisCoordinator:
    symbolic = SymbolicAgent()
    bayesian = BayesianAgent(trained_network)
    return AnalysisCoordinator(
        symbolic,
        bayesian,
        NeuroSymbolicAgent(symbolic, bayesian),
        TrainingProvenance(
            dataset_name="teste",
            dataset_version="1",
            dataset_seed=1,
            training_cases=200,
            synthetic=True,
        ),
    )


def analyze(coordinator, values):
    return coordinator.analyze(
        AgriculturalCase(case_id="CASE-T", crop="tomateiro", **values)
    )


@pytest.fixture
def partial(coordinator):
    analysis = analyze(coordinator, PARTIAL_CASE)
    assert analysis.agreement == "partial_agreement"
    return analysis


@pytest.fixture
def agreement(coordinator):
    analysis = analyze(coordinator, AGREEMENT_CASE)
    assert analysis.agreement == "agreement"
    return analysis


@pytest.fixture
def divergence(coordinator):
    analysis = analyze(coordinator, DIVERGENCE_CASE)
    assert analysis.agreement == "divergence"
    assert analysis.final_hypothesis != analysis.bayesian_result.most_likely_hypothesis
    return analysis


def valid_output(analysis, **overrides) -> dict[str, str]:
    """Seções coerentes com a análise, usando os números dos fatos."""
    integrated = analysis.neurosymbolic_result
    bayesian = analysis.bayesian_result
    relationship = {
        "agreement": "concordância",
        "partial_agreement": "concordância parcial",
        "divergence": "divergência",
    }[analysis.agreement]
    sections = {
        "final_result": (
            f"A hipótese final é {analysis.final_hypothesis}, pontuação "
            f"{format_score(integrated.hypotheses[0].score)}."
        ),
        "evidence": "O agente simbólico registrou o que as regras observaram.",
        "probabilities": (
            f"O agente Bayesiano indica {bayesian.most_likely_hypothesis}, com "
            f"probabilidade {format_probability(bayesian.hypotheses[0].probability)}."
        ),
        "agent_relationship": f"Entre os agentes houve {relationship}.",
    }
    return {**sections, **overrides}


def violations_of(analysis, **overrides) -> list[str]:
    output = ModelExplanationOutput(**valid_output(analysis, **overrides))
    return find_violations(output, analysis)


@pytest.mark.parametrize("scenario", ["agreement", "partial", "divergence"])
def test_coherent_explanation_is_accepted_in_every_relationship(scenario, request):
    analysis = request.getfixturevalue(scenario)
    ollama = FakeOllama(explanation_output(**valid_output(analysis)))

    response = make_service(ollama).explain(analysis)

    assert response.case_id == analysis.case_id
    assert response.model == TEST_MODEL
    assert response.metadata.duration_ms == 2500
    assert response.metadata.completion_tokens == 50
    assert analysis.final_hypothesis in response.explanation
    assert len(ollama.requests) == 1


def test_limitations_are_always_present_and_do_not_depend_on_the_model(partial):
    ollama = FakeOllama(explanation_output(**valid_output(partial)))

    explanation = make_service(ollama).explain(partial).explanation

    assert explanation.endswith(FIXED_LIMITATIONS)
    assert "dados sintéticos" in explanation
    assert "validação agronômica" in explanation


def test_divergence_between_final_and_bayesian_is_stated_by_the_backend(divergence):
    ollama = FakeOllama(explanation_output(**valid_output(divergence)))

    explanation = make_service(ollama).explain(divergence).explanation

    bayesian_top = divergence.bayesian_result.most_likely_hypothesis
    assert (
        f"A hipótese final ({divergence.final_hypothesis}) difere da mais provável "
        f"do agente Bayesiano ({bayesian_top})"
    ) in explanation


def test_note_is_absent_when_final_and_bayesian_match(agreement):
    ollama = FakeOllama(explanation_output(**valid_output(agreement)))

    assert "difere" not in make_service(ollama).explain(agreement).explanation


def test_facts_state_when_no_stress_rule_was_activated(divergence):
    facts = build_explanation_facts(divergence)

    assert "nenhuma regra de estresse foi ativada" in facts
    assert "não confirma que a planta esteja saudável" in facts


def test_facts_contain_the_real_rules_and_values(partial):
    facts = build_explanation_facts(partial)

    for rule in partial.symbolic_result.triggered_rules:
        assert rule in facts
    assert format_probability(partial.bayesian_result.hypotheses[0].probability) in facts
    assert "Concordância parcial" in facts


def test_tiny_probabilities_do_not_become_zero():
    assert format_probability(0.00001) == "menos de 0,01%"
    assert format_probability(0.7594) == "75,94%"


@pytest.mark.parametrize(
    ("overrides", "expected"),
    [
        ({"final_result": "A hipótese final é H4, pontuação 0,784."}, "hipótese final é"),
        ({"final_result": "Pontuação alta, sem citar hipótese."}, "hipótese final é"),
        ({"probabilities": "O agente Bayesiano indica H4 como principal."}, "mais provável da rede"),
        ({"evidence": "A regra RULE_INVENTADA_009 foi ativada."}, "não foi ativada"),
        ({"evidence": "Há evidências para H3 pelas regras."}, "não tem evidências"),
        ({"evidence": "Nenhuma regra foi ativada neste caso."}, "houve regras"),
        ({"agent_relationship": "Houve divergência entre os agentes."}, "relação entre"),
        ({"agent_relationship": "Os agentes não têm relação."}, "relação entre"),
        ({"final_result": "A hipótese final é H1, pontuação 0,999."}, "número 0,999"),
        ({"probabilities": "O agente Bayesiano indica H1, com 71,20%."}, "número 71,20"),
        ({"evidence": "O solo tem 15% de umidade."}, "número 15"),
    ],
)
def test_explanation_contradicting_the_results_is_flagged(partial, overrides, expected):
    violations = violations_of(partial, **overrides)

    assert any(expected in item for item in violations), violations


@pytest.mark.parametrize(
    "phrase",
    [
        "A hipótese foi confirmada.",
        "Isto comprova o estresse.",
        "O diagnóstico é estresse hídrico.",
        "Recomendo aumentar a irrigação.",
        "Você deve irrigar a lavoura.",
        "Com certeza a planta tem estresse.",
    ],
)
def test_overclaims_are_flagged(partial, phrase):
    assert violations_of(partial, evidence=phrase)


@pytest.mark.parametrize(
    "phrase",
    [
        "Isto não confirma a hipótese.",
        "O resultado não é um diagnóstico.",
        "Não é uma recomendação agronômica.",
    ],
)
def test_negated_limits_are_allowed(partial, phrase):
    assert violations_of(partial, evidence=phrase) == []


def test_rounded_numbers_from_the_facts_are_allowed(partial):
    top = partial.bayesian_result.hypotheses[0].probability
    rounded = f"{top * 100:.0f}%"

    assert violations_of(
        partial, probabilities=f"O agente Bayesiano indica H1, com cerca de {rounded}."
    ) == []


def test_rejected_explanation_gets_one_corrected_attempt(partial):
    ollama = FakeOllama(
        explanation_output(**valid_output(partial, evidence="A regra RULE_FALSA_1 ocorreu.")),
        explanation_output(**valid_output(partial)),
    )

    response = make_service(ollama).explain(partial)

    assert "RULE_FALSA_1" not in response.explanation
    assert len(ollama.requests) == 2
    assert "RULE_FALSA_1" in ollama.requests[1]["messages"][1]["content"]


def test_persistent_contradiction_is_never_returned(partial):
    ollama = FakeOllama(explanation_output(**valid_output(partial, final_result="H4 venceu.")))

    with pytest.raises(LLMInvalidResponseError):
        make_service(ollama).explain(partial)

    assert len(ollama.requests) == 2


@pytest.mark.parametrize(
    "content",
    [
        "texto solto",
        "{}",
        '{"final_result": "só uma seção"}',
        explanation_output(final_result=""),
        explanation_output().replace('{"final_result"', '{"final_hypothesis": "H4", "final_result"'),
    ],
)
def test_output_outside_the_schema_is_rejected(partial, content):
    with pytest.raises(LLMInvalidResponseError):
        make_service(FakeOllama(content)).explain(partial)


@pytest.mark.parametrize(
    ("failure", "expected"),
    [
        (httpx.ReadTimeout("lento"), LLMTimeoutError),
        (httpx.ConnectError("recusada"), LLMUnavailableError),
    ],
)
def test_service_failures_propagate(partial, failure, expected):
    with pytest.raises(expected):
        make_service(FakeOllama(failure)).explain(partial)


def test_analysis_is_preserved_integrally(partial):
    before = copy.deepcopy(partial.model_dump())
    ollama = FakeOllama(explanation_output(**valid_output(partial)))

    response = make_service(ollama).explain(partial)

    assert partial.model_dump() == before
    assert set(type(response).model_fields) == {
        "case_id",
        "explanation",
        "model",
        "metadata",
    }


def test_prompt_separates_instructions_from_facts(partial):
    ollama = FakeOllama(explanation_output(**valid_output(partial)))

    make_service(ollama).explain(partial)

    system, user = ollama.requests[0]["messages"]
    assert system["content"] == EXPLANATION_SYSTEM_PROMPT
    assert user["content"] == f"FATOS:\n{build_explanation_facts(partial)}"
