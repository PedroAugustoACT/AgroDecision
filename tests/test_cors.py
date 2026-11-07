"""Testes da configuração de CORS usada pelo frontend em desenvolvimento."""

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.mark.parametrize(
    "origin", ["http://localhost:5173", "http://127.0.0.1:5173"]
)
def test_preflight_allows_frontend_dev_origins(client, origin):
    response = client.options(
        "/cases/analyze",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == origin


def test_preflight_rejects_unknown_origin(client):
    response = client.options(
        "/cases/analyze",
        headers={
            "Origin": "http://example.com",
            "Access-Control-Request-Method": "POST",
        },
    )

    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers


def test_validation_error_is_readable_by_frontend(client):
    response = client.post(
        "/cases/analyze", json={}, headers={"Origin": "http://localhost:5173"}
    )

    assert response.status_code == 422
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
