"""Rotas da AgroDecision API."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request

from app.api.errors import ErrorResponse
from app.coordinator import AnalysisCoordinator
from app.models.agent import AgentResult, BayesianResult
from app.models.analysis import AgriculturalAnalysisResponse
from app.models.case import AgriculturalCase, CaseValidationResponse
from app.models.neurosymbolic import NeuroSymbolicResult

router = APIRouter()

UNAVAILABLE_RESPONSE: dict[int | str, dict[str, Any]] = {
    503: {
        "model": ErrorResponse,
        "description": "Agentes não inicializados; nenhuma análise é executada.",
    },
}
ANALYSIS_ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    **UNAVAILABLE_RESPONSE,
    500: {
        "model": ErrorResponse,
        "description": "Falha de um agente ou erro interno inesperado.",
    },
}


def get_coordinator(request: Request) -> AnalysisCoordinator:
    """Devolve o coordenador criado no ``lifespan`` da aplicação."""
    coordinator = getattr(request.app.state, "coordinator", None)
    if coordinator is None:
        raise HTTPException(
            status_code=503,
            detail="Serviço de análise indisponível: agentes não inicializados.",
        )
    return coordinator


CoordinatorDep = Annotated[AnalysisCoordinator, Depends(get_coordinator)]


@router.get("/health")
def health() -> dict[str, str]:
    """Verifica se a API está em execução."""
    return {"status": "ok"}


@router.get("/health/ready", responses=UNAVAILABLE_RESPONSE)
def readiness(coordinator: CoordinatorDep) -> dict[str, str]:
    """Verifica se os agentes foram inicializados e aceitam análises."""
    return {"status": "ready"}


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


@router.post("/cases/analyze", responses=ANALYSIS_ERROR_RESPONSES)
def analyze_case(
    case: AgriculturalCase, coordinator: CoordinatorDep
) -> AgriculturalAnalysisResponse:
    """Executa os três agentes e consolida os resultados.

    Resultado experimental sobre dados sintéticos; não é diagnóstico agronômico.
    """
    return coordinator.analyze(case)


@router.post("/cases/analyze/symbolic", responses=ANALYSIS_ERROR_RESPONSES)
def analyze_case_symbolic(
    case: AgriculturalCase, coordinator: CoordinatorDep
) -> AgentResult:
    """Executa somente o agente simbólico: hipóteses e evidências das regras.

    Resultado experimental sobre dados sintéticos; não é diagnóstico agronômico.
    """
    return coordinator.analyze_symbolic(case)


@router.post("/cases/analyze/bayesian", responses=ANALYSIS_ERROR_RESPONSES)
def analyze_case_bayesian(
    case: AgriculturalCase, coordinator: CoordinatorDep
) -> BayesianResult:
    """Executa somente o agente Bayesiano: distribuição das cinco hipóteses.

    Resultado experimental sobre dados sintéticos; não é diagnóstico agronômico.
    """
    return coordinator.analyze_bayesian(case)


@router.post("/cases/analyze/neurosymbolic", responses=ANALYSIS_ERROR_RESPONSES)
def analyze_case_neurosymbolic(
    case: AgriculturalCase, coordinator: CoordinatorDep
) -> NeuroSymbolicResult:
    """Executa a análise híbrida, com os resultados dos agentes que a compõem.

    Resultado experimental sobre dados sintéticos; não é diagnóstico agronômico.
    """
    return coordinator.analyze_neurosymbolic(case)
