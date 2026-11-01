"""Inicialização da aplicação FastAPI."""

from fastapi import FastAPI

from app.api.routes import router

app = FastAPI(title="AgroDecision API")
app.include_router(router)

