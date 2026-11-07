"""Testes do agente LLM e do neuro-simbólico de relatos. Ollama simulado."""

import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app.agents.bayesian import BayesianAgent
from app.agents.llm import LLMAgent, load_protocols
from app.agents.llm.agent import NO_STRESS_JUSTIFICATION, format_case
from app.agents.neurosymbolic import NeuroSymbolicAgent
from app.agents.neurosymbolic.partial import assess_rules, partial_symbolic_result
from app.agents.neurosymbolic.report_agent import ReportNeuroSymbolicAgent
from app.agents.symbolic import SymbolicAgent
from app.coordinator import AgentExecutionError, AnalysisCoordinator
from app.llm.errors import (
    LLMDisabledError,
    LLMInvalidResponseError,
    LLMTimeoutError,
    LLMUnavailableError,
)
from app.main import app
from app.models.analysis import TrainingProvenance
from app.models.case import AgriculturalCase
from tests.llm_helpers import (
    FakeOllama,
    TEST_MODEL,
    claim,
    extraction_output,
    make_client,
    make_service,
)

UNKNOWN_FACTS = {
    "soil_moisture": None,
    "temperature": None,
    "days_since_last_irrigation": None,
    "nutritional_indicator": None,
    "insects_observed": None,
    "spots_observed": None,
}
STRESS_CRITERIA = ("C-H1-1", "C-H2-1", "C-H3-1", "C-H4-1")


def make_case(**overrides) -> AgriculturalCase:
    values = {
        "soil_moisture": 55,
        "temperature": 25,
        "days_since_last_irrigation": 1,
        "nutritional_indicator": "normal",
        "insects_observed": False,
        "spots_observed": False,
        **overrides,
    }
    return AgriculturalCase(case_id="CASE-T", crop="tomateiro", **values)


def protocol_output(met=(), main=None, **overrides) -> str:
    """Saída do agente com todos os critérios avaliados."""
    evaluations = [
        {
            "criterion_id": criterion,
            "comparison": f"Comparação de {criterion}.".replace("-", " "),
            "met": criterion in met,
        }
        for criterion in STRESS_CRITERIA
    ]
    body = {"evaluations": evaluations, "main_criterion_id": main, **overrides}
    return json.dumps(body, ensure_ascii=False)


def make_agent(*outputs) -> tuple[LLMAgent, FakeOllama]:
    ollama = FakeOllama(*outputs)
    return LLMAgent(make_client(ollama), load_protocols()), ollama


class TestProtocols:
    def test_protocols_are_synthetic_and_cover_every_hypothesis(self):
        protocols = load_protocols()

        assert protocols.metadata.synthetic is True
        assert {p.hypothesis for p in protocols.protocols} == {
            "H0",
            "H1",
            "H2",
            "H3",
            "H4",
        }


class TestLLMAgent:
    def test_hypothesis_comes_from_the_cited_criterion(self):
        agent, _ = make_agent(protocol_output(met=("C-H4-1",), main="C-H4-1"))

        result = agent.analyze(make_case(spots_observed=True))

        assert result.agent_name == "llm"
        assert result.model == TEST_MODEL
        assert result.most_likely_hypothesis == "H4"
        citation = result.assessments[0].citation
        assert citation.protocol_id == "PROT-H4"
        assert citation.criterion_id == "C-H4-1"
        assert citation.criterion_text == "Foram observados insetos ou manchas nas plantas."

    def test_main_criterion_comes_first(self):
        agent, _ = make_agent(
            protocol_output(met=("C-H2-1", "C-H3-1"), main="C-H3-1")
        )

        result = agent.analyze(make_case())

        assert [item.hypothesis for item in result.assessments] == ["H3", "H2"]
        assert result.most_likely_hypothesis == "H3"

    def test_no_criterion_met_means_h0_with_a_fixed_justification(self):
        agent, _ = make_agent(protocol_output())

        result = agent.analyze(make_case())

        assert result.most_likely_hypothesis == "H0"
        assert result.assessments[0].justification == NO_STRESS_JUSTIFICATION
        assert result.assessments[0].citation.criterion_id == "C-H0-1"

    def test_prompt_contains_the_case_but_never_the_label(self):
        agent, ollama = make_agent(protocol_output())

        agent.analyze(make_case(soil_moisture=20.5))

        system, user = ollama.requests[0]["messages"]
        assert "C-H1-1" in system["content"]
        assert "C-H0-1" not in system["content"]
        assert "Umidade do solo: 20.5%" in user["content"]
        assert "expected_class" not in json.dumps(ollama.requests[0])

    @pytest.mark.parametrize(
        ("bad", "reason"),
        [
            (protocol_output(met=("C-H4-1",), main="C-H9-9"), "main_criterion_id"),
            (protocol_output(met=("C-H4-1",), main=None), "main_criterion_id"),
            (
                json.dumps(
                    {
                        "evaluations": [
                            {"criterion_id": "C-H1-1", "comparison": "x", "met": False}
                        ],
                        "main_criterion_id": None,
                    }
                ),
                "avalie exatamente",
            ),
            (
                protocol_output().replace("Comparação de C H1 1.", "Umidade de 12%."),
                "número 12",
            ),
            (
                protocol_output().replace("Comparação de C H1 1.", "Recomendo irrigar."),
                "não é permitida",
            ),
        ],
    )
    def test_invalid_answer_gets_one_corrected_attempt(self, bad, reason):
        agent, ollama = make_agent(bad, protocol_output())

        result = agent.analyze(make_case())

        assert result.attempts == 2
        assert reason in ollama.requests[1]["messages"][1]["content"]

    def test_numbers_of_the_case_and_of_the_protocols_are_allowed(self):
        text = "Umidade de 55% não está abaixo de 30%."
        agent, _ = make_agent(protocol_output().replace("Comparação de C H1 1.", text))

        assert agent.analyze(make_case()).attempts == 1

    def test_persistent_invalid_answer_is_not_returned(self):
        agent, ollama = make_agent(protocol_output(met=("C-H4-1",), main="X"))

        with pytest.raises(LLMInvalidResponseError):
            agent.analyze(make_case())

        assert len(ollama.requests) == 2

    @pytest.mark.parametrize(
        "content", ["texto", "{}", '{"evaluations": [], "main_criterion_id": null}']
    )
    def test_output_outside_the_schema_is_rejected(self, content):
        agent, _ = make_agent(content)

        with pytest.raises(LLMInvalidResponseError):
            agent.analyze(make_case())

    def test_rejects_labeled_cases(self, labeled_cases):
        agent, ollama = make_agent(protocol_output())

        with pytest.raises(TypeError):
            agent.analyze(labeled_cases[0])

        assert ollama.requests == []

    def test_case_text_has_only_observed_attributes(self):
        text = format_case(make_case(insects_observed=True))

        assert "Insetos observados: sim" in text
        assert "Manchas observadas: não" in text


class TestThreeValuedRules:
    def status_of(self, rule_id: str, **facts) -> str:
        assessments = assess_rules({**UNKNOWN_FACTS, **facts})
        return next(a.status for a in assessments if a.rule_id == rule_id)

    def test_nothing_known_leaves_every_rule_undetermined(self):
        assert {a.status for a in assess_rules(UNKNOWN_FACTS)} == {"undetermined"}

    def test_conjunction_with_a_false_part_does_not_need_the_missing_fact(self):
        assert self.status_of("RULE_WATER_001", soil_moisture=50) == "not_fired"

    def test_conjunction_with_a_true_part_waits_for_the_missing_fact(self):
        assessments = assess_rules({**UNKNOWN_FACTS, "soil_moisture": 20})
        water = assessments[0]

        assert water.status == "undetermined"
        assert water.missing_fields == ["days_since_last_irrigation"]

    def test_disjunction_with_a_true_part_fires(self):
        assert self.status_of("RULE_BIOTIC_001", insects_observed=True) == "fired"

    def test_disjunction_with_a_false_part_waits(self):
        assert (
            self.status_of("RULE_BIOTIC_001", insects_observed=False) == "undetermined"
        )

    def test_baseline_cannot_fire_while_a_rule_is_undetermined(self):
        assert self.status_of("RULE_BASELINE_001", temperature=25) == "undetermined"

    def test_baseline_is_ruled_out_by_a_fired_rule(self):
        assert self.status_of("RULE_BASELINE_001", temperature=40) == "not_fired"

    def test_threshold_is_the_one_of_the_original_rule(self):
        assert self.status_of("RULE_THERMAL_001", temperature=35) == "not_fired"
        assert self.status_of("RULE_THERMAL_001", temperature=35.1) == "fired"

    def test_partial_evidence_shows_only_known_values(self):
        facts = {**UNKNOWN_FACTS, "insects_observed": True}

        result = partial_symbolic_result(assess_rules(facts), facts, "X")

        assert result.triggered_rules == ["RULE_BIOTIC_001"]
        assert result.evidences[0].observed_values == {"insects_observed": True}


@pytest.fixture(scope="module")
def bayesian(trained_network) -> BayesianAgent:
    return BayesianAgent(trained_network)


class TestPartialBayesian:
    def test_complete_facts_match_the_normal_inference(self, bayesian, labeled_cases):
        for labeled in labeled_cases[:30]:
            case = labeled.to_input_case()
            facts = {field: getattr(case, field) for field in UNKNOWN_FACTS}

            assert bayesian.analyze_partial(facts, case.case_id) == bayesian.analyze(case)

    def test_no_evidence_gives_a_valid_distribution(self, bayesian):
        result = bayesian.analyze_partial(UNKNOWN_FACTS, "X")

        assert sum(item.probability for item in result.hypotheses) == pytest.approx(1)
        assert result.observed_states == {}

    def test_partial_biotic_fact_is_the_mixture_of_the_compatible_states(self, bayesian):
        facts = {**UNKNOWN_FACTS, "insects_observed": True}

        mixture = bayesian.analyze_partial(facts, "X")

        def probabilities(spots):
            result = bayesian.analyze_partial({**facts, "spots_observed": spots}, "X")
            return {i.hypothesis: i.probability for i in result.hypotheses}

        with_spots, without_spots = probabilities(True), probabilities(False)
        assert mixture.observed_states == {"biotic_indicators": "insetos ou ambos"}
        for item in mixture.hypotheses:
            low, high = sorted((with_spots[item.hypothesis], without_spots[item.hypothesis]))
            assert low - 1e-9 <= item.probability <= high + 1e-9


class TestReportAgent:
    def make_agent(self, bayesian, ollama) -> ReportNeuroSymbolicAgent:
        return ReportNeuroSymbolicAgent(make_service(ollama).extract, bayesian)

    def test_complete_facts_reproduce_the_structured_fusion(self, bayesian, labeled_cases):
        hybrid = NeuroSymbolicAgent(SymbolicAgent(), bayesian)
        agent = ReportNeuroSymbolicAgent(lambda report: None, bayesian)

        for labeled in labeled_cases:
            case = labeled.to_input_case()
            facts = {field: getattr(case, field) for field in UNKNOWN_FACTS}

            inference = agent.infer(facts, case.case_id)
            expected = hybrid.analyze(case)

            assert inference.hypotheses == expected.hypotheses
            assert inference.agreement == expected.agreement
            assert inference.complete is True
            assert inference.decisive_fields == []

    def test_llm_facts_feed_the_rules_and_the_network(self, bayesian):
        report = "A umidade do solo está em 20%. Vi insetos nas folhas."
        ollama = FakeOllama(
            extraction_output(
                soil_moisture=claim(20, "A umidade do solo está em 20%"),
                insects_observed=claim(True, "Vi insetos nas folhas"),
            )
        )

        result = self.make_agent(bayesian, ollama).analyze(report)

        statuses = {a.rule_id: a.status for a in result.rule_assessments}
        assert statuses["RULE_BIOTIC_001"] == "fired"
        assert statuses["RULE_WATER_001"] == "undetermined"
        assert result.complete is False
        assert "days_since_last_irrigation" in result.decisive_fields
        assert result.observed_states["soil_moisture"] == "baixa"
        assert result.case_id.startswith("RELATO-")
        assert result.extraction.extracted_data.soil_moisture == 20

    def test_invented_value_never_reaches_the_rules(self, bayesian):
        ollama = FakeOllama(
            extraction_output(
                temperature=claim(40, "A temperatura está alta"),
                insects_observed=claim(True, None),
            )
        )

        result = self.make_agent(bayesian, ollama).analyze("A temperatura está alta.")

        statuses = {a.rule_id: a.status for a in result.rule_assessments}
        assert statuses["RULE_THERMAL_001"] == "undetermined"
        assert statuses["RULE_BIOTIC_001"] == "undetermined"
        assert "temperature" not in result.observed_states

    def test_no_decided_rule_has_no_agreement(self, bayesian):
        ollama = FakeOllama(extraction_output())

        result = self.make_agent(bayesian, ollama).analyze("As plantas estão bonitas.")

        assert result.agreement is None
        assert "Nenhuma regra pôde ser ativada" in result.explanation
        assert sum(item.score for item in result.hypotheses) == pytest.approx(1)

    def test_report_without_facts_is_a_tie_and_not_a_conclusion(self, bayesian):
        ollama = FakeOllama(extraction_output())

        result = self.make_agent(bayesian, ollama).analyze("As plantas estão bonitas.")

        assert result.tied_top is True
        assert "Sem fatos suficientes" in result.explanation
        assert "H0" not in result.explanation

    def test_report_with_facts_has_a_leading_hypothesis(self, bayesian):
        ollama = FakeOllama(
            extraction_output(insects_observed=claim(True, "Vi insetos nas folhas"))
        )

        result = self.make_agent(bayesian, ollama).analyze("Vi insetos nas folhas.")

        assert result.tied_top is False
        assert result.most_likely_hypothesis == "H4"

    def test_scores_are_not_produced_by_the_llm(self, bayesian):
        ollama = FakeOllama(extraction_output())

        self.make_agent(bayesian, ollama).analyze("Solo seco.")

        assert len(ollama.requests) == 1
        schema = json.dumps(ollama.requests[0]["format"])
        assert "hypothesis" not in schema
        assert "score" not in schema

    def test_llm_failure_propagates(self, bayesian):
        ollama = FakeOllama(httpx.ConnectError("recusada"))

        with pytest.raises(LLMUnavailableError):
            self.make_agent(bayesian, ollama).analyze("Solo seco.")


TRAINING = TrainingProvenance(
    dataset_name="teste",
    dataset_version="1",
    dataset_seed=1,
    training_cases=200,
    synthetic=True,
)


def make_coordinator(bayesian, ollama=None) -> AnalysisCoordinator:
    symbolic = SymbolicAgent()
    hybrid = NeuroSymbolicAgent(symbolic, bayesian)
    if ollama is None:
        return AnalysisCoordinator(symbolic, bayesian, hybrid, TRAINING)
    service = make_service(ollama)
    return AnalysisCoordinator(
        symbolic,
        bayesian,
        hybrid,
        TRAINING,
        LLMAgent(service.client, load_protocols()),
        ReportNeuroSymbolicAgent(service.extract, bayesian),
    )


class TestCoordinator:
    def test_consolidated_analysis_never_calls_the_llm(self, bayesian):
        ollama = FakeOllama(httpx.ConnectError("recusada"))

        result = make_coordinator(bayesian, ollama).analyze(make_case())

        assert ollama.requests == []
        assert result.final_hypothesis

    def test_llm_opinion_does_not_change_the_final_hypothesis(self, bayesian):
        coordinator = make_coordinator(
            bayesian, FakeOllama(protocol_output(met=("C-H3-1",), main="C-H3-1"))
        )
        case = make_case(temperature=40)

        before = coordinator.analyze(case)
        opinion = coordinator.analyze_llm(case)

        assert opinion.most_likely_hypothesis == "H3"
        assert coordinator.analyze(case) == before
        assert before.final_hypothesis != "H3"

    @pytest.mark.parametrize("method", ["analyze_llm", "analyze_report"])
    def test_without_llm_the_agents_are_disabled(self, bayesian, method):
        coordinator = make_coordinator(bayesian)
        argument = make_case() if method == "analyze_llm" else "Solo seco."

        with pytest.raises(LLMDisabledError):
            getattr(coordinator, method)(argument)

    def test_llm_errors_keep_their_type(self, bayesian):
        coordinator = make_coordinator(bayesian, FakeOllama(httpx.ReadTimeout("lento")))

        with pytest.raises(LLMTimeoutError):
            coordinator.analyze_llm(make_case())
        with pytest.raises(LLMTimeoutError):
            coordinator.analyze_report("Solo seco.")

    def test_unexpected_failure_becomes_agent_error(self, bayesian):
        coordinator = make_coordinator(bayesian, FakeOllama(protocol_output()))
        coordinator._llm_agent.analyze = lambda case: 1 / 0

        with pytest.raises(AgentExecutionError):
            coordinator.analyze_llm(make_case())


CASE_BODY = {
    "case_id": "CASE-001",
    "crop": "tomateiro",
    "soil_moisture": 55,
    "temperature": 25,
    "days_since_last_irrigation": 1,
    "nutritional_indicator": "normal",
    "insects_observed": False,
    "spots_observed": False,
}


class TestRoutes:
    @pytest.fixture
    def client(self):
        with TestClient(app) as test_client:
            yield test_client

    def use(self, monkeypatch, coordinator) -> None:
        monkeypatch.setattr(app.state, "coordinator", coordinator)

    def test_llm_route_returns_the_agent_result(self, client, monkeypatch, bayesian):
        self.use(monkeypatch, make_coordinator(bayesian, FakeOllama(protocol_output())))

        response = client.post("/cases/analyze/llm", json=CASE_BODY)

        assert response.status_code == 200
        assert response.json()["most_likely_hypothesis"] == "H0"

    def test_llm_route_validates_the_case(self, client, monkeypatch, bayesian):
        ollama = FakeOllama(protocol_output())
        self.use(monkeypatch, make_coordinator(bayesian, ollama))

        response = client.post(
            "/cases/analyze/llm", json={**CASE_BODY, "expected_class": "H1"}
        )

        assert response.status_code == 422
        assert ollama.requests == []

    def test_report_route_returns_the_inference(self, client, monkeypatch, bayesian):
        self.use(monkeypatch, make_coordinator(bayesian, FakeOllama(extraction_output())))

        response = client.post("/cases/analyze/report", json={"text": "Solo seco."})

        assert response.status_code == 200
        assert response.json()["complete"] is False
        assert len(response.json()["rule_assessments"]) == 5

    def test_report_route_validates_the_text(self, client, monkeypatch, bayesian):
        ollama = FakeOllama(extraction_output())
        self.use(monkeypatch, make_coordinator(bayesian, ollama))

        response = client.post("/cases/analyze/report", json={"text": "  "})

        assert response.status_code == 422
        assert ollama.requests == []

    @pytest.mark.parametrize(
        ("path", "body"),
        [
            ("/cases/analyze/llm", CASE_BODY),
            ("/cases/analyze/report", {"text": "Solo seco."}),
        ],
    )
    def test_failures_are_controlled(self, client, monkeypatch, bayesian, path, body):
        self.use(
            monkeypatch,
            make_coordinator(bayesian, FakeOllama(httpx.ConnectError("recusada"))),
        )

        response = client.post(path, json=body)

        assert response.status_code == 503
        assert response.json()["code"] == "llm_unavailable"

    @pytest.mark.parametrize(
        ("path", "body"),
        [
            ("/cases/analyze/llm", CASE_BODY),
            ("/cases/analyze/report", {"text": "Solo seco."}),
        ],
    )
    def test_disabled_llm_is_reported(self, client, monkeypatch, bayesian, path, body):
        self.use(monkeypatch, make_coordinator(bayesian))

        response = client.post(path, json=body)

        assert response.status_code == 503
        assert response.json()["code"] == "llm_disabled"
