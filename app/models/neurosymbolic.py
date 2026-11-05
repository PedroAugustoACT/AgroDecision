"""Contrato de saída do agente neuro-simbólico (integração híbrida)."""

from typing import Annotated, Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.agent import AgentResult, BayesianResult, HypothesisCode

AgreementStatus = Literal["agreement", "partial_agreement", "divergence"]

Probability = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]


class HypothesisScore(BaseModel):
    """Pontuação híbrida de uma hipótese e as parcelas que a compõem.

    ``score = (1 - w) * bayesian_probability + w * symbolic_support``, em que
    ``w`` é ``NeuroSymbolicResult.symbolic_weight_applied``.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    hypothesis: HypothesisCode
    score: Probability
    bayesian_probability: Probability
    symbolic_support: Probability
    supporting_rules: list[str]


class NeuroSymbolicResult(BaseModel):
    """Resultado integrado dos agentes simbólico e Bayesiano para um caso.

    Preserva os resultados originais dos dois agentes (``symbolic_result`` e
    ``bayesian_result``, que contêm as evidências e as probabilidades usadas) para
    comparação e auditoria. As pontuações são sintéticas e experimentais; não são
    estimativas agronômicas nem diagnóstico. H0 indica apenas ausência de
    evidências detectadas pelas regras, não que a planta esteja saudável.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    agent_name: str
    agent_version: str
    case_id: str
    most_likely_hypothesis: HypothesisCode
    hypotheses: list[HypothesisScore]
    agreement: AgreementStatus
    symbolic_weight_applied: Probability
    bayesian_close_hypotheses: list[HypothesisCode]
    final_close_hypotheses: list[HypothesisCode]
    symbolic_result: AgentResult
    bayesian_result: BayesianResult
    explanation: str

    @model_validator(mode="after")
    def check_consistency(self) -> "NeuroSymbolicResult":
        """Verifica distribuição, ordenação e coerência com os resultados originais."""
        codes = [item.hypothesis for item in self.hypotheses]
        if sorted(codes) != sorted(get_args(HypothesisCode)):
            raise ValueError(
                f"hypotheses deve conter H0 a H4 exatamente uma vez; recebido: {codes}"
            )

        total = sum(item.score for item in self.hypotheses)
        if abs(total - 1.0) > 1e-6:
            raise ValueError(f"as pontuações devem somar 1; soma = {total}")

        scores = [item.score for item in self.hypotheses]
        if scores != sorted(scores, reverse=True):
            raise ValueError("hypotheses deve estar em ordem decrescente de pontuação")

        if self.most_likely_hypothesis != codes[0]:
            raise ValueError(
                "most_likely_hypothesis deve ser a primeira hipótese da lista "
                f"({codes[0]}); recebido: {self.most_likely_hypothesis}"
            )

        if not (
            self.case_id == self.symbolic_result.case_id == self.bayesian_result.case_id
        ):
            raise ValueError("case_id difere entre o resultado integrado e os originais")
        return self

