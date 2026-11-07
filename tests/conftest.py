from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.agents.bayesian.trainer import train_network
from app.data.generator import DEFAULT_OUTPUT_PATH, load_dataset
from app.main import app
from app.models.dataset import LabeledCase


def pytest_configure(config):
    config.addinivalue_line("markers", "ollama: exige o Ollama real (opcional)")


@pytest.fixture(scope="module")
def client() -> Iterator[TestClient]:
    """Cliente com ciclo de vida real: treina a rede e usa os agentes reais."""
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(scope="session")
def labeled_cases() -> list[LabeledCase]:
    return load_dataset(DEFAULT_OUTPUT_PATH).cases


@pytest.fixture(scope="session")
def trained_network(labeled_cases):
    """Rede treinada uma única vez com o dataset sintético."""
    return train_network(labeled_cases)

