"""Ablação na base de casos curados, sem o LLM real."""

import pytest

from app.agents.bayesian import BayesianAgent
from app.evaluation.ablation import FAILURE
from app.evaluation.curated_ablation import (
    CONFIGURATIONS,
    NOT_APPLICABLE,
    configurations,
    evaluate,
    run_llm_steps,
)
from app.evaluation.curated_cases import load_curated_cases
from app.llm.errors import LLMUnavailableError

CASES = {case.case_id: case for case in load_curated_cases().cases}


@pytest.fixture(scope="module")
def bayesian(trained_network):
    return BayesianAgent(trained_network)


def perfect_extraction(report: str) -> dict:
    """Extrator falso: devolve os fatos do caso cujo relato foi recebido."""
    case = next(c for c in CASES.values() if c.report == report)
    return case.facts.model_dump()


def failing(_):
    raise LLMUnavailableError


def test_perfect_extraction_matches_the_form(bayesian) -> None:
    for case in CASES.values():
        answers = configurations(case, case.facts.model_dump(), "H0", bayesian)
        assert answers["completo"] == answers["sem_llm_extracao"], case.case_id
        assert answers["sem_agente_llm"] == answers["completo"]


def test_without_rules_follows_the_network_where_they_disagree(bayesian) -> None:
    answers = configurations(CASES["CUR-10"], CASES["CUR-10"].facts.model_dump(), "H0", bayesian)
    assert answers["completo"] == "H0"
    assert answers["sem_simbolico"] == "H1"
    assert answers["sem_bayesiano"] == "H0"


def test_vote_uses_the_llm_only_when_it_applies(bayesian) -> None:
    complete = CASES["CUR-10"]
    answers = configurations(complete, complete.facts.model_dump(), "H0", bayesian)
    assert answers["sem_neurosimbolico"] == "H0"  # regras e LLM contra a rede

    missing = CASES["CUR-13"]
    answers = configurations(missing, missing.facts.model_dump(), NOT_APPLICABLE, bayesian)
    assert answers["agente_llm_isolado"] == NOT_APPLICABLE
    assert answers["sem_neurosimbolico"] == "H1"


def test_llm_agent_is_not_applicable_to_missing_data_cases() -> None:
    extracted, llm_top = run_llm_steps(CASES["CUR-14"], perfect_extraction, lambda c: "H0")
    assert llm_top == NOT_APPLICABLE
    assert extracted["nutritional_indicator"] is None


def test_llm_failures_count_as_errors(bayesian) -> None:
    result = evaluate([CASES["CUR-02"]], bayesian, failing, failing)
    item = result["items"][0]
    for name in ("completo", "sem_simbolico", "sem_bayesiano", "agente_llm_isolado"):
        assert item["answers"][name] == FAILURE
        assert item["correct"][name] is False
    assert item["correct"]["sem_llm_extracao"] is True


def test_summary_covers_every_configuration(bayesian) -> None:
    result = evaluate(list(CASES.values()), bayesian, perfect_extraction, lambda c: "H0")
    summary = result["summary"]
    assert tuple(summary) == CONFIGURATIONS
    assert summary["completo"]["correct"] == 17
    assert summary["sem_simbolico"]["correct"] == 14
    assert summary["agente_llm_isolado"]["evaluated"] == 12
    assert summary["sem_agente_llm"]["changed_predictions"] == []
