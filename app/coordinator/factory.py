"""Construção centralizada dos agentes e do coordenador."""

from pathlib import Path

from app.agents.bayesian import BayesianAgent, train_network
from app.agents.neurosymbolic import NeuroSymbolicAgent
from app.agents.symbolic import SymbolicAgent
from app.coordinator.coordinator import AnalysisCoordinator
from app.data.generator import DEFAULT_OUTPUT_PATH, load_dataset
from app.models.analysis import TrainingProvenance


def build_coordinator(dataset_path: Path = DEFAULT_OUTPUT_PATH) -> AnalysisCoordinator:
    """Carrega o dataset, treina a rede uma vez e monta o coordenador.

    O agente neuro-simbólico recebe as mesmas instâncias usadas pelo coordenador.
    Exceções de leitura, validação ou treinamento são propagadas: não existe
    coordenador parcialmente inicializado.
    """
    dataset = load_dataset(dataset_path)
    symbolic_agent = SymbolicAgent()
    bayesian_agent = BayesianAgent(train_network(dataset.cases))
    return AnalysisCoordinator(
        symbolic_agent,
        bayesian_agent,
        NeuroSymbolicAgent(symbolic_agent, bayesian_agent),
        TrainingProvenance(
            dataset_name=dataset.metadata.dataset_name,
            dataset_version=dataset.metadata.version,
            dataset_seed=dataset.metadata.seed,
            training_cases=len(dataset.cases),
            synthetic=dataset.metadata.synthetic,
        ),
    )
