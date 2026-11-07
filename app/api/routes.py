"""Rotas da AgroDecision API."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request

from app.agents.neurosymbolic.report_schemas import ReportAnalysisResult
from app.api.errors import ErrorResponse, LLMErrorResponse
from app.coordinator import AnalysisCoordinator
from app.llm.errors import LLMDisabledError
from app.llm.schemas import (
    CaseExplanationResponse,
    CaseExtractionResponse,
    ExtractionRequest,
    LLMStatusResponse,
)
from app.llm.service import LLMService
from app.models.agent import AgentResult, BayesianResult
from app.models.analysis import AgriculturalAnalysisResponse
from app.models.case import AgriculturalCase, CaseValidationResponse
from app.models.llm_agent import LLMAgentResult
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
LLM_ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    502: {"model": LLMErrorResponse, "description": "Resposta inválida do modelo."},
    503: {
        "model": LLMErrorResponse,
        "description": "Ollama desativado ou indisponível, ou modelo não encontrado.",
    },
    504: {"model": LLMErrorResponse, "description": "Tempo limite do modelo excedido."},
}
LLM_AGENT_RESPONSES: dict[int | str, dict[str, Any]] = {
    **LLM_ERROR_RESPONSES,
    500: ANALYSIS_ERROR_RESPONSES[500],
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


def get_optional_llm_service(request: Request) -> LLMService | None:
    """Devolve o serviço de LLM, ou ``None`` se a integração estiver desativada."""
    return getattr(request.app.state, "llm_service", None)


OptionalLLMServiceDep = Annotated[LLMService | None, Depends(get_optional_llm_service)]


def get_llm_service(service: OptionalLLMServiceDep) -> LLMService:
    if service is None:
        raise LLMDisabledError
    return service


CoordinatorDep = Annotated[AnalysisCoordinator, Depends(get_coordinator)]
LLMServiceDep = Annotated[LLMService, Depends(get_llm_service)]


@router.get("/health")
def health() -> dict[str, str]:
    """Verifica se a API está em execução."""
    return {"status": "ok"}


@router.get("/health/ready", responses=UNAVAILABLE_RESPONSE)
def readiness(coordinator: CoordinatorDep) -> dict[str, str]:
    """Verifica se os agentes foram inicializados e aceitam análises."""
    return {"status": "ready"}


@router.get("/health/llm")
def llm_status(service: OptionalLLMServiceDep) -> LLMStatusResponse:
    """Diagnostica o LLM local. Não faz parte da prontidão dos agentes."""
    return LLMStatusResponse(status="disabled") if service is None else service.status()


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


@router.post("/cases/analyze/llm", responses=LLM_AGENT_RESPONSES)
def analyze_case_llm(
    case: AgriculturalCase, coordinator: CoordinatorDep
) -> LLMAgentResult:
    """Executa o agente LLM: avalia o caso contra os protocolos sintéticos.

    É uma opinião ao lado dos demais agentes e não define a hipótese final. Exige o
    Ollama, por isso não faz parte de ``POST /cases/analyze``.
    """
    return coordinator.analyze_llm(case)


@router.post("/cases/analyze/report", responses=LLM_AGENT_RESPONSES)
def analyze_report(
    request: ExtractionRequest, coordinator: CoordinatorDep
) -> ReportAnalysisResult:
    """Análise neuro-simbólica preliminar de um relato.

    O LLM extrai os fatos; as regras e a rede raciocinam sobre eles, inclusive com
    dados ausentes. Não substitui a análise do caso confirmado pelo usuário.
    """
    return coordinator.analyze_report(request.text)


@router.post("/cases/extract", responses=LLM_ERROR_RESPONSES)
def extract_case(
    request: ExtractionRequest, service: LLMServiceDep
) -> CaseExtractionResponse:
    """Extrai de um relato os campos sustentados pelo texto, para revisão.

    Não executa nenhum agente: o usuário confirma os dados e os envia a
    ``POST /cases/analyze``.
    """
    return service.extract(request.text)


@router.post("/cases/explain", responses=LLM_ERROR_RESPONSES)
def explain_analysis(
    analysis: AgriculturalAnalysisResponse, service: LLMServiceDep
) -> CaseExplanationResponse:
    """Explica em texto uma análise já concluída, sem executar os agentes de novo.

    A explicação não substitui os resultados estruturados, que continuam sendo a
    referência. Não é diagnóstico agronômico.
    """
    return service.explain(analysis)
