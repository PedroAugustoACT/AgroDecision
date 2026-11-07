import pytest

from app.agents.bayesian.trainer import train_network
from app.data.generator import DEFAULT_OUTPUT_PATH, load_dataset
from app.models.dataset import LabeledCase


def pytest_configure(config):
    config.addinivalue_line("markers", "ollama: exige o Ollama real (opcional)")


@pytest.fixture(scope="session")
def labeled_cases() -> list[LabeledCase]:
    return load_dataset(DEFAULT_OUTPUT_PATH).cases


@pytest.fixture(scope="session")
def trained_network(labeled_cases):
    """Rede treinada uma única vez com o dataset sintético."""
    return train_network(labeled_cases)

