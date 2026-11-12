"""Base de casos curados: casos escritos à mão, com categoria e gabarito.

Diferente de ``tomato_cases.json`` (200 casos gerados para treinar e avaliar a rede),
esta base é pequena e cada caso foi escolhido para exercitar uma situação: casos
fáceis, ambíguos e com dados faltantes, alguns deles com discordância entre agentes.
O gabarito vem dos protocolos sintéticos, nunca da resposta de um agente.
"""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.models.agent import HypothesisCode
from app.models.case import (
    DaysSinceLastIrrigation,
    NutritionalIndicator,
    SoilMoisture,
    Temperature,
)

CaseCategory = Literal["facil", "ambiguo", "dados_faltantes"]
CriterionStatus = Literal["atendido", "nao_atendido", "indeterminado"]
AgentName = Literal["regras", "bayesiano", "neurosimbolico", "llm"]

NonEmpty = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class CuratedFacts(BaseModel):
    """Fatos do caso, com os limites de ``AgriculturalCase``; ``None`` = não informado."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    soil_moisture: SoilMoisture | None
    temperature: Temperature | None
    days_since_last_irrigation: DaysSinceLastIrrigation | None
    nutritional_indicator: NutritionalIndicator | None
    insects_observed: bool | None
    spots_observed: bool | None


class Gabarito(BaseModel):
    """Resposta esperada, derivada da leitura dos protocolos.

    ``criteria`` diz, para cada critério dos protocolos, se os dados informados o
    atendem. ``accepted_hypotheses`` são as respostas top-1 consideradas corretas:
    as hipóteses de critérios atendidos ou, se nenhum puder ser decidido, as que
    dependem dos dados que faltam. ``decisive_missing_fields`` são os dados que,
    se informados, podem mudar algum critério.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    accepted_hypotheses: Annotated[list[HypothesisCode], Field(min_length=1)]
    criteria: dict[str, CriterionStatus]
    decisive_missing_fields: list[str]
    rationale: NonEmpty


class ExpectedDisagreement(BaseModel):
    """Discordância prevista entre agentes, com o motivo."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    agents: Annotated[list[AgentName], Field(min_length=2)]
    description: NonEmpty


class CuratedCase(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    case_id: NonEmpty
    category: CaseCategory
    title: NonEmpty
    # Relato em texto livre, com os mesmos fatos, para o caminho com LLM.
    report: NonEmpty
    # ``None`` significa "não informado".
    facts: CuratedFacts
    gabarito: Gabarito
    expected_disagreement: ExpectedDisagreement | None = None

    @property
    def missing_fields(self) -> list[str]:
        return [field for field, value in self.facts.model_dump().items() if value is None]

    @model_validator(mode="after")
    def _category_matches_facts(self) -> "CuratedCase":
        if (self.category == "dados_faltantes") != bool(self.missing_fields):
            raise ValueError(
                "somente casos 'dados_faltantes' podem ter fatos não informados, "
                "e todos eles precisam ter ao menos um"
            )
        return self


class CuratedMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    name: NonEmpty
    version: NonEmpty
    synthetic: Literal[True]
    protocols_file: NonEmpty
    protocols_version: NonEmpty
    protocols_source: NonEmpty
    gabarito_method: NonEmpty
    disclaimer: NonEmpty


class CuratedCaseBase(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    metadata: CuratedMetadata
    cases: Annotated[list[CuratedCase], Field(min_length=10)]

    @model_validator(mode="after")
    def _unique_ids(self) -> "CuratedCaseBase":
        ids = [case.case_id for case in self.cases]
        if len(ids) != len(set(ids)):
            raise ValueError("case_id repetido na base de casos curados")
        return self
