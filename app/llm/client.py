"""Comunicação HTTP com a API nativa do Ollama."""

import logging
from typing import Any, Literal

import httpx
from pydantic import BaseModel, ConfigDict, ValidationError

from app.llm.config import OllamaSettings
from app.llm.errors import (
    LLMInvalidResponseError,
    LLMModelNotFoundError,
    LLMTimeoutError,
    LLMUnavailableError,
)

logger = logging.getLogger(__name__)

# Temperatura zero: a mesma entrada tende a gerar a mesma saída. ``num_predict``
# limita a geração; ``num_ctx`` evita truncar o prompt silenciosamente.
GENERATION_OPTIONS = {"temperature": 0, "num_ctx": 4096, "num_predict": 1024}

ModelAvailability = Literal["available", "model_not_found"]


class ChatCompletion(BaseModel):
    """Conteúdo gerado e metadados técnicos de uma chamada ao modelo."""

    model_config = ConfigDict(frozen=True)

    content: str
    duration_ms: int | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None


class _Message(BaseModel):
    content: str


class _ChatResponse(BaseModel):
    message: _Message
    done_reason: str | None = None
    total_duration: int | None = None
    prompt_eval_count: int | None = None
    eval_count: int | None = None


class _ModelEntry(BaseModel):
    name: str


class _TagsResponse(BaseModel):
    models: list[_ModelEntry]


class OllamaClient:
    """Cliente mínimo de ``/api/chat`` e ``/api/tags``.

    Criar o cliente não abre conexão: o Ollama só é contatado quando uma
    funcionalidade de LLM é usada.
    """

    def __init__(
        self,
        settings: OllamaSettings,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.model = settings.model
        self._http = httpx.Client(
            base_url=settings.base_url,
            timeout=settings.timeout_seconds,
            transport=transport,
        )

    def close(self) -> None:
        self._http.close()

    def chat(self, system: str, user: str, schema: dict[str, Any]) -> ChatCompletion:
        """Envia uma conversa e exige saída no formato de ``schema``.

        Raises:
            app.llm.errors.LLMError: em qualquer falha; nada parcial é devolvido.
        """
        response = self._request(
            "POST",
            "/api/chat",
            json={
                "model": self.model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                "format": schema,
                "stream": False,
                "think": False,
                "options": GENERATION_OPTIONS,
            },
        )
        body = self._parse(response, _ChatResponse)
        if body.done_reason == "length" or not body.message.content.strip():
            logger.warning("Ollama devolveu resposta vazia ou truncada.")
            raise LLMInvalidResponseError
        return ChatCompletion(
            content=body.message.content,
            duration_ms=(
                None if body.total_duration is None else body.total_duration // 1_000_000
            ),
            prompt_tokens=body.prompt_eval_count,
            completion_tokens=body.eval_count,
        )

    def check_model(self) -> ModelAvailability:
        """Consulta se o modelo configurado está instalado, sem carregá-lo.

        Raises:
            app.llm.errors.LLMError: se o serviço não responder corretamente.
        """
        tags = self._parse(self._request("GET", "/api/tags"), _TagsResponse)
        names = {entry.name for entry in tags.models}
        # O Ollama lista "modelo:latest" mesmo quando a etiqueta é omitida.
        if self.model in names or f"{self.model}:latest" in names:
            return "available"
        return "model_not_found"

    def _request(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        try:
            response = self._http.request(method, path, **kwargs)
        except httpx.TimeoutException as error:
            logger.warning("Tempo limite ao chamar o Ollama em %s.", path)
            raise LLMTimeoutError from error
        except httpx.HTTPError as error:
            logger.warning("Falha de conexão com o Ollama em %s: %s", path, error)
            raise LLMUnavailableError from error

        if response.is_success:
            return response
        logger.warning("Ollama respondeu HTTP %s em %s.", response.status_code, path)
        if response.status_code == 404:
            raise LLMModelNotFoundError
        if response.status_code >= 500:
            raise LLMUnavailableError
        raise LLMInvalidResponseError

    @staticmethod
    def _parse[T: BaseModel](response: httpx.Response, model: type[T]) -> T:
        try:
            return model.model_validate_json(response.content)
        except ValidationError as error:
            logger.warning("Corpo inesperado do Ollama: %s", error)
            raise LLMInvalidResponseError from error
