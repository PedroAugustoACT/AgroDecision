"""Base de casos curados: requisitos mínimos, coerência do gabarito e discordâncias."""

from collections import Counter

import pytest
from pydantic import ValidationError

from app.agents.bayesian import BayesianAgent
from app.agents.llm import load_protocols
from app.evaluation.curated_cases import (
    evaluate_case,
    find_disagreements,
    load_curated_cases,
    read_protocols,
)
from app.models.curated import CuratedCase

CASES = load_curated_cases().cases


@pytest.fixture(scope="module")
def base():
    return load_curated_cases()


@pytest.fixture(scope="module")
def protocols():
    return load_protocols()


@pytest.fixture(scope="module")
def results(base, trained_network):
    bayesian = BayesianAgent(trained_network)
    return {case.case_id: evaluate_case(case, bayesian) for case in base.cases}


def test_base_has_minimum_size_and_every_category(base) -> None:
    assert len(base.cases) >= 10
    counts = Counter(case.category for case in base.cases)
    assert set(counts) == {"facil", "ambiguo", "dados_faltantes"}
    assert all(count >= 3 for count in counts.values())


def test_base_is_synthetic_and_points_to_the_protocols(base, protocols) -> None:
    assert base.metadata.synthetic is True
    assert base.metadata.protocols_version == protocols.metadata.version
    assert protocols.metadata.synthetic is True
    assert "sintéticos" in protocols.metadata.description.lower()
    assert "especificação" in protocols.metadata.source.lower()


def test_every_stress_hypothesis_is_expected_in_some_easy_case(base) -> None:
    easy = {
        hypothesis
        for case in base.cases
        if case.category == "facil"
        for hypothesis in case.gabarito.accepted_hypotheses
    }
    assert easy == {"H0", "H1", "H2", "H3", "H4"}


def test_gabarito_cites_every_protocol_criterion(base, protocols) -> None:
    criteria = {c.criterion_id for p in protocols.protocols for c in p.criteria}
    for case in base.cases:
        assert set(case.gabarito.criteria) == criteria, case.case_id


@pytest.mark.parametrize("case", CASES, ids=lambda case: case.case_id)
def test_gabarito_matches_the_protocol_reading(protocols, case) -> None:
    """O gabarito foi escrito à mão; aqui ele é conferido contra os critérios."""
    facts = case.facts.model_dump()
    assert read_protocols(facts, protocols) == case.gabarito.criteria

    by_criterion = {
        c.criterion_id: p.hypothesis for p in protocols.protocols for c in p.criteria
    }
    met = {by_criterion[c] for c, s in case.gabarito.criteria.items() if s == "atendido"}
    open_ = {
        by_criterion[c] for c, s in case.gabarito.criteria.items() if s == "indeterminado"
    }
    assert set(case.gabarito.accepted_hypotheses) == (met or open_)


def test_missing_data_cases_have_null_facts_and_others_do_not(base) -> None:
    for case in base.cases:
        assert bool(case.missing_fields) == (case.category == "dados_faltantes")
        assert set(case.gabarito.decisive_missing_fields) <= set(case.missing_fields)


def test_missing_data_cases_cover_decisive_and_irrelevant_gaps(base) -> None:
    missing = [case for case in base.cases if case.category == "dados_faltantes"]
    assert any(case.gabarito.decisive_missing_fields for case in missing)
    assert any(not case.gabarito.decisive_missing_fields for case in missing)


def test_at_least_two_cases_have_a_documented_disagreement(base, results) -> None:
    flagged = [case for case in base.cases if case.expected_disagreement]
    assert len(flagged) >= 2
    for case in flagged:
        a, b = case.expected_disagreement.agents[:2]
        assert f"{a} x {b}" in results[case.case_id]["disagreements"], case.case_id


def test_only_flagged_cases_disagree_among_deterministic_agents(base, results) -> None:
    for case in base.cases:
        assert bool(results[case.case_id]["disagreements"]) == bool(
            case.expected_disagreement
        ), case.case_id


def test_neurosymbolic_flags_the_decisive_missing_fields(base, results) -> None:
    for case in base.cases:
        assert results[case.case_id]["decisive_fields_match"], case.case_id


def test_rules_and_neurosymbolic_agree_with_gabarito(results) -> None:
    for result in results.values():
        assert result["correct"]["regras"], result["case_id"]
        assert result["correct"]["neurosimbolico"], result["case_id"]


def test_rules_answer_with_several_hypotheses_counts_one_disagreement_per_agent() -> None:
    answers = {"regras": ["H1", "H2"], "bayesiano": "H2", "neurosimbolico": "H2",
               "llm": None, "neurosimbolico_relato": None}
    assert find_disagreements(answers) == []

    answers["llm"] = "H0"
    assert find_disagreements(answers) == [
        "regras x llm",
        "bayesiano x llm",
        "neurosimbolico x llm",
    ]


def test_case_category_must_match_missing_facts(base) -> None:
    data = base.cases[0].model_dump()
    data["facts"]["temperature"] = None
    with pytest.raises(ValidationError):
        CuratedCase.model_validate(data)
