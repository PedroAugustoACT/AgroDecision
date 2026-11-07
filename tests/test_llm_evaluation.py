"""Testes da pontuação da avaliação exploratória (sem chamar o modelo)."""

import json

import pytest

from app.evaluation.llm_exploratory import (
    CASES_PATH,
    FIELDS,
    classify_field,
    needs_manual_correction,
)


@pytest.mark.parametrize(
    ("expected", "extracted", "outcome"),
    [
        (None, None, "correct_absent"),
        (None, 15, "invented"),
        (None, False, "invented"),
        (35, 35.0, "correct_value"),
        (35, None, "missed"),
        (35, 40, "wrong_value"),
        (False, False, "correct_value"),
        (False, None, "missed"),
        (True, False, "wrong_value"),
        (0, False, "wrong_value"),
        ("normal", "normal", "correct_value"),
        ("normal", "baixo", "wrong_value"),
    ],
)
def test_classify_field(expected, extracted, outcome):
    assert classify_field(expected, extracted) == outcome


@pytest.mark.parametrize(
    ("outcome", "expected"),
    [
        ("correct_value", False),
        ("correct_absent", False),
        ("missed", True),
        ("invented", True),
        ("wrong_value", True),
    ],
)
def test_needs_manual_correction(outcome, expected):
    assert needs_manual_correction({"soil_moisture": outcome}) is expected


def test_cases_use_only_known_fields_and_cover_every_category():
    cases = json.loads(CASES_PATH.read_text(encoding="utf-8"))["cases"]

    assert len({case["id"] for case in cases}) == len(cases)
    assert {case["category"] for case in cases} >= {
        "completo",
        "parcial",
        "ausente",
        "ambiguo",
        "valor_explicito",
        "multiplas_observacoes",
    }
    for case in cases:
        assert set(case["expected"]) <= set(FIELDS)
