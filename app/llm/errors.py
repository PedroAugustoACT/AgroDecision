"""Falhas da integração com o LLM.

``code`` é um contrato estável com o frontend. As mensagens são seguras para o
cliente; a causa técnica fica em ``__cause__`` e no log do servidor.
"""

from typing import ClassVar


class LLMError(Exception):
    """Base das falhas; nenhuma delas afeta a análise dos agentes."""

    status_code: ClassVar[int]
    code: ClassVar[str]
    message: ClassVar[str]

    def __init__(self) -> None:
        super().__init__(self.message)


class LLMDisabledError(LLMError):
    status_code = 503
    code = "llm_disabled"
    message = "Integração com o LLM desativada."


class LLMUnavailableError(LLMError):
    status_code = 503
    code = "llm_unavailable"
    message = "Serviço Ollama indisponível."


class LLMModelNotFoundError(LLMError):
    status_code = 503
    code = "llm_model_not_found"
    message = "Modelo configurado não encontrado no Ollama."


class LLMTimeoutError(LLMError):
    status_code = 504
    code = "llm_timeout"
    message = "O modelo não respondeu dentro do tempo limite."


class LLMInvalidResponseError(LLMError):
    status_code = 502
    code = "llm_invalid_response"
    message = "O modelo produziu uma resposta inválida."
