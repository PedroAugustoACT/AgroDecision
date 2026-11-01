import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def make_case(**overrides) -> dict:
    case = {
        "case_id": "CASE-001",
        "crop": "tomateiro",
        "soil_moisture": 25,
        "temperature": 32,
        "days_since_last_irrigation": 4,
        "nutritional_indicator": "normal",
        "insects_observed": False,
        "spots_observed": False,
    }
    case.update(overrides)
    return case


def post_case(payload: dict):
    return client.post("/cases/validate", json=payload)


def assert_rejected(response, field: str | None = None) -> None:
    assert response.status_code == 422
    if field is not None:
        locations = [error["loc"] for error in response.json()["detail"]]
        assert any(field in loc for loc in locations)


def test_health_returns_ok() -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_valid_case_is_accepted() -> None:
    response = post_case(make_case())

    assert response.status_code == 200
    assert response.json() == {
        "valid": True,
        "message": "Caso validado com sucesso.",
        "case": make_case(soil_moisture=25.0, temperature=32.0),
    }


def test_optional_booleans_default_to_false() -> None:
    payload = make_case()
    del payload["insects_observed"]
    del payload["spots_observed"]

    response = post_case(payload)

    assert response.status_code == 200
    case = response.json()["case"]
    assert case["insects_observed"] is False
    assert case["spots_observed"] is False


@pytest.mark.parametrize("value", [0, 100])
def test_soil_moisture_limits_are_accepted(value: float) -> None:
    assert post_case(make_case(soil_moisture=value)).status_code == 200


@pytest.mark.parametrize("value", [100.1, 101])
def test_soil_moisture_above_100_is_rejected(value: float) -> None:
    assert_rejected(post_case(make_case(soil_moisture=value)), "soil_moisture")


@pytest.mark.parametrize("value", [-0.1, -1])
def test_soil_moisture_below_zero_is_rejected(value: float) -> None:
    assert_rejected(post_case(make_case(soil_moisture=value)), "soil_moisture")


@pytest.mark.parametrize("value", [-10.1, 60.1])
def test_temperature_out_of_range_is_rejected(value: float) -> None:
    assert_rejected(post_case(make_case(temperature=value)), "temperature")


def test_unsupported_crop_is_rejected() -> None:
    assert_rejected(post_case(make_case(crop="milho")), "crop")


def test_unsupported_nutritional_indicator_is_rejected() -> None:
    response = post_case(make_case(nutritional_indicator="medio"))

    assert_rejected(response, "nutritional_indicator")


def test_negative_days_since_last_irrigation_is_rejected() -> None:
    response = post_case(make_case(days_since_last_irrigation=-1))

    assert_rejected(response, "days_since_last_irrigation")


@pytest.mark.parametrize("value", ["", "   "])
def test_empty_case_id_is_rejected(value: str) -> None:
    assert_rejected(post_case(make_case(case_id=value)), "case_id")


def test_unknown_field_is_rejected() -> None:
    assert_rejected(post_case(make_case(ph=6.5)), "ph")


@pytest.mark.parametrize(
    "field",
    [
        "case_id",
        "crop",
        "soil_moisture",
        "temperature",
        "days_since_last_irrigation",
        "nutritional_indicator",
    ],
)
def test_missing_required_field_is_rejected(field: str) -> None:
    payload = make_case()
    del payload[field]

    assert_rejected(post_case(payload), field)


@pytest.mark.parametrize("field", ["insects_observed", "spots_observed"])
@pytest.mark.parametrize("value", ["true", "sim", 1, "yes"])
def test_invalid_boolean_is_not_coerced(field: str, value: object) -> None:
    assert_rejected(post_case(make_case(**{field: value})), field)


@pytest.mark.parametrize("value", ["25", "abc"])
def test_numeric_string_is_not_coerced(value: str) -> None:
    assert_rejected(post_case(make_case(soil_moisture=value)), "soil_moisture")

