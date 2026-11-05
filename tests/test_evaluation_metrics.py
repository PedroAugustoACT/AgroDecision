"""Testes das métricas de avaliação (Sprint 6)."""

import math

import pytest

from app.evaluation.metrics import (
    LABELS,
    OVERALL_METRIC_NAMES,
    binary_metrics,
    classification_metrics,
    confusion_matrix,
    mcnemar_exact,
    mean_std,
    multilabel_counts,
    multilabel_overall,
    overall_metrics,
    paired_bootstrap_difference,
    per_class_metrics,
)

# Exemplo manual com 10 casos.
Y_TRUE = ["H0", "H0", "H0", "H1", "H1", "H2", "H2", "H3", "H4", "H4"]
Y_PRED = ["H0", "H0", "H1", "H1", "H0", "H2", "H3", "H3", "H4", "H0"]


def test_confusion_matrix_rows_are_true_and_columns_predicted():
    matrix = confusion_matrix(Y_TRUE, Y_PRED)
    assert matrix == [
        [2, 1, 0, 0, 0],  # H0 real: 2 H0, 1 H1
        [1, 1, 0, 0, 0],  # H1 real: 1 H0, 1 H1
        [0, 0, 1, 1, 0],  # H2 real: 1 H2, 1 H3
        [0, 0, 0, 1, 0],  # H3 real
        [1, 0, 0, 0, 1],  # H4 real: 1 H0, 1 H4
    ]
    assert sum(map(sum, matrix)) == len(Y_TRUE)


def test_confusion_matrix_keeps_h0_to_h4_order_even_without_samples():
    matrix = confusion_matrix(["H4"], ["H4"])
    assert len(matrix) == 5
    assert matrix[4][4] == 1
    assert sum(map(sum, matrix)) == 1
    assert LABELS == ("H0", "H1", "H2", "H3", "H4")


def test_confusion_matrix_is_asymmetric_for_asymmetric_errors():
    matrix = confusion_matrix(["H1", "H1"], ["H0", "H0"])
    assert matrix[1][0] == 2 and matrix[0][1] == 0


def test_confusion_matrix_validates_inputs():
    with pytest.raises(ValueError):
        confusion_matrix(["H0"], ["H0", "H1"])
    with pytest.raises(ValueError):
        confusion_matrix(["H9"], ["H0"])


def test_per_class_metrics_match_manual_calculation():
    per_class = per_class_metrics(confusion_matrix(Y_TRUE, Y_PRED))
    # H0: VP=2; predições H0=4 (2 + 1 de H1 + 1 de H4); real=3
    assert per_class["H0"].precision == pytest.approx(2 / 4)
    assert per_class["H0"].recall == pytest.approx(2 / 3)
    assert per_class["H0"].f1 == pytest.approx(2 * (0.5 * 2 / 3) / (0.5 + 2 / 3))
    assert per_class["H0"].support == 3
    # H1: VP=1; predições H1=2; real=2
    assert per_class["H1"].precision == pytest.approx(0.5)
    assert per_class["H1"].recall == pytest.approx(0.5)
    assert per_class["H1"].f1 == pytest.approx(0.5)
    # H2: VP=1; predições=1; real=2
    assert per_class["H2"].precision == pytest.approx(1.0)
    assert per_class["H2"].recall == pytest.approx(0.5)
    assert per_class["H2"].f1 == pytest.approx(2 / 3)
    # H3: VP=1; predições=2; real=1
    assert per_class["H3"].precision == pytest.approx(0.5)
    assert per_class["H3"].recall == pytest.approx(1.0)
    # H4: VP=1; predições=1; real=2
    assert per_class["H4"].precision == pytest.approx(1.0)
    assert per_class["H4"].recall == pytest.approx(0.5)
    assert [per_class[label].support for label in LABELS] == [3, 2, 2, 1, 2]


def test_overall_metrics_match_manual_calculation():
    matrix = confusion_matrix(Y_TRUE, Y_PRED)
    per_class = per_class_metrics(matrix)
    metrics = overall_metrics(matrix)
    assert set(metrics) == set(OVERALL_METRIC_NAMES)
    assert metrics["accuracy"] == pytest.approx(6 / 10)
    assert metrics["macro_precision"] == pytest.approx(
        sum(m.precision for m in per_class.values()) / 5
    )
    assert metrics["macro_recall"] == pytest.approx(
        (2 / 3 + 0.5 + 0.5 + 1.0 + 0.5) / 5
    )
    assert metrics["macro_f1"] == pytest.approx(
        sum(m.f1 for m in per_class.values()) / 5
    )
    # Com todas as classes presentes, balanceada == revocação macro.
    assert metrics["balanced_accuracy"] == pytest.approx(metrics["macro_recall"])


def test_perfect_prediction_gives_one_everywhere():
    y = list(LABELS) * 3
    assert all(v == 1.0 for v in classification_metrics(y, y).values())


def test_class_never_predicted_has_zero_precision_without_error():
    metrics = classification_metrics(["H0", "H1"], ["H0", "H0"])
    matrix = confusion_matrix(["H0", "H1"], ["H0", "H0"])
    assert per_class_metrics(matrix)["H1"].precision == 0.0
    assert per_class_metrics(matrix)["H2"].f1 == 0.0  # sem casos e sem predições
    assert 0.0 <= metrics["macro_f1"] <= 1.0


def test_balanced_accuracy_ignores_classes_without_cases_and_handles_imbalance():
    y_true = ["H0"] * 9 + ["H1"]
    y_pred = ["H0"] * 10
    metrics = classification_metrics(y_true, y_pred)
    assert metrics["accuracy"] == pytest.approx(0.9)
    assert metrics["balanced_accuracy"] == pytest.approx((1.0 + 0.0) / 2)
    assert metrics["macro_recall"] == pytest.approx((1.0 + 0.0) / 5)


# --- Multirrótulo --------------------------------------------------------------


def test_multilabel_counts_follow_the_specified_definitions():
    counts = multilabel_counts(["H1", "H2"], [["H1", "H2"], ["H3"]])
    assert (counts["H1"].tp, counts["H1"].fp, counts["H1"].fn, counts["H1"].tn) == (1, 0, 0, 1)
    # H2: esperada no caso 2 e não identificada (FN); identificada no caso 1 (FP)
    assert (counts["H2"].tp, counts["H2"].fp, counts["H2"].fn, counts["H2"].tn) == (0, 1, 1, 0)
    # H3: identificada indevidamente no caso 2
    assert (counts["H3"].tp, counts["H3"].fp, counts["H3"].fn, counts["H3"].tn) == (0, 1, 0, 1)
    assert (counts["H0"].tp, counts["H0"].fp, counts["H0"].fn, counts["H0"].tn) == (0, 0, 0, 2)
    for count in counts.values():
        assert count.tp + count.fp + count.fn + count.tn == 2


def test_multilabel_counts_validate_inputs():
    with pytest.raises(ValueError):
        multilabel_counts(["H1"], [["H1"], ["H2"]])
    with pytest.raises(ValueError):
        multilabel_counts(["H1"], [["H9"]])


def test_binary_metrics_from_counts():
    counts = multilabel_counts(["H1", "H1", "H0"], [["H1"], ["H0"], ["H1"]])["H1"]
    assert (counts.tp, counts.fp, counts.fn, counts.tn) == (1, 1, 1, 0)
    metrics = binary_metrics(counts)
    assert metrics["precision"] == pytest.approx(0.5)
    assert metrics["recall"] == pytest.approx(0.5)
    assert metrics["f1"] == pytest.approx(0.5)
    assert metrics["specificity"] == 0.0


def test_multilabel_overall_aggregates():
    y_true = ["H1", "H1", "H2", "H0"]
    sets = [["H1", "H2"], ["H1"], ["H3"], ["H0"]]
    result = multilabel_overall(y_true, sets)
    # Decisões: VP=3 (H1,H1,H0); FP=2 (H2 no caso 1, H3 no caso 3); FN=1 (H2 no caso 3)
    assert result["micro_precision"] == pytest.approx(3 / 5)
    assert result["micro_recall"] == pytest.approx(3 / 4)
    assert result["micro_f1"] == pytest.approx(2 * 0.6 * 0.75 / (0.6 + 0.75))
    assert result["subset_accuracy"] == pytest.approx(2 / 4)
    assert result["hit_rate"] == pytest.approx(3 / 4)
    assert result["hit_rate"] == pytest.approx(result["micro_recall"])
    assert result["hamming_loss"] == pytest.approx(3 / 20)
    assert result["mean_set_size"] == pytest.approx(5 / 4)
    assert result["multiple_hypotheses_rate"] == pytest.approx(1 / 4)
    assert result["expected_accuracy_uniform_tie"] == pytest.approx((0.5 + 1 + 0 + 1) / 4)


def test_multilabel_does_not_collapse_multiple_hypotheses():
    counts = multilabel_counts(["H1"], [["H1", "H2", "H4"]])
    assert counts["H1"].tp == 1
    assert counts["H2"].fp == 1 and counts["H4"].fp == 1


# --- Estatística ---------------------------------------------------------------


def test_mean_std_uses_sample_standard_deviation():
    mean, std = mean_std([1.0, 2.0, 3.0, 4.0])
    assert mean == pytest.approx(2.5)
    assert std == pytest.approx(math.sqrt(5 / 3))
    assert mean_std([0.7]) == (0.7, 0.0)
    with pytest.raises(ValueError):
        mean_std([])


def test_mcnemar_exact_known_values():
    result = mcnemar_exact([True, True, False], [False, False, False])
    assert (result["only_a_correct"], result["only_b_correct"]) == (2, 0)
    assert result["p_value"] == pytest.approx(0.5)  # 2 * 1/4

    result = mcnemar_exact([True] * 10, [False] * 10)
    assert result["p_value"] == pytest.approx(2 / 1024)

    balanced = mcnemar_exact([True] * 5 + [False] * 5, [False] * 5 + [True] * 5)
    assert balanced["p_value"] == pytest.approx(1.0)

    assert mcnemar_exact([True, False], [True, False])["p_value"] == 1.0


def test_paired_bootstrap_is_reproducible_and_consistent():
    y_true = ["H0", "H1", "H2", "H3", "H4"] * 8
    good = list(y_true)
    bad = ["H0"] * 40
    predictions = {"good": good, "bad": bad, "same": list(good)}
    metric = lambda t, p: classification_metrics(t, p)["accuracy"]  # noqa: E731
    kwargs = dict(
        y_true=y_true,
        predictions=predictions,
        pairs=[("good", "bad"), ("good", "same")],
        metric=metric,
        n_resamples=200,
    )
    first = paired_bootstrap_difference(seed=1, **kwargs)
    again = paired_bootstrap_difference(seed=1, **kwargs)
    assert first == again
    result = first[("good", "bad")]
    assert result["observed_difference"] == pytest.approx(1.0 - 0.2)
    assert result["ci95_low"] <= result["observed_difference"] <= result["ci95_high"]
    assert result["ci95_low"] > 0
    assert first[("good", "same")] == {
        "observed_difference": 0.0,
        "ci95_low": 0.0,
        "ci95_high": 0.0,
    }
    with pytest.raises(ValueError):
        paired_bootstrap_difference(seed=1, **{**kwargs, "n_resamples": 0})

