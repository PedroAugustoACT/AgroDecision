"""Testes da ablação, sem o LLM real."""

import csv
from pathlib import Path

import pytest

from app.evaluation.ablation import (
    FAILURE,
    compare_with_reference,
    evaluate_without_llm,
    majority_vote,
    render_report,
    rules_top1,
    score,
    select_sample,
)
from app.evaluation.cross_validation import stratified_folds
from app.models.case import AgriculturalCase

METRICS_PATH = Path(__file__).resolve().parents[1] / "data/evaluation/metrics_overall.csv"


def make_case(**overrides) -> AgriculturalCase:
    values = {
        "soil_moisture": 27.5,
        "temperature": 31,
        "days_since_last_irrigation": 4,
        "nutritional_indicator": "normal",
        "insects_observed": False,
        "spots_observed": True,
        **overrides,
    }
    return AgriculturalCase(case_id="C", crop="tomateiro", **values)


def test_report_states_every_fact_in_its_own_sentence():
    assert render_report(make_case()) == (
        "A umidade do solo está em 27,5%. A temperatura é de 31 graus. "
        "Irriguei há 4 dias. O indicador nutricional está normal. "
        "Não vi insetos. Vi manchas nas folhas."
    )


@pytest.mark.parametrize(
    ("days", "text"), [(0, "Irriguei hoje."), (1, "Irriguei há 1 dia.")]
)
def test_report_writes_short_intervals(days, text):
    assert text in render_report(make_case(days_since_last_irrigation=days))


def test_report_states_an_unknown_indicator():
    report = render_report(make_case(nutritional_indicator="desconhecido"))

    assert "Não sei qual é o indicador nutricional." in report


def test_sample_is_stratified_and_comes_from_the_test_folds(labeled_cases):
    folds = stratified_folds(labeled_cases)

    sample = select_sample(folds)

    assert sum(len(cases) for cases in sample.values()) == 50
    for fold in folds:
        chosen = {case.case_id for case in sample[fold.index]}
        assert chosen <= {case.case_id for case in fold.test}
        assert not chosen & {case.case_id for case in fold.train}
    labels = [c.expected_class for cases in sample.values() for c in cases]
    assert {labels.count(label) for label in set(labels)} == {10}


@pytest.mark.parametrize(
    ("votes", "expected"),
    [
        ({"simbolico": "H1", "bayesiano": "H1", "llm": "H2"}, "H1"),
        ({"simbolico": "H2", "bayesiano": "H1", "llm": "H2"}, "H2"),
        ({"simbolico": "H3", "bayesiano": "H1", "llm": "H2"}, "H1"),
        ({"simbolico": "H3", "bayesiano": "H1", "llm": FAILURE}, "H1"),
        ({"simbolico": FAILURE, "bayesiano": FAILURE, "llm": FAILURE}, FAILURE),
    ],
)
def test_majority_vote(votes, expected):
    assert majority_vote(votes) == expected


def test_failure_counts_as_an_error():
    result = score(["H0", "H1"], ["H0", FAILURE])

    assert result == {"accuracy": 0.5, "macro_f1": 0.2, "failures": 1}


def test_comparison_counts_changes_and_exclusive_hits():
    result = compare_with_reference(
        ["H0", "H1", "H2"], ["H0", "H0", "H2"], ["H0", "H1", "H1"]
    )

    assert result["changed_predictions"] == 2
    assert result["only_reference_correct"] == 1
    assert result["only_candidate_correct"] == 1


def test_rules_without_any_decision_fall_back_to_h0():
    facts = dict.fromkeys(
        (
            "soil_moisture",
            "temperature",
            "days_since_last_irrigation",
            "nutritional_indicator",
            "insects_observed",
            "spots_observed",
        )
    )

    assert rules_top1(facts, "X") == "H0"


def test_stage_without_llm_reproduces_the_published_evaluation(labeled_cases):
    with METRICS_PATH.open(encoding="utf-8", newline="") as file:
        published = {
            (row["agent"], row["metric"]): float(row["pooled"])
            for row in csv.DictReader(file)
        }

    results = evaluate_without_llm(labeled_cases)["complete_facts"]

    names = {
        "simbolico_top1": "symbolic_top1",
        "bayesiano": "bayesian",
        "neurosimbolico": "neurosymbolic",
    }
    for name, agent in names.items():
        assert results[name]["accuracy"] == pytest.approx(
            published[(agent, "accuracy")], abs=1e-4
        )
        assert results[name]["macro_f1"] == pytest.approx(
            published[(agent, "macro_f1")], abs=1e-4
        )
