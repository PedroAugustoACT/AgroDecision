import networkx as nx
import numpy as np
import pytest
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
from app.agents.bayesian.network import (
    EDGES,
    NODES,
    build_network_structure,
    validate_structure,
    validate_trained_model,
)
from app.agents.bayesian.trainer import (
    HYPOTHESIS_STATES,
    build_training_frame,
    train_network,
)
from app.models.dataset import EXPECTED_CLASSES, LabeledCase

# --- Estrutura ---------------------------------------------------------------


def test_network_has_expected_nodes() -> None:
    network = build_network_structure()

    assert set(network.nodes()) == {
        HYPOTHESIS,
        SOIL_MOISTURE,
        IRRIGATION_INTERVAL,
        TEMPERATURE,
        NUTRITIONAL_INDICATOR,
        BIOTIC_INDICATORS,
    }
    assert set(NODES) == set(network.nodes())


def test_network_has_expected_conditional_relations() -> None:
    network = build_network_structure()

    for child in OBSERVABLE_STATES:
        assert HYPOTHESIS in network.get_parents(child)
    assert set(network.get_parents(IRRIGATION_INTERVAL)) == {
        HYPOTHESIS,
        SOIL_MOISTURE,
    }
    for child in (SOIL_MOISTURE, TEMPERATURE, NUTRITIONAL_INDICATOR, BIOTIC_INDICATORS):
        assert set(network.get_parents(child)) == {HYPOTHESIS}
    assert set(network.edges()) == set(EDGES)


def test_network_structure_is_valid_and_acyclic() -> None:
    network = build_network_structure()

    validate_structure(network)
    assert nx.is_directed_acyclic_graph(nx.DiGraph(list(network.edges())))
    assert list(network.get_parents(HYPOTHESIS)) == []


def test_invalid_structure_is_rejected() -> None:
    incomplete = DiscreteBayesianNetwork([(HYPOTHESIS, TEMPERATURE)])

    with pytest.raises(ValueError, match="Nós inesperados"):
        validate_structure(incomplete)


def test_cycles_cannot_be_added_to_the_structure() -> None:
    network = build_network_structure()

    with pytest.raises(ValueError):
        network.add_edge(IRRIGATION_INTERVAL, HYPOTHESIS)


def test_untrained_or_invalid_model_is_rejected() -> None:
    with pytest.raises(ValueError, match="não treinado"):
        validate_trained_model(build_network_structure())
    with pytest.raises(TypeError, match="DiscreteBayesianNetwork"):
        validate_trained_model("modelo")  # type: ignore[arg-type]


# --- Treinamento -------------------------------------------------------------


def test_training_estimates_a_cpd_for_every_node(trained_network) -> None:
    cpd_variables = {cpd.variable for cpd in trained_network.get_cpds()}

    assert cpd_variables == set(NODES)
    assert trained_network.check_model()
    validate_trained_model(trained_network)


def test_trained_network_contains_all_five_hypotheses(trained_network) -> None:
    cpd = trained_network.get_cpds(HYPOTHESIS)

    assert tuple(cpd.state_names[HYPOTHESIS]) == HYPOTHESIS_STATES
    assert HYPOTHESIS_STATES == EXPECTED_CLASSES
    # Dataset balanceado (40 por classe) e prior uniforme: P(H) = 0,2.
    assert np.allclose(cpd.values, 0.2)


def test_all_conditional_distributions_are_normalized(trained_network) -> None:
    for cpd in trained_network.get_cpds():
        matrix = cpd.get_values()
        assert np.allclose(matrix.sum(axis=0), 1.0)
        assert (matrix >= 0).all()


def test_trained_parameters_reflect_the_dataset(trained_network) -> None:
    # P(temperature = elevada | H2) deve superar P(temperature = elevada | H0).
    cpd = trained_network.get_cpds(TEMPERATURE)
    elevada = cpd.state_names[TEMPERATURE].index("elevada")
    columns = cpd.state_names[HYPOTHESIS]

    p_h2 = cpd.get_values()[elevada][columns.index("H2")]
    p_h0 = cpd.get_values()[elevada][columns.index("H0")]

    assert p_h2 > 0.5 > p_h0


def test_training_is_reproducible(labeled_cases) -> None:
    first = train_network(labeled_cases)
    second = train_network(labeled_cases)

    for node in NODES:
        assert np.array_equal(
            first.get_cpds(node).values, second.get_cpds(node).values
        )


def test_training_does_not_depend_on_record_order(labeled_cases) -> None:
    forward = train_network(labeled_cases)
    backward = train_network(list(reversed(labeled_cases)))

    for node in NODES:
        assert np.allclose(
            forward.get_cpds(node).values, backward.get_cpds(node).values
        )


def test_smoothing_avoids_zero_probabilities_on_full_dataset(trained_network) -> None:
    for cpd in trained_network.get_cpds():
        assert (cpd.values > 0).all(), cpd.variable


def test_smoothing_covers_unobserved_states_and_hypotheses(labeled_cases) -> None:
    only_h0 = [case for case in labeled_cases if case.expected_class == "H0"]

    network = train_network(only_h0)

    # Sem nenhum exemplo de H1-H4 ou de certos estados, nada é zero.
    hypothesis_cpd = network.get_cpds(HYPOTHESIS)
    assert (hypothesis_cpd.values > 0).all()
    assert hypothesis_cpd.values.argmax() == list(HYPOTHESIS_STATES).index("H0")
    for cpd in network.get_cpds():
        assert (cpd.values > 0).all(), cpd.variable


def test_larger_equivalent_sample_size_smooths_more(labeled_cases) -> None:
    only_h0 = [case for case in labeled_cases if case.expected_class == "H0"]

    light = train_network(only_h0, equivalent_sample_size=5)
    heavy = train_network(only_h0, equivalent_sample_size=100)

    p_light = light.get_cpds(HYPOTHESIS).values[0]  # H0
    p_heavy = heavy.get_cpds(HYPOTHESIS).values[0]
    assert 0.2 < p_heavy < p_light < 1.0


def test_training_requires_cases_and_positive_smoothing(labeled_cases) -> None:
    with pytest.raises(ValueError, match="ao menos um caso"):
        train_network([])
    with pytest.raises(ValueError, match="equivalent_sample_size"):
        train_network(labeled_cases, equivalent_sample_size=0)


def test_training_frame_has_one_row_per_case(labeled_cases: list[LabeledCase]) -> None:
    frame = build_training_frame(labeled_cases)

    assert len(frame) == 200
    assert set(frame[HYPOTHESIS]) == set(EXPECTED_CLASSES)
    assert set(frame.columns) == set(NODES)

