"""Testes da divisão estratificada em folds (Sprint 6)."""

import pytest

from app.data.generator import generate_dataset
from app.evaluation.cross_validation import stratified_folds
from app.models.dataset import EXPECTED_CLASSES, LabeledCase


def _case(index: int, label: str) -> LabeledCase:
    return LabeledCase(
        case_id=f"CASE-{index:04d}",
        crop="tomateiro",
        soil_moisture=50.0,
        temperature=25.0,
        days_since_last_irrigation=1,
        nutritional_indicator="normal",
        expected_class=label,
    )


@pytest.fixture(scope="module")
def folds(labeled_cases):
    return stratified_folds(labeled_cases, n_splits=5, seed=42)


def test_five_folds_with_expected_sizes(folds):
    assert [fold.index for fold in folds] == [1, 2, 3, 4, 5]
    assert [len(fold.test) for fold in folds] == [40] * 5
    assert [len(fold.train) for fold in folds] == [160] * 5


def test_no_overlap_between_train_and_test_in_each_fold(folds):
    for fold in folds:
        train_ids = {case.case_id for case in fold.train}
        test_ids = {case.case_id for case in fold.test}
        assert train_ids.isdisjoint(test_ids)
        assert len(train_ids) == len(fold.train)


def test_every_case_is_evaluated_exactly_once(folds, labeled_cases):
    evaluated = [case.case_id for fold in folds for case in fold.test]
    assert len(evaluated) == len(set(evaluated)) == len(labeled_cases)
    assert set(evaluated) == {case.case_id for case in labeled_cases}


def test_train_plus_test_equals_dataset_in_each_fold(folds, labeled_cases):
    all_ids = {case.case_id for case in labeled_cases}
    for fold in folds:
        assert {c.case_id for c in fold.train} | {c.case_id for c in fold.test} == all_ids


def test_class_distribution_is_preserved(folds):
    for fold in folds:
        assert fold.class_counts("test") == dict.fromkeys(EXPECTED_CLASSES, 8)
        assert fold.class_counts("train") == dict.fromkeys(EXPECTED_CLASSES, 32)


def test_same_seed_gives_same_folds(labeled_cases):
    first = stratified_folds(labeled_cases, 5, 7)
    second = stratified_folds(labeled_cases, 5, 7)
    assert [[c.case_id for c in f.test] for f in first] == [
        [c.case_id for c in f.test] for f in second
    ]


def test_different_seed_changes_folds(labeled_cases):
    first = stratified_folds(labeled_cases, 5, 1)
    second = stratified_folds(labeled_cases, 5, 2)
    assert [[c.case_id for c in f.test] for f in first] != [
        [c.case_id for c in f.test] for f in second
    ]


def test_folds_do_not_depend_on_input_order(labeled_cases):
    reference = stratified_folds(labeled_cases, 5, 42)
    reversed_input = stratified_folds(list(reversed(labeled_cases)), 5, 42)
    for a, b in zip(reference, reversed_input):
        assert {c.case_id for c in a.test} == {c.case_id for c in b.test}


def test_global_random_state_is_not_modified(labeled_cases):
    import random

    random.seed(123)
    expected_next = random.random()
    random.seed(123)
    stratified_folds(labeled_cases, 5, 42)
    assert random.random() == expected_next


def test_uneven_classes_are_balanced_as_much_as_possible():
    # 13 casos por classe: não é múltiplo de 5.
    cases = [
        _case(index, label)
        for index, label in enumerate(
            (label for label in EXPECTED_CLASSES for _ in range(13)), start=1
        )
    ]
    folds = stratified_folds(cases, 5, 3)
    assert sum(len(f.test) for f in folds) == 65
    for label in EXPECTED_CLASSES:
        per_fold = [f.class_counts("test")[label] for f in folds]
        assert max(per_fold) - min(per_fold) <= 1
    sizes = [len(f.test) for f in folds]
    assert max(sizes) - min(sizes) <= 1


def test_works_with_a_smaller_generated_dataset():
    dataset = generate_dataset(n_per_class=10, seed=1)
    folds = stratified_folds(dataset.cases, 5, 42)
    assert [len(f.test) for f in folds] == [10] * 5


@pytest.mark.parametrize("n_splits", [1, 0, -2, True, 2.0])
def test_invalid_number_of_splits_is_rejected(labeled_cases, n_splits):
    with pytest.raises(ValueError, match="n_splits"):
        stratified_folds(labeled_cases, n_splits)


def test_more_splits_than_cases_is_rejected():
    with pytest.raises(ValueError, match="ao menos"):
        stratified_folds([_case(1, "H0"), _case(2, "H1")], 5)


def test_duplicate_case_ids_are_rejected():
    cases = [_case(1, "H0")] * 6
    with pytest.raises(ValueError, match="duplicado"):
        stratified_folds(cases, 5)


def test_invalid_seed_is_rejected(labeled_cases):
    with pytest.raises(ValueError, match="seed"):
        stratified_folds(labeled_cases, 5, "42")  # type: ignore[arg-type]


def test_class_counts_rejects_unknown_part(folds):
    with pytest.raises(ValueError):
        folds[0].class_counts("validation")

