"""Agente Bayesiano: inferência da distribuição das hipóteses H0 a H4."""

from collections.abc import Mapping
from typing import Any

from pgmpy.inference import VariableElimination
from pgmpy.models import DiscreteBayesianNetwork

from app.agents.bayesian.discretizer import (
    BIOTIC_INDICATORS,
    HYPOTHESIS,
    OBSERVABLE_STATES,
    discretize_case,
    discretize_known_facts,
    possible_biotic_states,
)
from app.agents.bayesian.network import validate_trained_model
from app.models.agent import BayesianResult, HypothesisCode, HypothesisProbability
from app.models.case import AgriculturalCase

AGENT_NAME = "bayesian"
AGENT_VERSION = "1.0.0"


class BayesianAgent:
    """Estima a probabilidade posterior de cada hipótese com uma rede treinada.

    A origem do modelo é explícita: o agente recebe uma rede já treinada (veja
    ``trainer.train_network``) e não treina nem lê arquivos. Na inferência recebe
    exclusivamente um ``AgriculturalCase``; o rótulo ``expected_class`` nunca
    é usado. Não depende do agente simbólico nem da API.
    """

    def __init__(self, model: DiscreteBayesianNetwork) -> None:
        validate_trained_model(model)
        # O mecanismo de inferência é criado uma única vez por instância.
        self._inference = VariableElimination(model)

    def analyze(self, case: AgriculturalCase) -> BayesianResult:
        """Calcula P(hipótese | evidências observadas).

        Raises:
            TypeError: se ``case`` não for exatamente um ``AgriculturalCase``
                (por exemplo, um ``LabeledCase``; use ``to_input_case()``).
        """
        if type(case) is not AgriculturalCase:
            raise TypeError(
                "BayesianAgent.analyze() espera um AgriculturalCase; recebido: "
                f"{type(case).__name__}. Para casos rotulados, use to_input_case()."
            )

        observed_states = discretize_case(case)
        posterior = self._inference.query(
            variables=[HYPOTHESIS], evidence=observed_states, show_progress=False
        )
        probabilities: dict[HypothesisCode, float] = {
            code: float(value)
            for code, value in zip(posterior.state_names[HYPOTHESIS], posterior.values)
        }
        return self._build_result(case.case_id, probabilities, observed_states)

    def analyze_partial(
        self, facts: Mapping[str, Any], case_id: str
    ) -> BayesianResult:
        """Calcula P(hipótese | fatos conhecidos), com ``None`` nos desconhecidos.

        Usa a mesma rede: variáveis sem evidência são marginalizadas. Se só parte dos
        indicadores bióticos for conhecida (insetos sim, manchas sem informação), a
        evidência é "um destes estados", somando a distribuição conjunta sobre eles.
        """
        evidence = discretize_known_facts(facts)
        biotic = possible_biotic_states(
            facts["insects_observed"], facts["spots_observed"]
        )
        observed_states = dict(evidence)
        if len(biotic) == 1:
            evidence[BIOTIC_INDICATORS] = biotic[0]
            observed_states[BIOTIC_INDICATORS] = biotic[0]
        elif len(biotic) < len(OBSERVABLE_STATES[BIOTIC_INDICATORS]):
            observed_states[BIOTIC_INDICATORS] = " ou ".join(biotic)
            return self._build_result(
                case_id, self._query_biotic_set(evidence, biotic), observed_states
            )

        posterior = self._inference.query(
            variables=[HYPOTHESIS], evidence=evidence, show_progress=False
        )
        probabilities: dict[HypothesisCode, float] = {
            code: float(value)
            for code, value in zip(posterior.state_names[HYPOTHESIS], posterior.values)
        }
        return self._build_result(case_id, probabilities, observed_states)

    def _query_biotic_set(
        self, evidence: dict[str, str], biotic: tuple[str, ...]
    ) -> dict[HypothesisCode, float]:
        joint = self._inference.query(
            variables=[HYPOTHESIS, BIOTIC_INDICATORS],
            evidence=evidence,
            show_progress=False,
        )
        reduced = joint.reduce([(BIOTIC_INDICATORS, biotic[0])], inplace=False)
        total = reduced.values.astype(float).copy()
        for state in biotic[1:]:
            total += joint.reduce([(BIOTIC_INDICATORS, state)], inplace=False).values
        total /= total.sum()
        return {
            code: float(value)
            for code, value in zip(reduced.state_names[HYPOTHESIS], total)
        }

    @staticmethod
    def _build_result(
        case_id: str,
        probabilities: dict[HypothesisCode, float],
        observed_states: dict[str, str],
    ) -> BayesianResult:
        # Ordem decrescente de probabilidade; empates desfeitos por H0..H4.
        ranking = sorted(probabilities.items(), key=lambda item: (-item[1], item[0]))

        return BayesianResult(
            agent_name=AGENT_NAME,
            agent_version=AGENT_VERSION,
            case_id=case_id,
            hypotheses=[
                HypothesisProbability(hypothesis=code, probability=probability)
                for code, probability in ranking
            ],
            most_likely_hypothesis=ranking[0][0],
            observed_states=observed_states,
        )

