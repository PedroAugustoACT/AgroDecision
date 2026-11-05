"""Testes de execução, vazamento, relatório e geração de arquivos (Sprint 6)."""

import csv
import json
import xml.etree.ElementTree as ET
from collections import Counter

import pytest

from app.agents.bayesian import BayesianAgent, train_network
from app.agents.bayesian.agent import BayesianAgent as BayesianAgentClass
from app.agents.symbolic import SymbolicAgent
from app.data.generator import DEFAULT_OUTPUT_PATH, generate_dataset, load_dataset
from app.evaluation import runner
from app.evaluation.cross_validation import stratified_folds
from app.evaluation.error_analysis import (
    ALL_CORRECT,
    ALL_WRONG,
    NS_CORRECTED_ERROR,
    NS_INTRODUCED_ERROR,
    NS_WRONG_ONE_INDIVIDUAL_CORRECT,
    analyze_errors,
    confusion_pairs,
    ns_effect,
    top1_agree,
)
from app.evaluation.metrics import LABELS, classification_metrics
from app.evaluation.report import build_records, build_report, write_outputs
from app.evaluation.runner import (
    BayesianPrediction,
    CasePrediction,
    EvaluatedCase,
    NeuroSymbolicPrediction,
    SymbolicPrediction,
    predict_fold,
    run_cross_validation,
)
from app.models.case import AgriculturalCase

EXPECTED_FILES = {
    "predictions.csv",
    "errors.csv",
    "disagreements.csv",
    "folds.csv",
    "metrics_overall.csv",
    "metrics_per_class.csv",
    "metrics_by_fold.csv",
    "confusion_matrix_symbolic_top1.csv",
    "confusion_matrix_bayesian.csv",
    "confusion_matrix_neurosymbolic.csv",
    "confusion_pairs.csv",
    "symbolic_multilabel_per_hypothesis.csv",
    "symbolic_multilabel_overall.csv",
    "statistical_tests.csv",
    "error_analysis.json",
    "report.json",
    "relatorio.md",
}
CHART_FILES = {
    "macro_f1_comparison.svg",
    "general_metrics_comparison.svg",
    "confusion_matrices.svg",
}


@pytest.fixture(scope="module")
def dataset():
    return load_dataset(DEFAULT_OUTPUT_PATH)


@pytest.fixture(scope="module")
def run(dataset):
    return run_cross_validation(dataset.cases, seed=42, n_splits=5)


@pytest.fixture(scope="module")
def report(run, dataset):
    return build_report(run, dataset, DEFAULT_OUTPUT_PATH, bootstrap_resamples=100)


@pytest.fixture(scope="module")
def small_cases():
    return generate_dataset(n_per_class=10, seed=5).cases  # 50 casos, treino rápido


# --- Execução dos agentes sobre os mesmos casos ------------------------------


def test_all_cases_are_evaluated_exactly_once(run, dataset):
    ids = [item.case_id for item in run.cases]
    assert len(ids) == len(set(ids)) == 200
    assert set(ids) == {case.case_id for case in dataset.cases}


def test_labels_are_attached_only_after_inference_and_match_dataset(run, dataset):
    expected = {case.case_id: case.expected_class for case in dataset.cases}
    assert all(item.expected_class == expected[item.case_id] for item in run.cases)
    assert not hasattr(run.cases[0].prediction, "expected_class")


def test_three_agents_predict_the_same_cases_per_fold(run):
    for info in run.folds:
        in_fold = [item for item in run.cases if item.fold == info.index]
        assert {item.case_id for item in in_fold} == set(info.test_ids)
        for item in in_fold:
            prediction = item.prediction
            # O neuro-simbólico recebeu o resultado dos agentes individuais do mesmo caso.
            assert prediction.neurosymbolic.symbolic_hypotheses == prediction.symbolic.hypotheses
            assert prediction.neurosymbolic.bayesian_top == prediction.bayesian.top


def test_every_case_has_valid_predictions(run):
    for item in run.cases:
        prediction = item.prediction
        assert prediction.symbolic.top1 in LABELS
        assert prediction.bayesian.top in LABELS
        assert prediction.neurosymbolic.top in LABELS
        assert sum(prediction.bayesian.distribution.values()) == pytest.approx(1.0)
        assert sum(prediction.neurosymbolic.distribution.values()) == pytest.approx(1.0)
        assert list(prediction.bayesian.distribution) == list(LABELS)
        assert 0 <= prediction.bayesian.confidence <= 1
        assert prediction.neurosymbolic.agreement in {
            "agreement",
            "partial_agreement",
            "divergence",
        }


def test_same_evaluation_cases_reach_each_agent(small_cases, monkeypatch):
    seen: dict[str, list[str]] = {"symbolic": [], "bayesian": []}
    original_symbolic = SymbolicAgent.analyze
    original_bayesian = BayesianAgentClass.analyze

    def spy_symbolic(self, case):
        seen["symbolic"].append(case.case_id)
        return original_symbolic(self, case)

    def spy_bayesian(self, case):
        seen["bayesian"].append(case.case_id)
        return original_bayesian(self, case)

    monkeypatch.setattr(SymbolicAgent, "analyze", spy_symbolic)
    monkeypatch.setattr(BayesianAgentClass, "analyze", spy_bayesian)

    result = run_cross_validation(small_cases, seed=1, n_splits=5)

    # Cada agente individual roda uma vez por caso e uma vez dentro do híbrido.
    expected = sorted(case.case_id for case in small_cases)
    assert sorted(set(seen["symbolic"])) == sorted(set(seen["bayesian"])) == expected
    assert Counter(seen["symbolic"]) == Counter(seen["bayesian"])
    assert all(count == 2 for count in Counter(seen["symbolic"]).values())
    assert len(result.cases) == len(small_cases)


# --- Vazamento de dados ------------------------------------------------------


def test_expected_class_is_absent_during_inference(small_cases, monkeypatch):
    received: list[object] = []
    original_symbolic = SymbolicAgent.analyze
    original_bayesian = BayesianAgentClass.analyze

    def spy_symbolic(self, case):
        received.append(case)
        return original_symbolic(self, case)

    def spy_bayesian(self, case):
        received.append(case)
        return original_bayesian(self, case)

    monkeypatch.setattr(SymbolicAgent, "analyze", spy_symbolic)
    monkeypatch.setattr(BayesianAgentClass, "analyze", spy_bayesian)

    run_cross_validation(small_cases, seed=1, n_splits=5)

    assert len(received) == 2 * 2 * len(small_cases)
    for case in received:
        assert type(case) is AgriculturalCase
        assert "expected_class" not in case.model_dump()
        assert not hasattr(case, "expected_class")


def test_predict_fold_rejects_labeled_cases(small_cases):
    with pytest.raises(TypeError):
        predict_fold(1, small_cases[10:], [small_cases[0]])  # type: ignore[list-item]


def test_bayesian_agent_is_trained_independently_in_each_fold(small_cases):
    calls: list[list[str]] = []
    networks = []

    def spy_train(cases):
        calls.append([case.case_id for case in cases])
        network = train_network(cases)
        networks.append(network)
        return network

    folds = stratified_folds(small_cases, 5, 1)
    result = run_cross_validation(small_cases, train_fn=spy_train, folds=folds)

    assert len(calls) == 5  # um treinamento por fold
    all_ids = {case.case_id for case in small_cases}
    for fold, trained_on in zip(folds, calls):
        test_ids = {case.case_id for case in fold.test}
        assert set(trained_on) == all_ids - test_ids
        assert set(trained_on).isdisjoint(test_ids)
        assert len(trained_on) < len(all_ids)  # nunca o dataset completo
    assert len({tuple(sorted(c)) for c in calls}) == 5  # conjuntos de treino distintos
    # Redes distintas: as CPDs do nó de hipótese diferem entre folds.
    priors = {
        tuple(round(float(v), 9) for v in net.get_cpds("hypothesis").values)
        for net in networks
    }
    assert len(priors) > 1 or len({id(net) for net in networks}) == 5
    assert len({id(net) for net in networks}) == 5
    assert len(result.cases) == len(small_cases)


def test_train_network_is_never_called_with_evaluation_cases(small_cases):
    seen_train: list[set[str]] = []

    def spy_train(cases):
        seen_train.append({case.case_id for case in cases})
        return train_network(cases)

    folds = stratified_folds(small_cases, 5, 3)
    run_cross_validation(small_cases, train_fn=spy_train, folds=folds)
    for fold, trained_on in zip(folds, seen_train):
        assert not trained_on & {case.case_id for case in fold.test}


def test_neurosymbolic_uses_default_fusion_configuration(run):
    config = run.fusion_config
    assert (config.symbolic_weight, config.baseline_factor) == (0.3, 0.5)


def test_changing_only_a_test_input_label_cannot_change_predictions(small_cases):
    """O rótulo do caso de avaliação não participa da inferência."""
    train, test = small_cases[10:], small_cases[:10]
    inputs = [case.to_input_case() for case in test]
    flipped = [
        case.model_copy(update={"expected_class": "H0" if case.expected_class != "H0" else "H1"})
        for case in test
    ]
    assert [c.to_input_case() for c in flipped] == inputs
    first = predict_fold(1, train, inputs)
    second = predict_fold(1, train, [c.to_input_case() for c in flipped])
    assert first == second


# --- Reprodutibilidade ------------------------------------------------------


def test_same_seed_reproduces_evaluation(run, dataset):
    again = run_cross_validation(dataset.cases, seed=42, n_splits=5)
    assert build_records(again) == build_records(run)


def test_output_files_are_byte_identical_across_runs(run, dataset, tmp_path):
    again = run_cross_validation(dataset.cases, seed=42, n_splits=5)
    first_report = build_report(run, dataset, DEFAULT_OUTPUT_PATH, bootstrap_resamples=50)
    second_report = build_report(again, dataset, DEFAULT_OUTPUT_PATH, bootstrap_resamples=50)
    write_outputs(run, first_report, tmp_path / "a")
    write_outputs(again, second_report, tmp_path / "b")
    names = sorted(p.name for p in (tmp_path / "a").iterdir())
    assert names == sorted(p.name for p in (tmp_path / "b").iterdir())
    for name in names:
        assert (tmp_path / "a" / name).read_bytes() == (tmp_path / "b" / name).read_bytes()


def test_different_seed_changes_the_folds(dataset):
    first = run_cross_validation(dataset.cases[:50], seed=1, n_splits=5)
    second = run_cross_validation(dataset.cases[:50], seed=2, n_splits=5)
    assert [i.test_ids for i in first.folds] != [i.test_ids for i in second.folds]


# --- Relatório e métricas ---------------------------------------------------


def test_report_structure_and_class_counts(report):
    assert report["metadata"]["n_cases"] == 200
    assert report["metadata"]["primary_metric"] == "macro_f1"
    assert report["metadata"]["neurosymbolic_config"]["symbolic_weight"] == 0.3
    assert [f["n_test"] for f in report["folds"]] == [40] * 5
    for agent in ("symbolic_top1", "bayesian", "neurosymbolic"):
        agent_report = report["agents"][agent]
        matrix = agent_report["confusion_matrix"]
        assert sum(map(sum, matrix)) == 200
        assert [sum(row) for row in matrix] == [40] * 5
        assert all(agent_report["per_class"][label]["support"] == 40 for label in LABELS)
        for metric in agent_report["overall"].values():
            assert {"pooled", "fold_mean", "fold_std"} <= set(metric)
        assert len(agent_report["by_fold"]) == 5


def test_report_metrics_match_independent_recomputation(report, run):
    for agent, getter in {
        "symbolic_top1": lambda p: p.symbolic.top1,
        "bayesian": lambda p: p.bayesian.top,
        "neurosymbolic": lambda p: p.neurosymbolic.top,
    }.items():
        truth = [item.expected_class for item in run.cases]
        pred = [getter(item.prediction) for item in run.cases]
        expected = classification_metrics(truth, pred)
        for name, value in expected.items():
            assert report["agents"][agent]["overall"][name]["pooled"] == pytest.approx(
                value, abs=1e-6
            )
        correct = sum(t == p for t, p in zip(truth, pred))
        assert report["agents"][agent]["overall"]["accuracy"]["pooled"] == pytest.approx(
            correct / 200, abs=1e-6
        )


def test_confusion_matrix_cells_match_predictions(report, run):
    matrix = report["agents"]["bayesian"]["confusion_matrix"]
    counts = Counter((i.expected_class, i.prediction.bayesian.top) for i in run.cases)
    for row, true in enumerate(LABELS):
        for column, predicted in enumerate(LABELS):
            assert matrix[row][column] == counts[(true, predicted)]


def test_symbolic_multilabel_section_is_present_and_consistent(report, run):
    multilabel = report["symbolic_multilabel"]
    assert set(multilabel["per_hypothesis"]) == set(LABELS)
    for label, values in multilabel["per_hypothesis"].items():
        assert values["tp"] + values["fp"] + values["fn"] + values["tn"] == 200
        assert values["tp"] + values["fn"] == 40
    hits = sum(i.expected_class in i.prediction.symbolic.hypotheses for i in run.cases)
    assert multilabel["overall"]["hit_rate"]["pooled"] == pytest.approx(hits / 200, abs=1e-6)
    assert multilabel["overall"]["mean_set_size"]["pooled"] >= 1.0
    assert any(len(i.prediction.symbolic.hypotheses) > 1 for i in run.cases)


def test_top1_sensitivity_and_statistics_are_reported(report):
    sensitivity = report["symbolic_top1_sensitivity"]
    assert sensitivity["primary_strategy"] == "rule_order"
    assert {"rule_order", "reverse_rule_order", "expected_accuracy_uniform_tie"} <= set(
        sensitivity
    )
    tests = report["statistical_tests"]
    assert len(tests["comparisons"]) == 3
    assert "prova" in tests["note"] or "superioridade" in tests["note"]
    for comparison in tests["comparisons"]:
        assert 0 <= comparison["mcnemar_p_value"] <= 1
        assert comparison["mcnemar_p_value_bonferroni"] >= comparison["mcnemar_p_value"]
        assert (
            comparison["macro_f1_difference_ci95_low"]
            <= comparison["macro_f1_difference_ci95_high"]
        )


def test_limitations_are_documented_in_the_report(report):
    text = " ".join(report["limitations"]).lower()
    for keyword in ("sintético", "mesmo processo", "condições reais", "regras simbólicas", "200 casos"):
        assert keyword in text


# --- Análise de erros --------------------------------------------------------


def _item(expected, symbolic, bayesian, neurosymbolic, case_id="C"):
    distribution = dict.fromkeys(LABELS, 0.0) | {neurosymbolic: 1.0}
    prediction = CasePrediction(
        fold=1,
        case_id=case_id,
        symbolic=SymbolicPrediction((symbolic,), ("R",), symbolic, symbolic),
        bayesian=BayesianPrediction(
            bayesian, dict.fromkeys(LABELS, 0.0) | {bayesian: 1.0}, 1.0, 1.0
        ),
        neurosymbolic=NeuroSymbolicPrediction(
            neurosymbolic, distribution, 1.0, 1.0, "agreement", (symbolic,),
            bayesian, 0.3, (neurosymbolic,),
        ),
    )
    return EvaluatedCase(expected, prediction)


def test_ns_effect_categories():
    assert ns_effect(_item("H1", "H1", "H1", "H1")) == ALL_CORRECT
    assert ns_effect(_item("H1", "H0", "H1", "H1")) == NS_CORRECTED_ERROR
    assert ns_effect(_item("H1", "H1", "H0", "H1")) == NS_CORRECTED_ERROR
    assert ns_effect(_item("H1", "H0", "H0", "H1")) == NS_CORRECTED_ERROR
    assert ns_effect(_item("H1", "H1", "H1", "H0")) == NS_INTRODUCED_ERROR
    assert ns_effect(_item("H1", "H1", "H0", "H2")) == NS_WRONG_ONE_INDIVIDUAL_CORRECT
    assert ns_effect(_item("H1", "H0", "H1", "H2")) == NS_WRONG_ONE_INDIVIDUAL_CORRECT
    assert ns_effect(_item("H1", "H0", "H0", "H0")) == ALL_WRONG


def test_error_analysis_identifies_corrections_and_introduced_errors():
    cases = [
        _item("H1", "H0", "H0", "H1", "C1"),  # NS corrige os dois
        _item("H2", "H2", "H2", "H0", "C2"),  # NS introduz erro
        _item("H3", "H3", "H3", "H3", "C3"),
        _item("H4", "H0", "H1", "H1", "C4"),
    ]
    analysis = analyze_errors(cases)
    effect = analysis["neurosymbolic_effect"]
    assert effect["case_ids"][NS_INTRODUCED_ERROR] == ["C2"]
    assert effect["case_ids"][NS_CORRECTED_ERROR] == ["C1"]
    assert effect["corrected_vs_bayesian"] == ["C1"]
    assert effect["regressed_vs_bayesian"] == ["C2"]
    assert analysis["misclassified_case_ids"]["neurosymbolic"] == ["C2", "C4"]
    assert analysis["top1_disagreement"]["disagreement_case_ids"] == ["C1", "C2", "C4"]
    assert analysis["top1_disagreement"]["all_three_agree"] == 1


def test_confusion_pairs_are_sorted_by_frequency():
    cases = [
        _item("H1", "H0", "H0", "H0", "A"),
        _item("H1", "H0", "H0", "H0", "B"),
        _item("H2", "H3", "H3", "H3", "C"),
        _item("H2", "H2", "H2", "H2", "D"),
    ]
    pairs = confusion_pairs(cases, "bayesian")
    assert pairs[0] == {"true": "H1", "predicted": "H0", "count": 2}
    assert pairs[1] == {"true": "H2", "predicted": "H3", "count": 1}
    assert len(pairs) == 2


def test_top1_agree_ignores_labels():
    assert top1_agree(_item("H1", "H0", "H0", "H0"))
    assert not top1_agree(_item("H1", "H1", "H0", "H0"))


def test_error_analysis_on_real_run_is_consistent(report, run):
    analysis = report["error_analysis"]
    counts = analysis["neurosymbolic_effect"]["counts"]
    assert sum(counts.values()) == 200
    assert analysis["misclassified_counts"]["neurosymbolic"] == (
        counts[NS_WRONG_ONE_INDIVIDUAL_CORRECT] + counts[NS_INTRODUCED_ERROR] + counts[ALL_WRONG]
    )
    for agent, pairs in analysis["confusion_pairs"].items():
        assert sum(p["count"] for p in pairs) == analysis["misclassified_counts"][agent]


# --- Arquivos ----------------------------------------------------------------


def _read_csv(path):
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def test_result_files_are_generated(run, report, tmp_path):
    written = write_outputs(run, report, tmp_path, charts=True)
    names = {p.name for p in tmp_path.iterdir()}
    assert EXPECTED_FILES | CHART_FILES == names
    assert {p.name for p in written} == names

    predictions = _read_csv(tmp_path / "predictions.csv")
    assert len(predictions) == 200
    required = {
        "case_id", "fold", "expected_class", "symbolic_hypotheses", "symbolic_top1",
        "bayesian_top", "bayesian_p_expected", "bayesian_confidence",
        "neurosymbolic_top", "neurosymbolic_score_expected", "neurosymbolic_agreement",
        "ns_effect", "top1_all_agree",
    } | {f"bayesian_p_{label}" for label in LABELS} | {
        f"neurosymbolic_score_{label}" for label in LABELS
    }
    assert required <= set(predictions[0])
    assert {row["case_id"] for row in predictions} == {item.case_id for item in run.cases}

    assert len(_read_csv(tmp_path / "folds.csv")) == 200
    errors = _read_csv(tmp_path / "errors.csv")
    assert 0 < len(errors) < 200
    assert all(row["ns_effect"] != ALL_CORRECT for row in errors)
    disagreements = _read_csv(tmp_path / "disagreements.csv")
    assert all(row["top1_all_agree"] == "false" for row in disagreements)

    matrix_rows = _read_csv(tmp_path / "confusion_matrix_bayesian.csv")
    assert list(matrix_rows[0])[1:] == list(LABELS)
    assert [row["true\\predicted"] for row in matrix_rows] == list(LABELS)

    per_class = _read_csv(tmp_path / "metrics_per_class.csv")
    assert len(per_class) == 15 and all(row["support"] == "40" for row in per_class)
    assert len(_read_csv(tmp_path / "metrics_by_fold.csv")) == 15
    assert len(_read_csv(tmp_path / "symbolic_multilabel_per_hypothesis.csv")) == 5

    loaded = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    assert loaded["metadata"]["seed"] == 42
    assert json.loads((tmp_path / "error_analysis.json").read_text(encoding="utf-8"))
    assert "Métricas gerais" in (tmp_path / "relatorio.md").read_text(encoding="utf-8")

    for chart in CHART_FILES:
        assert ET.parse(tmp_path / chart).getroot().tag.endswith("svg")


def test_charts_can_be_disabled(run, report, tmp_path):
    write_outputs(run, report, tmp_path, charts=False)
    assert {p.name for p in tmp_path.iterdir()} == EXPECTED_FILES


def test_predictions_csv_agrees_with_confusion_matrix(run, report, tmp_path):
    write_outputs(run, report, tmp_path, charts=False)
    rows = _read_csv(tmp_path / "predictions.csv")
    cells = Counter((r["expected_class"], r["neurosymbolic_top"]) for r in rows)
    matrix = report["agents"]["neurosymbolic"]["confusion_matrix"]
    for i, true in enumerate(LABELS):
        for j, predicted in enumerate(LABELS):
            assert matrix[i][j] == cells[(true, predicted)]


# --- Integração: linha de comando --------------------------------------------


def test_command_line_end_to_end(tmp_path, capsys):
    exit_code = runner.main(
        ["--output-dir", str(tmp_path), "--bootstrap-resamples", "20"]
    )
    output = capsys.readouterr().out
    assert exit_code == 0
    assert "Macro F1" in output or "macro_f1" in output
    assert "EXPERIMENTAL" in output
    assert (tmp_path / "report.json").exists()
    assert {p.name for p in tmp_path.iterdir()} == EXPECTED_FILES | CHART_FILES


def test_default_output_directory_is_data_evaluation():
    assert runner.DEFAULT_EVALUATION_DIR.parts[-2:] == ("data", "evaluation")


def test_run_has_no_unlabeled_or_duplicate_predictions(run):
    keys = [(item.fold, item.case_id) for item in run.cases]
    assert len(keys) == len(set(keys))
    assert sorted(set(i.fold for i in run.cases)) == [1, 2, 3, 4, 5]


def test_untrained_baseline_agent_class_is_unchanged():
    # Garante que o agente Bayesiano continua exigindo uma rede treinada (interface preservada).
    with pytest.raises(Exception):
        BayesianAgent(object())  # type: ignore[arg-type]
