"""Rotas da AgroDecision API."""

from fastapi import APIRouter

from app.models.case import AgriculturalCase, CaseValidationResponse

router = APIRouter()


@router.get("/health")
def health() -> dict[str, str]:
    """Verifica se a API está em execução."""
    return {"status": "ok"}


@router.post("/cases/validate")
def validate_case(case: AgriculturalCase) -> CaseValidationResponse:
    """Valida a estrutura e os valores de um caso agrícola.

    Entradas inválidas são rejeitadas com HTTP 422 pelo FastAPI/Pydantic.
    Este endpoint não realiza nenhum diagnóstico agrícola.
    """
    return CaseValidationResponse(
        valid=True,
        message="Caso validado com sucesso.",
        case=case,
    )

