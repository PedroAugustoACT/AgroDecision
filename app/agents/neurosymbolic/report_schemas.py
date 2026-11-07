"""Contratos da análise neuro-simbólica de relatos."""

from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.llm.schemas import CaseExtractionResponse
from app.models.agent import HypothesisCode
from app.models.neurosymbolic import AgreementStatus, HypothesisScore

RuleStatus = Literal["fired", "not_fired", "undetermined"]


class RuleAssessment(BaseModel):
    """Situação de uma regra diante de fatos possivelmente incompletos."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    rule_id: str
    hypothesis: HypothesisCode
    status: RuleStatus
    missing_fields: list[str]


class FactInference(BaseModel):
    """Parte simbólica e probabilística, calculada sem nenhuma chamada ao LLM."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    case_id: str
    most_likely_hypothesis: HypothesisCode
    tied_top: bool
    hypotheses: list[HypothesisScore]
    rule_assessments: list[RuleAssessment]
    agreement: AgreementStatus | None
    unknown_fields: list[str]
    decisive_fields: list[str]
    complete: bool
    observed_states: dict[str, str]
    explanation: str


class ReportAnalysisResult(FactInference):
    """Análise preliminar de um relato: fatos do LLM, inferência das regras e da rede.

    ``agreement`` é ``None`` quando nenhuma regra pôde ser decidida. ``decisive_fields``
    são os dados que, se informados, podem mudar o resultado de alguma regra. Com
    ``tied_top``, ``most_likely_hypothesis`` é só o desempate pela ordem H0 a H4 e não
    deve ser apresentada como conclusão: sem fatos, a distribuição é a inicial.
    """

    agent_name: str
    agent_version: str
    extraction: CaseExtractionResponse
    disclaimer: str
