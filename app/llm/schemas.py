"""Contratos da integração com o LLM.

Os modelos ``Model*`` descrevem a saída bruta do modelo de linguagem, sempre
tratada como não confiável. Os demais são contratos da API.
"""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.models.case import (
    DaysSinceLastIrrigation,
    NutritionalIndicator,
    SoilMoisture,
    Temperature,
)

MAX_REPORT_LENGTH = 2000

FieldStatus = Literal["identified", "not_reported", "needs_confirmation"]
LLMStatus = Literal["available", "unavailable", "model_not_found", "disabled"]


class ExtractionRequest(BaseModel):
    """Relato textual do usuário."""

    model_config = ConfigDict(extra="forbid", strict=True)

    text: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=1, max_length=MAX_REPORT_LENGTH
        ),
    ]


class _ModelClaim(BaseModel):
    """Afirmação do modelo; o trecho vem antes para ancorar o valor no relato."""

    model_config = ConfigDict(extra="forbid", strict=True)

    source_text: str | None


class ModelNumberClaim(_ModelClaim):
    value: float | None


class ModelIntegerClaim(_ModelClaim):
    value: int | None


class ModelIndicatorClaim(_ModelClaim):
    value: NutritionalIndicator | None


class ModelBooleanClaim(_ModelClaim):
    value: bool | None


class ModelExtractionOutput(BaseModel):
    """Saída bruta da extração; os limites são aplicados depois, campo a campo."""

    model_config = ConfigDict(extra="forbid", strict=True)

    soil_moisture: ModelNumberClaim
    temperature: ModelNumberClaim
    days_since_last_irrigation: ModelIntegerClaim
    nutritional_indicator: ModelIndicatorClaim
    insects_observed: ModelBooleanClaim
    spots_observed: ModelBooleanClaim


class ExtractedAgriculturalData(BaseModel):
    """Campos de ``AgriculturalCase`` que um relato pode informar.

    Mesmos tipos e limites do caso, mas ``None`` significa "desconhecido": não há
    valor padrão, pois ausência de informação não equivale a ``False``. ``case_id``
    e ``crop`` não vêm do relato.
    """

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    soil_moisture: SoilMoisture | None
    temperature: Temperature | None
    days_since_last_irrigation: DaysSinceLastIrrigation | None
    nutritional_indicator: NutritionalIndicator | None
    insects_observed: bool | None
    spots_observed: bool | None


class FieldSource(BaseModel):
    """De onde veio um campo extraído.

    ``source_text`` é sempre um trecho literal do relato. ``note`` explica por que
    o campo requer confirmação.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    status: FieldStatus
    source_text: str | None = None
    note: str | None = None


class ExtractionFieldSources(BaseModel):
    """Proveniência de todos os campos, inclusive os não identificados."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    soil_moisture: FieldSource
    temperature: FieldSource
    days_since_last_irrigation: FieldSource
    nutritional_indicator: FieldSource
    insects_observed: FieldSource
    spots_observed: FieldSource


class CaseExtractionResponse(BaseModel):
    """Dados para revisão do usuário; nunca são enviados à análise automaticamente."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    extracted_data: ExtractedAgriculturalData
    field_sources: ExtractionFieldSources
    model: str


class ModelExplanationOutput(BaseModel):
    """Saída bruta da explicação, em seções verificadas separadamente."""

    model_config = ConfigDict(extra="forbid", strict=True)

    final_result: Annotated[str, Field(min_length=1)]
    evidence: Annotated[str, Field(min_length=1)]
    probabilities: Annotated[str, Field(min_length=1)]
    agent_relationship: Annotated[str, Field(min_length=1)]


class ExplanationMetadata(BaseModel):
    """Metadados técnicos da geração, quando o Ollama os informa."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    attempts: int
    duration_ms: int | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None


class CaseExplanationResponse(BaseModel):
    """Texto explicativo. Não repete nem recalcula os resultados dos agentes."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    case_id: str
    explanation: str
    model: str
    metadata: ExplanationMetadata


class LLMStatusResponse(BaseModel):
    """Diagnóstico da integração, separado da prontidão dos agentes."""

    status: LLMStatus
    model: str | None = None
