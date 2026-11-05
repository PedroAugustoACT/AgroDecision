"""Treinamento da Rede Bayesiana a partir de casos rotulados.

Este é o único módulo do agente Bayesiano que lê ``expected_class``, e o faz
apenas para estimar as distribuições condicionais associadas à hipótese. A
inferência (``agent.py``) nunca usa o rótulo.

Estimação: ``DiscreteBayesianEstimator`` do pgmpy (sucessor do
``BayesianEstimator``, descontinuado na versão instalada) com prior BDeu (Bayesian Dirichlet
equivalent uniform). Cada contagem recebe um pseudo-contador proporcional a
``equivalent_sample_size / (cardinalidade do nó x combinações dos pais)``, o que
suaviza as tabelas e evita probabilidades zero para combinações não observadas
em apenas 200 registros. O valor 5 é pequeno em relação aos 200 casos: a
suavização quase não altera combinações bem observadas e só impede zeros.
O treinamento é determinístico (sem amostragem aleatória).
"""

from collections.abc import Sequence
from typing import Final, get_args

import pandas as pd
from pgmpy.models import DiscreteBayesianNetwork
from pgmpy.parameter_estimator import DiscreteBayesianEstimator

from app.agents.bayesian.discretizer import (
    HYPOTHESIS,
    OBSERVABLE_STATES,
    discretize_case,
)
from app.agents.bayesian.network import build_network_structure
from app.models.agent import HypothesisCode
from app.models.dataset import LabeledCase

PRIOR_TYPE: Final = "BDeu"
EQUIVALENT_SAMPLE_SIZE: Final = 5

HYPOTHESIS_STATES: Final[tuple[str, ...]] = get_args(HypothesisCode)

# Estados de todos os nós, incluindo os não observados no treinamento.
STATE_NAMES: Final[dict[str, list[str]]] = {
    HYPOTHESIS: list(HYPOTHESIS_STATES),
    **{node: list(states) for node, states in OBSERVABLE_STATES.items()},
}


def build_training_frame(cases: Sequence[LabeledCase]) -> pd.DataFrame:
    """Discretiza os casos e acrescenta a coluna ``hypothesis`` (rótulo)."""
    rows = [
        {HYPOTHESIS: case.expected_class, **discretize_case(case.to_input_case())}
        for case in cases
    ]
    return pd.DataFrame(rows, columns=list(STATE_NAMES))


def train_network(
    cases: Sequence[LabeledCase],
    equivalent_sample_size: int = EQUIVALENT_SAMPLE_SIZE,
) -> DiscreteBayesianNetwork:
    """Estima os parâmetros da rede e retorna o modelo treinado.

    Raises:
        ValueError: se não houver casos ou se ``equivalent_sample_size`` for
            menor ou igual a zero (a suavização é obrigatória).
    """
    if not cases:
        raise ValueError("É necessário ao menos um caso rotulado para o treinamento.")
    if equivalent_sample_size <= 0:
        raise ValueError(
            "equivalent_sample_size deve ser maior que zero para garantir "
            f"suavização; recebido: {equivalent_sample_size}"
        )

    network = build_network_structure()
    estimator = DiscreteBayesianEstimator(
        state_names=STATE_NAMES,
        prior_type=PRIOR_TYPE,
        equivalent_sample_size=equivalent_sample_size,
    )
    estimator.fit(network, build_training_frame(cases))
    network.add_cpds(*estimator.parameters_)
    network.check_model()
    return network

