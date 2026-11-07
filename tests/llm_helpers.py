"""Apoio aos testes do LLM: um Ollama simulado na camada HTTP."""

import json
from collections.abc import Callable
from typing import Any

import httpx

from app.llm.client import OllamaClient
from app.llm.config import OllamaSettings
from app.llm.service import LLMService

TEST_MODEL = "modelo-teste:1b"


def make_settings(**overrides: Any) -> OllamaSettings:
    """Configuração isolada do ambiente e de qualquer arquivo ``.env``."""
    values = {"model": TEST_MODEL, "timeout_seconds": 5, **overrides}
    return OllamaSettings(_env_file=None, **values)


def chat_response(content: str, **overrides: Any) -> httpx.Response:
    body = {
        "message": {"role": "assistant", "content": content},
        "done": True,
        "done_reason": "stop",
        "total_duration": 2_500_000_000,
        "prompt_eval_count": 100,
        "eval_count": 50,
        **overrides,
    }
    return httpx.Response(200, json=body)


class FakeOllama:
    """Responde em ordem as saídas programadas e registra as requisições."""

    def __init__(self, *outputs: str | httpx.Response | Exception) -> None:
        self.outputs = list(outputs)
        self.requests: list[dict[str, Any]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(json.loads(request.content) if request.content else {})
        output = self.outputs.pop(0) if len(self.outputs) > 1 else self.outputs[0]
        if isinstance(output, Exception):
            raise output
        if isinstance(output, httpx.Response):
            return output
        return chat_response(output)


def make_client(
    handler: Callable[[httpx.Request], httpx.Response],
) -> OllamaClient:
    return OllamaClient(make_settings(), transport=httpx.MockTransport(handler))


def make_service(handler: Callable[[httpx.Request], httpx.Response]) -> LLMService:
    return LLMService(make_client(handler))


def claim(value: Any = None, source_text: str | None = None) -> dict[str, Any]:
    return {"source_text": source_text, "value": value}


def extraction_output(**claims: dict[str, Any]) -> str:
    """JSON de extração em que os campos omitidos não foram identificados."""
    fields = (
        "soil_moisture",
        "temperature",
        "days_since_last_irrigation",
        "nutritional_indicator",
        "insects_observed",
        "spots_observed",
    )
    return json.dumps({field: claims.get(field, claim()) for field in fields})


def explanation_output(**overrides: str) -> str:
    sections = {
        "final_result": "A hipótese final é H1 (Estresse hídrico), pontuação 0,784.",
        "evidence": "O agente simbólico ativou a regra RULE_WATER_001.",
        "probabilities": "O agente Bayesiano indica H1 com probabilidade 90,64%.",
        "agent_relationship": "Entre os agentes houve concordância parcial.",
        **overrides,
    }
    return json.dumps(sections)
