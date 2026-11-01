import json
import math
import random
from collections import Counter

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.data.generator import (
    DEFAULT_CASES_PER_CLASS,
    DEFAULT_OUTPUT_PATH,
    DEFAULT_SEED,
    dataset_to_json,
    generate_dataset,
    load_dataset,
    main,
    write_dataset,
)
from app.main import app
from app.models.case import AgriculturalCase
from app.models.dataset import (
    EXPECTED_CLASSES,
    LabeledCase,
    TomatoDataset,
)


@pytest.fixture(scope="module")
def dataset() -> TomatoDataset:
    return generate_dataset()


def case_dicts(ds: TomatoDataset) -> list[dict]:
    return [case.model_dump() for case in ds.cases]


def test_default_generation_produces_200_cases(dataset: TomatoDataset) -> None:
    assert DEFAULT_SEED == 42
    assert DEFAULT_CASES_PER_CLASS == 40
    assert len(dataset.cases) == 200


def test_each_class_has_40_cases(dataset: TomatoDataset) -> None:
    counts = Counter(case.expected_class for case in dataset.cases)

    assert counts == {"H0": 40, "H1": 40, "H2": 40, "H3": 40, "H4": 40}


def test_all_expected_classes_are_present(dataset: TomatoDataset) -> None:
    assert set(EXPECTED_CLASSES) == {"H0", "H1", "H2", "H3", "H4"}
    assert {case.expected_class for case in dataset.cases} == set(EXPECTED_CLASSES)


def test_case_ids_are_unique(dataset: TomatoDataset) -> None:
    ids = [case.case_id for case in dataset.cases]

    assert len(set(ids)) == len(ids)


def test_generated_attributes_are_accepted_by_agricultural_case(
    dataset: TomatoDataset,
) -> None:
    for case in dataset.cases:
        attributes = case.model_dump(exclude={"expected_class"})
        AgriculturalCase.model_validate(attributes)
        assert case.to_input_case() == AgriculturalCase.model_validate(attributes)


def test_labels_belong_to_allowed_set(dataset: TomatoDataset) -> None:
    assert all(case.expected_class in EXPECTED_CLASSES for case in dataset.cases)


def test_same_seed_produces_identical_datasets() -> None:
    first = generate_dataset(seed=7)
    second = generate_dataset(seed=7)

    assert case_dicts(first) == case_dicts(second)
    assert dataset_to_json(first) == dataset_to_json(second)


def test_different_seeds_produce_different_datasets() -> None:
    assert case_dicts(generate_dataset(seed=1)) != case_dicts(generate_dataset(seed=2))


def test_generation_does_not_touch_global_random_state() -> None:
    random.seed(123)
    expected_next = random.random()

    random.seed(123)
    generate_dataset(n_per_class=5, seed=1)

    assert random.random() == expected_next


@pytest.mark.parametrize("n_per_class", [1, 3, 10])
def test_custom_size_is_accepted(n_per_class: int) -> None:
    ds = generate_dataset(n_per_class=n_per_class, seed=1)

    assert len(ds.cases) == 5 * n_per_class
    assert ds.metadata.cases_per_class == n_per_class
    counts = Counter(case.expected_class for case in ds.cases)
    assert set(counts.values()) == {n_per_class}


@pytest.mark.parametrize("n_per_class", [0, -5, 2.5, "40", True, None])
def test_invalid_n_per_class_is_rejected(n_per_class: object) -> None:
    with pytest.raises(ValueError, match="n_per_class"):
        generate_dataset(n_per_class=n_per_class)  # type: ignore[arg-type]


@pytest.mark.parametrize("seed", [1.5, "42", True, None])
def test_invalid_seed_is_rejected(seed: object) -> None:
    with pytest.raises(ValueError, match="seed"):
        generate_dataset(seed=seed)  # type: ignore[arg-type]


def test_json_roundtrip_preserves_data(dataset: TomatoDataset, tmp_path) -> None:
    path = tmp_path / "nested" / "cases.json"

    write_dataset(dataset, path)
    reloaded = load_dataset(path)

    assert reloaded == dataset
    assert case_dicts(reloaded) == case_dicts(dataset)


def test_json_structure_has_metadata_and_cases(dataset: TomatoDataset) -> None:
    payload = json.loads(dataset_to_json(dataset))

    assert set(payload) == {"metadata", "cases"}
    assert payload["metadata"]["synthetic"] is True
    assert payload["metadata"]["crop"] == "tomateiro"
    assert len(payload["cases"]) == 200
    assert set(payload["cases"][0]) == set(LabeledCase.model_fields)


def test_expected_class_is_not_part_of_input_model() -> None:
    assert "expected_class" not in AgriculturalCase.model_fields
    assert "expected_class" in LabeledCase.model_fields


def test_input_model_and_api_reject_expected_class(dataset: TomatoDataset) -> None:
    labeled = dataset.cases[0].model_dump()

    with pytest.raises(ValidationError):
        AgriculturalCase.model_validate(labeled)

    response = TestClient(app).post("/cases/validate", json=labeled)
    assert response.status_code == 422


def test_metadata_matches_content(dataset: TomatoDataset) -> None:
    metadata = dataset.metadata

    assert metadata.dataset_name == "tomato_cases"
    assert metadata.seed == DEFAULT_SEED
    assert metadata.total_cases == len(dataset.cases)
    assert metadata.cases_per_class == 40
    assert metadata.crop == "tomateiro"
    assert metadata.synthetic is True
    assert {case.crop for case in dataset.cases} == {metadata.crop}


def test_custom_seed_is_recorded_in_metadata() -> None:
    assert generate_dataset(n_per_class=2, seed=99).metadata.seed == 99


def test_numeric_values_are_finite_and_within_limits(dataset: TomatoDataset) -> None:
    for case in dataset.cases:
        assert math.isfinite(case.soil_moisture)
        assert math.isfinite(case.temperature)
        assert 0 <= case.soil_moisture <= 100
        assert -10 <= case.temperature <= 60
        assert case.days_since_last_irrigation >= 0


def test_inconsistent_dataset_is_rejected_with_clear_message(
    dataset: TomatoDataset,
) -> None:
    payload = json.loads(dataset_to_json(dataset))
    payload["cases"][1]["case_id"] = payload["cases"][0]["case_id"]
    payload["cases"][2]["expected_class"] = "H0"
    payload["metadata"]["total_cases"] = 199

    with pytest.raises(ValidationError) as error:
        TomatoDataset.model_validate_json(json.dumps(payload))

    message = str(error.value)
    assert "case_id duplicado" in message
    assert "total_cases" in message
    assert "classe H0" in message


def test_invalid_case_in_file_is_not_ignored(dataset: TomatoDataset) -> None:
    payload = json.loads(dataset_to_json(dataset))
    payload["cases"][0]["soil_moisture"] = 150

    with pytest.raises(ValidationError, match="soil_moisture"):
        TomatoDataset.model_validate_json(json.dumps(payload))


def test_cases_are_shuffled_so_position_does_not_reveal_class(
    dataset: TomatoDataset,
) -> None:
    # O embaralhamento ocorre antes da atribuição dos IDs: a classe não forma blocos.
    first_block = [case.expected_class for case in dataset.cases[:40]]

    assert len(set(first_block)) > 1


# --- Qualidade metodológica: classes predominantes, mas sobrepostas ---------

SIGNALS = {
    "H1": lambda c: c.soil_moisture < 30,
    "H2": lambda c: c.temperature > 35,
    "H3": lambda c: c.nutritional_indicator == "baixo",
    "H4": lambda c: c.insects_observed or c.spots_observed,
}


@pytest.mark.parametrize("expected_class", sorted(SIGNALS))
def test_class_signal_is_predominant_but_not_exclusive(
    dataset: TomatoDataset, expected_class: str
) -> None:
    signal = SIGNALS[expected_class]
    own = [c for c in dataset.cases if c.expected_class == expected_class]
    others = [c for c in dataset.cases if c.expected_class != expected_class]

    own_rate = sum(signal(c) for c in own) / len(own)
    other_rate = sum(signal(c) for c in others) / len(others)

    assert 0.5 < own_rate < 1.0  # predominante, com exceções
    assert 0.0 < other_rate < own_rate  # também aparece fora da classe


def test_h0_cases_are_not_constant(dataset: TomatoDataset) -> None:
    h0 = [c for c in dataset.cases if c.expected_class == "H0"]

    assert len({c.soil_moisture for c in h0}) > 10
    assert len({c.temperature for c in h0}) > 10
    assert len({c.nutritional_indicator for c in h0}) > 1


def test_default_output_file_is_valid_and_matches_default_generation() -> None:
    if not DEFAULT_OUTPUT_PATH.exists():
        pytest.skip("data/tomato_cases.json ainda não foi gerado")

    assert load_dataset(DEFAULT_OUTPUT_PATH) == generate_dataset()


def test_cli_rejects_invalid_arguments(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(["--cases-per-class", "0"])

    assert exit_info.value.code == 2
    assert "n_per_class" in capsys.readouterr().err
