"""Modelos de dados dos casos agrícolas do AgroDecision."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

NutritionalIndicator = Literal["baixo", "normal", "alto", "desconhecido"]


class AgriculturalCase(BaseModel):
    """Caso agrícola de entrada.

    Os intervalos são limites técnicos do protótipo, não recomendações
    agronômicas. O modelo usa validação estrita: nenhum valor é convertido
    silenciosamente (por exemplo, a string "true" não é aceita como booleano).
    """

    model_config = ConfigDict(extra="forbid", strict=True)

    case_id: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    crop: Literal["tomateiro"]
    soil_moisture: Annotated[float, Field(ge=0, le=100, allow_inf_nan=False)]
    temperature: Annotated[float, Field(ge=-10, le=60, allow_inf_nan=False)]
    days_since_last_irrigation: Annotated[int, Field(ge=0)]
    nutritional_indicator: NutritionalIndicator
    insects_observed: bool = False
    spots_observed: bool = False


class CaseValidationResponse(BaseModel):
    """Resposta do endpoint de validação de casos."""

    valid: bool
    message: str
    case: AgriculturalCase | None = None

