"""Testes unitários do cliente e da configuração. Ollama simulado em HTTP."""

import httpx
import pytest
from pydantic import ValidationError

from app.llm.client import GENERATION_OPTIONS
from app.llm.config import OllamaSettings
from app.llm.errors import (
    LLMInvalidResponseError,
    LLMModelNotFoundError,
    LLMTimeoutError,
    LLMUnavailableError,
)
from tests.llm_helpers import (
    FakeOllama,
    TEST_MODEL,
    chat_response,
    make_client,
    make_settings,
)

SCHEMA = {"type": "object"}


def test_settings_defaults_describe_a_local_service():
    settings = OllamaSettings(_env_file=None)

    assert settings.enabled is True
    assert settings.base_url == "http://localhost:11434"
    assert settings.model == "qwen3:4b"
    assert settings.timeout_seconds == 60


def test_settings_are_read_from_the_environment(monkeypatch):
    monkeypatch.setenv("OLLAMA_MODEL", "outro:7b")
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://127.0.0.1:9999/")
    monkeypatch.setenv("OLLAMA_TIMEOUT_SECONDS", "12.5")
    monkeypatch.setenv("OLLAMA_ENABLED", "false")

    settings = OllamaSettings(_env_file=None)

    assert settings.model == "outro:7b"
    assert settings.base_url == "http://127.0.0.1:9999"
    assert settings.timeout_seconds == 12.5
    assert settings.enabled is False


@pytest.mark.parametrize(
    "overrides",
    [
        {"base_url": "https://ollama.com"},
        {"base_url": "http://192.168.0.10:11434"},
        {"model": "gpt-oss:120b-cloud"},
        {"model": ""},
        {"timeout_seconds": 0},
    ],
)
def test_settings_reject_values_that_leave_the_machine_or_are_invalid(overrides):
    with pytest.raises(ValidationError):
        make_settings(**overrides)


def test_chat_sends_the_native_request_and_returns_metadata():
    ollama = FakeOllama('{"ok": true}')

    completion = make_client(ollama).chat("sistema", "usuário", SCHEMA)

    assert ollama.requests == [
        {
            "model": TEST_MODEL,
            "messages": [
                {"role": "system", "content": "sistema"},
                {"role": "user", "content": "usuário"},
            ],
            "format": SCHEMA,
            "stream": False,
            "think": False,
            "options": GENERATION_OPTIONS,
        }
    ]
    assert completion.content == '{"ok": true}'
    assert completion.duration_ms == 2500
    assert completion.prompt_tokens == 100
    assert completion.completion_tokens == 50


def test_creating_a_client_does_not_contact_ollama():
    ollama = FakeOllama(httpx.ConnectError("recusada"))

    make_client(ollama)

    assert ollama.requests == []


@pytest.mark.parametrize(
    ("output", "expected"),
    [
        (httpx.ConnectError("recusada"), LLMUnavailableError),
        (httpx.ReadTimeout("lento"), LLMTimeoutError),
        (httpx.ConnectTimeout("lento"), LLMTimeoutError),
        (httpx.Response(404, json={"error": "model not found"}), LLMModelNotFoundError),
        (httpx.Response(500, json={"error": "falha"}), LLMUnavailableError),
        (httpx.Response(400, json={"error": "inválido"}), LLMInvalidResponseError),
        (httpx.Response(200, text="não é json"), LLMInvalidResponseError),
        (httpx.Response(200, json={"inesperado": 1}), LLMInvalidResponseError),
        (chat_response(""), LLMInvalidResponseError),
        (chat_response("   "), LLMInvalidResponseError),
        (chat_response('{"parcial":', done_reason="length"), LLMInvalidResponseError),
    ],
)
def test_chat_translates_failures(output, expected):
    with pytest.raises(expected):
        make_client(FakeOllama(output)).chat("sistema", "usuário", SCHEMA)


def test_errors_do_not_expose_technical_details():
    with pytest.raises(LLMUnavailableError) as raised:
        make_client(FakeOllama(httpx.ConnectError(r"C:\interno"))).chat("a", "b", SCHEMA)

    assert "interno" not in str(raised.value)


@pytest.mark.parametrize(
    ("installed", "expected"),
    [
        ([TEST_MODEL, "outro:1b"], "available"),
        (["outro:1b"], "model_not_found"),
        ([], "model_not_found"),
    ],
)
def test_check_model_reads_the_installed_list(installed, expected):
    body = {"models": [{"name": name} for name in installed]}

    assert make_client(FakeOllama(httpx.Response(200, json=body))).check_model() == expected
