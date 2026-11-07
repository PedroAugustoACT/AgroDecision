"""Contrato de saída do coordenador (análise consolidada dos três agentes)."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.agent import AgentResult, BayesianResult, HypothesisCode
from app.models.neurosymbolic import AgreementStatus, NeuroSymbolicResult


class TrainingProvenance(BaseModel):
    """Origem dos dados usados no treinamento da Rede Bayesiana em execução."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    dataset_name: str
    dataset_version: str
    dataset_seed: int
    training_cases: Annotated[int, Field(ge=1)]
    synthetic: bool


class AnalysisTraceability(BaseModel):
    """Dados para reproduzir a análise.

    Complementa o que os resultados já registram: nome e versão de cada agente,
    regras ativadas, estados observados e peso simbólico aplicado.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    coordinator_version: str
    bayesian_training: TrainingProvenance


class AgriculturalAnalysisResponse(BaseModel):
    """Resultados dos três agentes para um caso, consolidados pelo coordenador.

    ``symbolic_result`` e ``bayesian_result`` são os resultados originais usados
    na fusão. ``final_hypothesis`` e ``agreement`` são os valores do agente
    neuro-simbólico: o coordenador não elege um agente vencedor nem recalcula nada.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    case_id: str
    crop: str
    symbolic_result: AgentResult
    bayesian_result: BayesianResult
    neurosymbolic_result: NeuroSymbolicResult
    final_hypothesis: Annotated[
        HypothesisCode,
        Field(description="Hipótese de maior pontuação do agente neuro-simbólico."),
    ]
    agreement: Annotated[
        AgreementStatus,
        Field(description="Concordância entre os agentes simbólico e Bayesiano."),
    ]
    traceability: AnalysisTraceability
    disclaimer: str

    @model_validator(mode="after")
    def check_consistency(self) -> "AgriculturalAnalysisResponse":
        """Garante que os campos consolidados refletem o resultado integrado."""
        integrated = self.neurosymbolic_result
        if self.case_id != integrated.case_id:
            raise ValueError("case_id difere do resultado integrado")
        if (
            self.symbolic_result != integrated.symbolic_result
            or self.bayesian_result != integrated.bayesian_result
        ):
            raise ValueError("os resultados individuais diferem dos usados na fusão")
        if self.final_hypothesis != integrated.most_likely_hypothesis:
            raise ValueError(
                "final_hypothesis deve ser a hipótese do agente neuro-simbólico "
                f"({integrated.most_likely_hypothesis}); "
                f"recebido: {self.final_hypothesis}"
            )
        if self.agreement != integrated.agreement:
            raise ValueError(
                f"agreement deve ser {integrated.agreement}; recebido: {self.agreement}"
            )
        return self
