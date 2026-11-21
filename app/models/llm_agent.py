"""Contratos do agente LLM e dos protocolos sintéticos que ele consulta."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.agent import HypothesisCode


class ProtocolCriterion(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    criterion_id: str
    text: str


class Protocol(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    protocol_id: str
    hypothesis: HypothesisCode
    title: str
    criteria: Annotated[list[ProtocolCriterion], Field(min_length=1)]


class ProtocolMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str
    version: str
    synthetic: bool
    description: str
    # De onde vêm os critérios. Os protocolos são sintéticos: a fonte são as regras do agente simbólico.
    source: str


class ProtocolSet(BaseModel):
    """Protocolos fictícios fornecidos ao agente; não são orientações validadas."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    metadata: ProtocolMetadata
    protocols: Annotated[list[Protocol], Field(min_length=1)]


class ProtocolCitation(BaseModel):
    """Critério citado. O texto vem do arquivo de protocolos, nunca do modelo."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    protocol_id: str
    protocol_title: str
    criterion_id: str
    criterion_text: str


class LLMHypothesisAssessment(BaseModel):
    """Hipótese apontada pelo agente, com a justificativa e o critério citado."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    hypothesis: HypothesisCode
    justification: str
    citation: ProtocolCitation


class LLMAgentResult(BaseModel):
    """Resultado do agente LLM para um caso.

    É uma opinião ao lado das demais: não define ``final_hypothesis``. Não contém
    probabilidades, pois o modelo não fornece valores calibrados.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    agent_name: str
    agent_version: str
    case_id: str
    model: str
    protocols_version: str
    most_likely_hypothesis: HypothesisCode
    assessments: Annotated[list[LLMHypothesisAssessment], Field(min_length=1)]
    attempts: int
    disclaimer: str

    @model_validator(mode="after")
    def check_consistency(self) -> "LLMAgentResult":
        """A hipótese principal é a primeira avaliada, e H0 não coexiste com outras."""
        codes = [item.hypothesis for item in self.assessments]
        if self.most_likely_hypothesis != codes[0]:
            raise ValueError("most_likely_hypothesis deve ser a primeira avaliada")
        if len(set(codes)) != len(codes):
            raise ValueError("hipóteses repetidas nas avaliações")
        if "H0" in codes and len(codes) > 1:
            raise ValueError("H0 não pode coexistir com outras hipóteses")
        return self
