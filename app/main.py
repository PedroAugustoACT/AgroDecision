"""Inicialização da aplicação FastAPI."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.errors import register_exception_handlers
from app.api.routes import router
from app.coordinator import build_coordinator

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Treina a rede e monta o coordenador uma vez por ciclo da aplicação.

    Se a inicialização falhar, a API continua no ar para ``/health`` e
    ``/cases/validate``, e as análises respondem HTTP 503.
    """
    app.state.coordinator = None
    try:
        app.state.coordinator = build_coordinator()
    except Exception:
        logger.exception("Falha ao inicializar os agentes; análises indisponíveis.")
    yield
    app.state.coordinator = None


app = FastAPI(title="AgroDecision API", lifespan=lifespan)
register_exception_handlers(app)
app.include_router(router)
