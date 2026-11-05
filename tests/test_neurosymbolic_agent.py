import pathlib
from pathlib import Path

import pytest
from pgmpy.parameter_estimator import DiscreteBayesianEstimator
from pydantic import ValidationError

from app.agents import neurosymbolic as neurosymbolic_package
from app.agents.bayesian import BayesianAgent
from app.agents.neurosymbolic import FusionConfig, NeuroSymbolicAgent
from app.agents.neurosymbolic.fusion import (
    classify_agreement,
    close_hypotheses,
    compute_symbolic_support,
)
from app.agents.symbolic import SymbolicAgent
from app.models.agent import (
    AgentResult,
    BayesianResult,
    Evidence,
    HypothesisCode,
    HypothesisProbability,
)
from app.models.case import AgriculturalCase
from app.models.dataset import EXPECTED_CLASSES, LabeledCase
from app.models.neurosymbolic import NeuroSymbolicResult

WATER = ("RULE_WATER_001", "H1")
THERMAL = ("RULE_THERMAL_001", "H2")
NUTRITION = ("RULE_NUTRITION_001", "H3")
BIOTIC = ("RULE_BIOTIC_001", "H4")
BASELINE = ("RULE_BASELINE_001", "H0")


def make_case(**overrides) -> AgriculturalCase:
    attributes = {
        "case_id": "CASE-TEST",
        "crop": "tomateiro",
        "soil_moisture": 55.0,
        "temperature": 25.0,
        "days_since_last_irrigation": 1,
        "nutritional_indicator": "normal",
        "insects_observed": False,
        "spots_observed": False,
    }
    attributes.update(overrides)
    return AgriculturalCase(**attributes)


def symbolic_result(*rules: tuple[str, str], case_id: str = "CASE-TEST") -> AgentResult:
    evidences = [
        Evidence(rule_id=rule_id, hypothesis=hyp, description="x", observed_values={})
        for rule_id, hyp in rules
    ]
    hypotheses: list[HypothesisCode] = []
    for evidence in evidences:
        if evidence.hypothesis not in hypotheses:
            hypotheses.append(evidence.hypothesis)
    return AgentResult(
        agent_name="symbolic",
        agent_version="stub",
        case_id=case_id,
        triggered_rules=[e.rule_id for e in evidences],
        hypotheses=hypotheses,
        evidences=evidences,
        summary="stub",
    )


def bayesian_result(
    distribution: dict[str, float], case_id: str = "CASE-TEST"
) -> BayesianResult:
    ranking = sorted(distribution.items(), key=lambda item: (-item[1], item[0]))
    return BayesianResult(
        agent_name="bayesian",
        agent_version="stub",
        case_id=case_id,
        hypotheses=[
            HypothesisProbability(hypothesis=h, probability=p) for h, p in ranking
        ],
        most_likely_hypothesis=ranking[0][0],
        observed_states={},
    )


def distribution(**values: float) -> dict[str, float]:
    """H0..H4 a partir de h0=..., h1=...; normaliza para somar 1."""
    raw = {code: values.get(code.lower(), 0.0) for code in EXPECTED_CLASSES}
    total = sum(raw.values())
    return {code: value / total for code, value in raw.items()}


class StubAgent:
    """Agente falso que devolve um resultado pronto e registra as chamadas."""

    def __init__(self, result) -> None:
        self.result = result
        self.received: list[object] = []

    def analyze(self, case):
        self.received.append(case)
        return self.result


def make_agent(symbolic, bayesian, config=None) -> NeuroSymbolicAgent:
    return NeuroSymbolicAgent(StubAgent(symbolic), StubAgent(bayesian), config)  # type: ignore[arg-type]


def scores(result: NeuroSymbolicResult) -> dict[str, float]:
    return {item.hypothesis: item.score for item in result.hypotheses}


# --- Execução conjunta e integração -----------------------------------------


def test_both_agents_run_once_with_the_same_case() -> None:
    symbolic = StubAgent(symbolic_result(WATER))
    bayesian = StubAgent(bayesian_result(distribution(h1=0.7, h0=0.3)))
    agent = NeuroSymbolicAgent(symbolic, bayesian)  # type: ignore[arg-type]
    case = make_case()

    agent.analyze(case)

    assert symbolic.received == [case]
    assert bayesian.received == [case]
    assert type(symbolic.received[0]) is AgriculturalCase


def test_scores_follow_the_linear_pool_formula() -> None:
    p = distribution(h0=0.1, h1=0.2, h2=0.3, h3=0.3, h4=0.1)
    config = FusionConfig(symbolic_weight=0.4)
    agent = make_agent(symbolic_result(WATER, THERMAL), bayesian_result(p), config)

    result = agent.analyze(make_case())

    q = {"H1": 0.5, "H2": 0.5, "H0": 0.0, "H3": 0.0, "H4": 0.0}
    for item in result.hypotheses:
        expected = 0.6 * p[item.hypothesis] + 0.4 * q[item.hypothesis]
        assert item.score == pytest.approx(expected)
        assert item.bayesian_probability == pytest.approx(p[item.hypothesis])
        assert item.symbolic_support == pytest.approx(q[item.hypothesis])
    assert result.symbolic_weight_applied == 0.4


@pytest.mark.parametrize(
    "rules",
    [(), (BASELINE,), (WATER,), (WATER, THERMAL), (WATER, THERMAL, NUTRITION, BIOTIC)],
)
def test_hybrid_distribution_is_normalized_and_complete(rules) -> None:
    p = distribution(h0=0.2, h1=0.1, h2=0.3, h3=0.25, h4=0.15)
    result = make_agent(symbolic_result(*rules), bayesian_result(p)).analyze(make_case())

    values = [item.score for item in result.hypotheses]
    assert sorted(item.hypothesis for item in result.hypotheses) == list(
        EXPECTED_CLASSES
    )
    assert all(0.0 <= value <= 1.0 for value in values)
    assert sum(values) == pytest.approx(1.0, abs=1e-9)
    assert values == sorted(values, reverse=True)
    assert result.most_likely_hypothesis == result.hypotheses[0].hypothesis


def test_hypotheses_without_symbolic_evidence_keep_bayesian_mass() -> None:
    p = distribution(h0=0.1, h1=0.1, h2=0.1, h3=0.6, h4=0.1)

    result = make_agent(symbolic_result(WATER), bayesian_result(p)).analyze(make_case())

    h3 = next(item for item in result.hypotheses if item.hypothesis == "H3")
    assert h3.symbolic_support == 0.0
    assert h3.score == pytest.approx(0.7 * 0.6)
    assert h3.score > 0


def test_original_results_are_preserved() -> None:
    symbolic = symbolic_result(WATER, THERMAL)
    bayesian = bayesian_result(distribution(h3=0.6, h1=0.2, h0=0.2))

    result = make_agent(symbolic, bayesian).analyze(make_case())

    assert result.symbolic_result == symbolic
    assert result.bayesian_result == bayesian
    assert result.symbolic_result.evidences == symbolic.evidences
    assert [i.hypothesis for i in result.bayesian_result.hypotheses] == [
        i.hypothesis for i in bayesian.hypotheses
    ]


# --- Concordância e divergência ---------------------------------------------


def test_agreement_when_both_point_to_the_same_hypothesis() -> None:
    result = make_agent(
        symbolic_result(WATER), bayesian_result(distribution(h1=0.8, h0=0.2))
    ).analyze(make_case())

    assert result.agreement == "agreement"
    assert result.most_likely_hypothesis == "H1"
    assert "concordam" in result.explanation


def test_partial_agreement_when_symbolic_has_additional_hypotheses() -> None:
    result = make_agent(
        symbolic_result(WATER, THERMAL),
        bayesian_result(distribution(h1=0.7, h2=0.1, h0=0.2)),
    ).analyze(make_case())

    assert result.agreement == "partial_agreement"
    assert "parcial" in result.explanation


def test_divergence_considers_both_results_without_discarding_either() -> None:
    p = distribution(h3=0.5, h1=0.1, h2=0.1, h0=0.2, h4=0.1)
    result = make_agent(
        symbolic_result(WATER, THERMAL), bayesian_result(p)
    ).analyze(make_case())

    assert result.agreement == "divergence"
    assert "Divergência" in result.explanation
    final = scores(result)
    # H3 não é eliminada, e H1 e H2 recebem reforço.
    assert final["H3"] == pytest.approx(0.7 * 0.5)
    assert final["H1"] == pytest.approx(0.7 * p["H1"] + 0.3 * 0.5)
    assert final["H2"] == pytest.approx(0.7 * p["H2"] + 0.3 * 0.5)
    assert final["H3"] > 0.0
    # Bayesiano e simbólico seguem disponíveis para auditoria.
    assert result.bayesian_result.most_likely_hypothesis == "H3"
    assert result.symbolic_result.hypotheses == ["H1", "H2"]


def test_neither_approach_always_wins() -> None:
    # Reforço simbólico fraco frente a uma probabilidade Bayesiana alta: vence a rede.
    strong_bayes = make_agent(
        symbolic_result(WATER),
        bayesian_result(distribution(h3=0.85, h1=0.05, h0=0.1)),
    ).analyze(make_case())
    # Probabilidades Bayesianas próximas: o reforço simbólico decide.
    close_bayes = make_agent(
        symbolic_result(WATER),
        bayesian_result(distribution(h3=0.4, h1=0.3, h0=0.3)),
    ).analyze(make_case())

    assert strong_bayes.most_likely_hypothesis == "H3"
    assert strong_bayes.agreement == "divergence"
    assert close_bayes.most_likely_hypothesis == "H1"
    assert close_bayes.bayesian_result.most_likely_hypothesis == "H3"


def test_classify_agreement_helper() -> None:
    p = bayesian_result(distribution(h1=0.6, h0=0.4))

    assert classify_agreement(symbolic_result(WATER), p) == "agreement"
    assert classify_agreement(symbolic_result(WATER, BIOTIC), p) == "partial_agreement"
    assert classify_agreement(symbolic_result(THERMAL), p) == "divergence"
    assert classify_agreement(symbolic_result(BASELINE), p) == "divergence"


# --- Múltiplas hipóteses simbólicas -----------------------------------------


def test_multiple_symbolic_hypotheses_share_the_symbolic_support() -> None:
    support, rules, weight, baseline_only = compute_symbolic_support(
        symbolic_result(WATER, THERMAL, BIOTIC), FusionConfig()
    )

    assert support["H1"] == pytest.approx(1 / 3)
    assert support["H2"] == pytest.approx(1 / 3)
    assert support["H4"] == pytest.approx(1 / 3)
    assert support["H0"] == support["H3"] == 0.0
    assert sum(support.values()) == pytest.approx(1.0)
    assert rules["H1"] == ["RULE_WATER_001"]
    assert weight == 0.3 and not baseline_only


def test_all_symbolic_rules_are_traceable_in_the_result() -> None:
    result = make_agent(
        symbolic_result(WATER, THERMAL, NUTRITION, BIOTIC),
        bayesian_result(distribution(h1=0.3, h2=0.3, h3=0.2, h4=0.1, h0=0.1)),
    ).analyze(make_case())

    by_hypothesis = {i.hypothesis: i.supporting_rules for i in result.hypotheses}
    assert by_hypothesis["H1"] == ["RULE_WATER_001"]
    assert by_hypothesis["H2"] == ["RULE_THERMAL_001"]
    assert by_hypothesis["H3"] == ["RULE_NUTRITION_001"]
    assert by_hypothesis["H4"] == ["RULE_BIOTIC_001"]
    assert by_hypothesis["H0"] == []
    assert len(result.symbolic_result.evidences) == 4


def test_rule_relevance_changes_the_split_of_symbolic_support() -> None:
    config = FusionConfig(rule_relevance={"RULE_WATER_001": 3.0})

    support, *_ = compute_symbolic_support(symbolic_result(WATER, THERMAL), config)

    assert support["H1"] == pytest.approx(0.75)
    assert support["H2"] == pytest.approx(0.25)


# --- H0 ---------------------------------------------------------------------


def test_baseline_h0_gets_reduced_weight_and_is_not_a_health_claim() -> None:
    p = distribution(h0=0.4, h2=0.3, h3=0.2, h4=0.1)
    agent = make_agent(symbolic_result(BASELINE), bayesian_result(p))

    result = agent.analyze(make_case())

    assert result.symbolic_weight_applied == pytest.approx(0.3 * 0.5)
    assert result.symbolic_weight_applied < FusionConfig().symbolic_weight
    h0 = next(i for i in result.hypotheses if i.hypothesis == "H0")
    assert h0.supporting_rules == ["RULE_BASELINE_001"]
    assert h0.score == pytest.approx(0.85 * 0.4 + 0.15)
    assert "não confirma" in result.explanation
    assert "saudável" in result.explanation  # apenas para negar a afirmação
    assert "não constitui diagnóstico" in result.explanation


def test_baseline_factor_zero_ignores_the_baseline() -> None:
    p = distribution(h0=0.4, h2=0.3, h3=0.2, h4=0.1)
    config = FusionConfig(baseline_factor=0.0)

    result = make_agent(symbolic_result(BASELINE), bayesian_result(p), config).analyze(
        make_case()
    )

    for item in result.hypotheses:
        assert item.score == pytest.approx(p[item.hypothesis])


def test_symbolic_baseline_with_confident_bayesian_stress_diverges() -> None:
    p = distribution(h2=0.8, h0=0.2)

    result = make_agent(symbolic_result(BASELINE), bayesian_result(p)).analyze(
        make_case()
    )

    assert result.agreement == "divergence"
    assert result.most_likely_hypothesis == "H2"


def test_no_symbolic_evidence_leaves_bayesian_distribution_unchanged() -> None:
    p = distribution(h1=0.5, h0=0.3, h3=0.2)

    result = make_agent(symbolic_result(), bayesian_result(p)).analyze(make_case())

    assert result.symbolic_weight_applied == 0.0
    for item in result.hypotheses:
        assert item.score == pytest.approx(p[item.hypothesis])


# --- Probabilidades próximas -------------------------------------------------


def test_close_bayesian_probabilities_are_reported_not_forced() -> None:
    p = distribution(h1=0.36, h3=0.34, h0=0.2, h2=0.05, h4=0.05)

    result = make_agent(symbolic_result(WATER), bayesian_result(p)).analyze(make_case())

    assert result.bayesian_close_hypotheses == ["H1", "H3"]
    assert "próximas" in result.explanation
    # O reforço simbólico desempata a favor de H1, mas H3 segue em segundo lugar.
    assert [i.hypothesis for i in result.hypotheses][:2] == ["H1", "H3"]


def test_final_ambiguity_is_flagged_when_scores_are_close() -> None:
    p = distribution(h1=0.4, h3=0.4, h0=0.2)

    result = make_agent(
        symbolic_result(NUTRITION), bayesian_result(p), FusionConfig(symbolic_weight=0.0)
    ).analyze(make_case())

    assert result.final_close_hypotheses == ["H1", "H3"]
    assert "ambígua" in result.explanation
    assert result.most_likely_hypothesis == "H1"  # empate desfeito de forma determinística


def test_close_hypotheses_helper_uses_margin() -> None:
    values = {"H0": 0.5, "H1": 0.45, "H2": 0.04, "H3": 0.01, "H4": 0.0}

    assert close_hypotheses(values, 0.10) == ["H0", "H1"]
    assert close_hypotheses(values, 0.01) == ["H0"]


# --- Determinismo, entrada e rótulo -----------------------------------------


def test_same_case_produces_same_result() -> None:
    agent = make_agent(
        symbolic_result(WATER, BIOTIC),
        bayesian_result(distribution(h1=0.4, h4=0.3, h0=0.3)),
    )
    case = make_case()

    assert agent.analyze(case) == agent.analyze(case)


def test_input_case_is_not_modified() -> None:
    case = make_case(soil_moisture=10, days_since_last_irrigation=6)
    before = case.model_dump()

    make_agent(
        symbolic_result(WATER), bayesian_result(distribution(h1=0.9, h0=0.1))
    ).analyze(case)

    assert case.model_dump() == before


@pytest.mark.parametrize("invalid_input", [None, {"soil_moisture": 10}, "case", 42])
def test_agent_rejects_incompatible_input_types(invalid_input: object) -> None:
    agent = make_agent(symbolic_result(), bayesian_result(distribution(h0=1)))

    with pytest.raises(TypeError, match="AgriculturalCase"):
        agent.analyze(invalid_input)  # type: ignore[arg-type]


def test_expected_class_is_not_accepted_as_input() -> None:
    symbolic = StubAgent(symbolic_result())
    bayesian = StubAgent(bayesian_result(distribution(h0=1)))
    agent = NeuroSymbolicAgent(symbolic, bayesian)  # type: ignore[arg-type]
    labeled = LabeledCase(**make_case().model_dump(), expected_class="H1")

    with pytest.raises(TypeError, match="to_input_case"):
        agent.analyze(labeled)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        agent.analyze(make_case(), "H1")  # type: ignore[call-arg]
    assert symbolic.received == [] and bayesian.received == []


def test_neurosymbolic_modules_do_not_reference_the_label_or_dataset() -> None:
    package_dir = Path(neurosymbolic_package.__file__).parent

    for module in ("agent.py", "fusion.py"):
        source = (package_dir / module).read_text(encoding="utf-8")
        assert "expected_class" not in source.replace("``expected_class``", "")
        for name in ("load_dataset", "app.data", "fastapi", "app.api", "train_network"):
            assert name not in source, f"{module} referencia {name}"


# --- Configuração e contrato ------------------------------------------------


@pytest.mark.parametrize(
    "kwargs, message",
    [
        ({"symbolic_weight": -0.1}, "symbolic_weight"),
        ({"symbolic_weight": 1.1}, "symbolic_weight"),
        ({"baseline_factor": 2}, "baseline_factor"),
        ({"tie_margin": -1}, "tie_margin"),
        ({"rule_relevance": {"RULE_X": 1.0}}, "desconhecida"),
        ({"rule_relevance": {"RULE_WATER_001": 0.0}}, "maior que 0"),
    ],
)
def test_invalid_configuration_is_rejected(kwargs: dict, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        FusionConfig(**kwargs)


@pytest.mark.parametrize("weight", [0.0, 0.5, 1.0])
def test_extreme_weights_still_produce_valid_distributions(weight: float) -> None:
    p = distribution(h0=0.2, h1=0.1, h2=0.3, h3=0.25, h4=0.15)

    result = make_agent(
        symbolic_result(WATER, NUTRITION),
        bayesian_result(p),
        FusionConfig(symbolic_weight=weight),
    ).analyze(make_case())

    assert sum(scores(result).values()) == pytest.approx(1.0)
    if weight == 0.0:
        for item in result.hypotheses:
            assert item.score == pytest.approx(p[item.hypothesis])
    if weight == 1.0:
        assert scores(result)["H2"] == pytest.approx(0.0)


def test_result_model_rejects_inconsistent_data() -> None:
    result = make_agent(
        symbolic_result(WATER), bayesian_result(distribution(h1=0.7, h0=0.3))
    ).analyze(make_case())
    payload = result.model_dump()

    bad_total = {**payload, "most_likely_hypothesis": "H2"}
    with pytest.raises(ValidationError, match="most_likely_hypothesis"):
        NeuroSymbolicResult(**bad_total)

    bad_case = {**payload, "case_id": "OUTRO"}
    with pytest.raises(ValidationError, match="case_id"):
        NeuroSymbolicResult(**bad_case)

    reversed_items = {**payload, "hypotheses": list(reversed(payload["hypotheses"]))}
    with pytest.raises(ValidationError, match="decrescente"):
        NeuroSymbolicResult(**reversed_items)


# --- Integração com os agentes reais e o dataset ----------------------------


@pytest.fixture(scope="module")
def real_agent(trained_network) -> NeuroSymbolicAgent:
    return NeuroSymbolicAgent(SymbolicAgent(), BayesianAgent(trained_network))


def test_real_agents_integration_for_a_single_stress_indicator(real_agent) -> None:
    case = make_case(nutritional_indicator="baixo")

    result = real_agent.analyze(case)

    assert result.symbolic_result == SymbolicAgent().analyze(case)
    assert result.symbolic_result.triggered_rules == ["RULE_NUTRITION_001"]
    assert result.bayesian_result.agent_name == "bayesian"
    assert result.most_likely_hypothesis == "H3"
    assert result.agreement == "agreement"
    nutrition = next(i for i in result.hypotheses if i.hypothesis == "H3")
    assert nutrition.score > nutrition.bayesian_probability * 0.7  # reforço simbólico


def test_real_agents_with_multiple_indicators(real_agent) -> None:
    case = make_case(soil_moisture=10, days_since_last_irrigation=6, temperature=40)

    result = real_agent.analyze(case)

    assert result.symbolic_result.hypotheses == ["H1", "H2"]
    assert result.agreement in {"agreement", "partial_agreement"}
    assert {i.hypothesis for i in result.hypotheses[:2]} == {"H1", "H2"}


def test_analysis_does_not_retrain_or_read_files(
    real_agent: NeuroSymbolicAgent, monkeypatch: pytest.MonkeyPatch
) -> None:
    def forbidden(*args, **kwargs):
        raise AssertionError("acesso proibido durante a análise")

    monkeypatch.setattr(pathlib.Path, "read_text", forbidden)
    monkeypatch.setattr(pathlib.Path, "open", forbidden)
    monkeypatch.setattr(DiscreteBayesianEstimator, "fit", forbidden)

    assert real_agent.analyze(make_case()).most_likely_hypothesis


def test_label_does_not_influence_the_integrated_result(real_agent) -> None:
    attributes = make_case(soil_moisture=10, days_since_last_irrigation=6).model_dump()

    results = [
        real_agent.analyze(
            LabeledCase(**attributes, expected_class=label).to_input_case()
        )
        for label in EXPECTED_CLASSES
    ]

    assert all(result == results[0] for result in results)


def test_agent_processes_all_200_cases(real_agent, labeled_cases) -> None:
    results = []
    for labeled in labeled_cases:
        results.append(real_agent.analyze(labeled.to_input_case()))  # sem rótulo

    assert len(results) == 200
    assert len({r.case_id for r in results}) == 200
    for result in results:
        values = [item.score for item in result.hypotheses]
        assert len(values) == 5
        assert sum(values) == pytest.approx(1.0, abs=1e-9)
        assert values == sorted(values, reverse=True)
        assert result.agreement in {"agreement", "partial_agreement", "divergence"}
        assert result.explanation
        assert result.symbolic_result.case_id == result.bayesian_result.case_id
    assert {r.agreement for r in results} >= {"agreement", "partial_agreement"}

