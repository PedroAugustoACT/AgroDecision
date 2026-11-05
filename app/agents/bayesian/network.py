"""Estrutura da Rede Bayesiana do agente (apenas a topologia, sem parâmetros).

Estrutura (Naive Bayes com uma dependência adicional). Arestas:

    hypothesis -> soil_moisture
    hypothesis -> irrigation_interval
    hypothesis -> temperature
    hypothesis -> nutritional_indicator
    hypothesis -> biotic_indicators
    soil_moisture -> irrigation_interval

Justificativa:
- ``hypothesis`` é o nó de classe latente; cada indicador observável depende
  diretamente dela. É a estrutura mais simples e interpretável.
- Umidade do solo e intervalo desde a irrigação são efeitos de uma mesma causa
  (a condição hídrica), inclusive quando ela co-ocorre em casos de outras
  classes no dataset sintético; por isso ``soil_moisture -> irrigation_interval``
  evita tratá-los como independentes dado a hipótese.
- Temperatura, indicador nutricional e indicadores bióticos permanecem
  condicionalmente independentes dado a hipótese. Com apenas 200 registros,
  mais arestas gerariam tabelas condicionais esparsas.
"""

from typing import Final

import networkx as nx
from pgmpy.models import DiscreteBayesianNetwork

from app.agents.bayesian.discretizer import (
    BIOTIC_INDICATORS,
    HYPOTHESIS,
    IRRIGATION_INTERVAL,
    NUTRITIONAL_INDICATOR,
    OBSERVABLE_STATES,
    SOIL_MOISTURE,
    TEMPERATURE,
)

NODES: Final[tuple[str, ...]] = (
    HYPOTHESIS,
    SOIL_MOISTURE,
    IRRIGATION_INTERVAL,
    TEMPERATURE,
    NUTRITIONAL_INDICATOR,
    BIOTIC_INDICATORS,
)

EDGES: Final[tuple[tuple[str, str], ...]] = (
    (HYPOTHESIS, SOIL_MOISTURE),
    (HYPOTHESIS, IRRIGATION_INTERVAL),
    (HYPOTHESIS, TEMPERATURE),
    (HYPOTHESIS, NUTRITIONAL_INDICATOR),
    (HYPOTHESIS, BIOTIC_INDICATORS),
    (SOIL_MOISTURE, IRRIGATION_INTERVAL),
)

# Todos os nós observáveis são evidência possível na inferência.
EVIDENCE_NODES: Final[tuple[str, ...]] = tuple(OBSERVABLE_STATES)


def build_network_structure() -> DiscreteBayesianNetwork:
    """Cria a rede com os nós e arestas definidos (sem distribuições)."""
    network = DiscreteBayesianNetwork()
    network.add_nodes_from(NODES)
    network.add_edges_from(EDGES)
    validate_structure(network)
    return network


def validate_structure(network: DiscreteBayesianNetwork) -> None:
    """Verifica nós, arestas e ausência de ciclos.

    Raises:
        ValueError: se a estrutura divergir da definida neste módulo.
    """
    if set(network.nodes()) != set(NODES):
        raise ValueError(
            f"Nós inesperados na rede: {sorted(network.nodes())}; "
            f"esperado: {sorted(NODES)}"
        )
    if set(network.edges()) != set(EDGES):
        raise ValueError(
            f"Arestas inesperadas na rede: {sorted(network.edges())}; "
            f"esperado: {sorted(EDGES)}"
        )
    if not nx.is_directed_acyclic_graph(nx.DiGraph(list(network.edges()))):
        raise ValueError("A estrutura da rede contém ciclos.")
    if list(network.get_parents(HYPOTHESIS)):
        raise ValueError("O nó 'hypothesis' deve ser a raiz da rede.")


def validate_trained_model(network: DiscreteBayesianNetwork) -> None:
    """Verifica a estrutura e se todas as distribuições condicionais são válidas.

    Raises:
        TypeError: se ``network`` não for um ``DiscreteBayesianNetwork``.
        ValueError: se a estrutura divergir da esperada ou faltarem/forem
            inválidas as distribuições condicionais.
    """
    if not isinstance(network, DiscreteBayesianNetwork):
        raise TypeError(
            "Esperado um DiscreteBayesianNetwork treinado; "
            f"recebido: {type(network).__name__}."
        )
    validate_structure(network)
    try:
        network.check_model()
    except Exception as error:  # pgmpy usa vários tipos de exceção
        raise ValueError(f"Modelo Bayesiano inválido ou não treinado: {error}") from error
