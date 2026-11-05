"""Agente neuro-simbólico: integra os agentes simbólico e Bayesiano."""

from app.agents.bayesian.agent import BayesianAgent
from app.agents.neurosymbolic.fusion import (
    FusionConfig,
    build_explanation,
    classify_agreement,
    close_hypotheses,
    fuse,
    rank,
)
from app.agents.symbolic.agent import SymbolicAgent
from app.models.case import AgriculturalCase
from app.models.neurosymbolic import HypothesisScore, NeuroSymbolicResult

AGENT_NAME = "neurosymbolic"
AGENT_VERSION = "1.0.0"


class NeuroSymbolicAgent:
    """Combina as regras explícitas e as probabilidades Bayesianas de um caso.

    Reutiliza as interfaces públicas dos dois agentes, recebidos já construídos
    (o agente Bayesiano com a rede treinada), e não treina nem lê arquivos. Na
    análise recebe somente um ``AgriculturalCase``; o rótulo ``expected_class`` não
    é conhecido nem usado. Não usa redes neurais nem LLM: a integração é a
    combinação explícita descrita em ``fusion.py``.
    """

    def __init__(
        self,
        symbolic_agent: SymbolicAgent,
        bayesian_agent: BayesianAgent,
        config: FusionConfig | None = None,
    ) -> None:
        self._symbolic_agent = symbolic_agent
        self._bayesian_agent = bayesian_agent
        self._config = config or FusionConfig()

    @property
    def config(self) -> FusionConfig:
        return self._config

    def analyze(self, case: AgriculturalCase) -> NeuroSymbolicResult:
        """Executa os dois agentes e integra seus resultados.

        Raises:
            TypeError: se ``case`` não for exatamente um ``AgriculturalCase``
                (por exemplo, um ``LabeledCase``; use ``to_input_case()``).
        """
        if type(case) is not AgriculturalCase:
            raise TypeError(
                "NeuroSymbolicAgent.analyze() espera um AgriculturalCase; recebido: "
                f"{type(case).__name__}. Para casos rotulados, use to_input_case()."
            )

        symbolic = self._symbolic_agent.analyze(case)
        bayesian = self._bayesian_agent.analyze(case)

        outcome = fuse(symbolic, bayesian, self._config)
        ranking = rank(outcome.scores)
        agreement = classify_agreement(symbolic, bayesian)
        bayesian_close = close_hypotheses(outcome.bayesian, self._config.tie_margin)
        final_close = close_hypotheses(outcome.scores, self._config.tie_margin)

        return NeuroSymbolicResult(
            agent_name=AGENT_NAME,
            agent_version=AGENT_VERSION,
            case_id=case.case_id,
            most_likely_hypothesis=ranking[0],
            hypotheses=[
                HypothesisScore(
                    hypothesis=hypothesis,
                    score=outcome.scores[hypothesis],
                    bayesian_probability=outcome.bayesian[hypothesis],
                    symbolic_support=outcome.symbolic_support[hypothesis],
                    supporting_rules=outcome.supporting_rules[hypothesis],
                )
                for hypothesis in ranking
            ],
            agreement=agreement,
            symbolic_weight_applied=outcome.symbolic_weight_applied,
            bayesian_close_hypotheses=bayesian_close,
            final_close_hypotheses=final_close,
            symbolic_result=symbolic,
            bayesian_result=bayesian,
            explanation=build_explanation(
                outcome,
                symbolic,
                bayesian,
                agreement,
                bayesian_close,
                final_close,
                ranking[0],
            ),
        )

