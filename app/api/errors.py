"""Tradução de erros em respostas HTTP controladas.

Os detalhes técnicos ficam no log do servidor; o cliente recebe apenas ``detail``.
"""

import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.coordinator import AgentExecutionError
from app.llm.errors import LLMError

logger = logging.getLogger(__name__)


class ErrorResponse(BaseModel):
    """Corpo das respostas de erro 500 e 503."""

    detail: str


class LLMErrorResponse(ErrorResponse):
    """Corpo das falhas da integração com o LLM; ``code`` identifica o tipo."""

    code: str


def handle_agent_failure(request: Request, error: Exception) -> JSONResponse:
    """Falha de agente; o coordenador já registrou a causa no log."""
    return JSONResponse(status_code=500, content={"detail": str(error)})


def handle_llm_failure(request: Request, error: LLMError) -> JSONResponse:
    """Falha do LLM; a causa técnica já foi registrada no log."""
    return JSONResponse(
        status_code=error.status_code,
        content={"detail": str(error), "code": error.code},
    )


def handle_unexpected_error(request: Request, error: Exception) -> JSONResponse:
    logger.error(
        "Erro inesperado em %s %s.",
        request.method,
        request.url.path,
        exc_info=error,
    )
    return JSONResponse(status_code=500, content={"detail": "Erro interno inesperado."})


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AgentExecutionError, handle_agent_failure)
    app.add_exception_handler(LLMError, handle_llm_failure)
    app.add_exception_handler(Exception, handle_unexpected_error)
