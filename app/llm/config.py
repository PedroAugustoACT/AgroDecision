"""Configuração da integração com o Ollama, lida de variáveis de ambiente."""

from pathlib import Path
from typing import Annotated
from urllib.parse import urlsplit

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = Path(__file__).resolve().parents[2] / ".env"
LOOPBACK_HOSTS = ("localhost", "127.0.0.1", "::1")


class OllamaSettings(BaseSettings):
    """Endereço, modelo, timeout e ativação do LLM local.

    Relatos não podem sair da máquina: endereços fora do loopback e modelos
    ``*-cloud`` do Ollama, executados em servidores externos, são recusados.
    """

    model_config = SettingsConfigDict(
        env_prefix="OLLAMA_", env_file=ENV_FILE, extra="ignore", frozen=True
    )

    enabled: bool = True
    base_url: str = "http://localhost:11434"
    model: Annotated[str, Field(min_length=1)] = "qwen3:4b"
    timeout_seconds: Annotated[float, Field(gt=0, allow_inf_nan=False)] = 60

    @field_validator("base_url")
    @classmethod
    def check_local_url(cls, value: str) -> str:
        if urlsplit(value).hostname not in LOOPBACK_HOSTS:
            raise ValueError("OLLAMA_BASE_URL deve apontar para a máquina local")
        return value.rstrip("/")

    @field_validator("model")
    @classmethod
    def check_local_model(cls, value: str) -> str:
        if value.endswith("cloud"):
            raise ValueError("OLLAMA_MODEL não pode ser um modelo de nuvem")
        return value
