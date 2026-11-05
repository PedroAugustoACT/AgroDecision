"""Testes da conversão top-1 e do tratamento multirrótulo do agente simbólico."""

import pytest

from app.agents.symbolic import SymbolicAgent
from app.evaluation.metrics import multilabel_counts
from app.evaluation.symbolic_top1 import (
    DEFAULT_STRATEGY,
    REVERSE_RULE_ORDER,
    RULE_ORDER,
    STRATEGIES,
    symbolic_top1,
)
from app.models.case import AgriculturalCase


def _case(**overrides) -> AgriculturalCase:
    values = dict(
        case_id="C-1",
        crop="tomateiro",
        soil_moisture=55.0,
        temperature=25.0,
        days_since_last_irrigation=1,
        nutritional_indicator="normal",
        insects_observed=False,
        spots_observed=False,
    )
    values.update(overrides)
    return AgriculturalCase(**values)


WATER = dict(soil_moisture=20.0, days_since_last_irrigation=5)
THERMAL = dict(temperature=40.0)
NUTRITION = dict(nutritional_indicator="baixo")
BIOTIC = dict(insects_observed=True)


def test_default_strategy_is_rule_order():
    assert DEFAULT_STRATEGY == RULE_ORDER
    assert set(STRATEGIES) == {RULE_ORDER, REVERSE_RULE_ORDER}


def test_baseline_only_maps_to_h0_in_both_strategies():
    result = SymbolicAgent().analyze(_case())
    assert result.hypotheses == ["H0"]
    assert symbolic_top1(result, RULE_ORDER) == "H0"
    assert symbolic_top1(result, REVERSE_RULE_ORDER) == "H0"


@pytest.mark.parametrize(
    ("overrides", "expected"),
    [
        (WATER, "H1"),
        (THERMAL, "H2"),
        (NUTRITION, "H3"),
        (BIOTIC, "H4"),
    ],
)
def test_single_rule_maps_to_its_hypothesis(overrides, expected):
    result = SymbolicAgent().analyze(_case(**overrides))
    assert result.hypotheses == [expected]
    for strategy in STRATEGIES:
        assert symbolic_top1(result, strategy) == expected


def test_multiple_rules_follow_documented_rule_order():
    case = _case(**WATER, **THERMAL, **BIOTIC)
    result = SymbolicAgent().analyze(case)
    assert result.hypotheses == ["H1", "H2", "H4"]
    assert symbolic_top1(result, RULE_ORDER) == "H1"
    assert symbolic_top1(result, REVERSE_RULE_ORDER) == "H4"


def test_rule_order_between_nutrition_and_biotic():
    result = SymbolicAgent().analyze(_case(**NUTRITION, **BIOTIC))
    assert symbolic_top1(result, RULE_ORDER) == "H3"
    assert symbolic_top1(result, REVERSE_RULE_ORDER) == "H4"


def test_top1_is_deterministic_and_always_among_identified_hypotheses(labeled_cases):
    agent = SymbolicAgent()
    for labeled in labeled_cases:
        result = agent.analyze(labeled.to_input_case())
        first = symbolic_top1(result)
        assert first == symbolic_top1(result)
        assert first in result.hypotheses
        assert symbolic_top1(result, REVERSE_RULE_ORDER) in result.hypotheses


def test_top1_does_not_depend_on_the_expected_label(labeled_cases):
    # A função só recebe o AgentResult: não há como acessar o rótulo.
    agent = SymbolicAgent()
    labeled = labeled_cases[0]
    result = agent.analyze(labeled.to_input_case())
    assert not hasattr(result, "expected_class")
    assert symbolic_top1(result) == symbolic_top1(agent.analyze(labeled.to_input_case()))


def test_unknown_strategy_is_rejected():
    result = SymbolicAgent().analyze(_case())
    with pytest.raises(ValueError, match="Estratégia"):
        symbolic_top1(result, "alfabetica")


def test_multilabel_evaluation_keeps_all_symbolic_hypotheses():
    result = SymbolicAgent().analyze(_case(**WATER, **THERMAL, **BIOTIC))
    counts = multilabel_counts(["H2"], [result.hypotheses])
    assert counts["H2"].tp == 1  # a esperada está entre as identificadas
    assert counts["H1"].fp == 1 and counts["H4"].fp == 1  # as demais são FP
    assert counts["H3"].tn == 1 and counts["H0"].tn == 1


def test_multilabel_false_negative_when_expected_is_not_identified():
    result = SymbolicAgent().analyze(_case())  # só H0
    counts = multilabel_counts(["H3"], [result.hypotheses])
    assert counts["H3"].fn == 1
    assert counts["H0"].fp == 1

