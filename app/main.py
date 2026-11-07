"""Inicialização da aplicação FastAPI."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.errors import register_exception_handlers
from app.api.routes import router
from app.coordinator import build_coordinator
from app.llm.service import build_llm_service

logger = logging.getLogger(__name__)

# Origens do servidor de desenvolvimento do frontend (Vite, em frontend/).
FRONTEND_DEV_ORIGINS = ("http://localhost:5173", "http://127.0.0.1:5173")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Treina a rede e monta o coordenador uma vez por ciclo da aplicação.

    Se a inicialização falhar, a API continua no ar para ``/health`` e
    ``/cases/validate``, e as análises respondem HTTP 503.

    O serviço de LLM é opcional e não contata o Ollama aqui: uma configuração
    inválida apenas desativa as funções que dependem do LLM.
    """
    app.state.llm_service = None
    try:
        app.state.llm_service = build_llm_service()
    except Exception:
        logger.exception("Configuração do LLM inválida; integração desativada.")

    app.state.coordinator = None
    try:
        app.state.coordinator = build_coordinator(llm_service=app.state.llm_service)
    except Exception:
        logger.exception("Falha ao inicializar os agentes; análises indisponíveis.")

    yield

    app.state.coordinator = None
    if app.state.llm_service is not None:
        app.state.llm_service.close()
        app.state.llm_service = None


app = FastAPI(title="AgroDecision API", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=FRONTEND_DEV_ORIGINS,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)
register_exception_handlers(app)
app.include_router(router)
