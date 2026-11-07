"""Avaliação EXPLORATÓRIA da integração com o LLM local.

ATENÇÃO: relatos e análises são sintéticos, a amostra é pequena e o modelo é
executado uma vez por item. Os números descrevem o comportamento nesta massa, não
a eficácia em lavouras reais nem uma estimativa geral de qualidade.

Exige o Ollama em execução com o modelo configurado; não baixa nada. Salva os
resultados em ``data/llm_evaluation/``, sem tocar em ``data/evaluation/``.

Uso:
    python -m app.evaluation.llm_exploratory
"""

import json
import logging
import math
import time
from collections import Counter
from pathlib import Path
from typing import Any, Literal

from app.coordinator import build_coordinator
from app.data.generator import DEFAULT_OUTPUT_PATH, load_dataset
from app.llm.errors import LLMError
from app.llm.schemas import CaseExtractionResponse, ExtractedAgriculturalData
from app.llm.service import LLMService, build_llm_service
from app.llm.service import logger as service_logger
from app.models.analysis import AgriculturalAnalysisResponse

OUTPUT_DIR = Path(__file__).resolve().parents[2] / "data" / "llm_evaluation"
CASES_PATH = OUTPUT_DIR / "extraction_cases.json"
RESULTS_PATH = OUTPUT_DIR / "results.json"

FIELDS = tuple(ExtractedAgriculturalData.model_fields)

# Casos reais do dataset que cobrem as três relações entre os agentes.
EXPLANATION_SAMPLES_PER_AGREEMENT = {
    "agreement": 3,
    "partial_agreement": 3,
    "divergence": 3,
}

FieldOutcome = Literal[
    "correct_value",
    "correct_absent",
    "missed",
    "invented",
    "wrong_value",
]


def classify_field(expected: Any, extracted: Any) -> FieldOutcome:
    """Compara um campo extraído com o valor definido previamente."""
    if expected is None:
        return "correct_absent" if extracted is None else "invented"
    if extracted is None:
        return "missed"
    if isinstance(expected, bool) or isinstance(extracted, bool):
        same = expected is extracted
    elif isinstance(expected, str) or isinstance(extracted, str):
        same = expected == extracted
    else:
        same = math.isclose(expected, extracted)
    return "correct_value" if same else "wrong_value"


def score_extraction(
    expected: dict[str, Any], response: CaseExtractionResponse
) -> dict[str, FieldOutcome]:
    extracted = response.extracted_data
    return {
        field: classify_field(expected.get(field), getattr(extracted, field))
        for field in FIELDS
    }


def needs_manual_correction(outcomes: dict[str, FieldOutcome]) -> bool:
    """Um campo perdido, inventado ou errado exige correção além do preenchimento."""
    return any(
        outcome in ("missed", "invented", "wrong_value")
        for outcome in outcomes.values()
    )


def evaluate_extraction(service: LLMService) -> dict[str, Any]:
    cases = json.loads(CASES_PATH.read_text(encoding="utf-8"))["cases"]
    items = []
    totals = Counter[str]()
    for case in cases:
        started = time.perf_counter()
        try:
            response = service.extract(case["text"])
        except LLMError as error:
            items.append({"id": case["id"], "error": error.code})
            totals["request_failed"] += 1
            continue
        outcomes = score_extraction(case["expected"], response)
        totals.update(outcomes.values())
        items.append(
            {
                "id": case["id"],
                "category": case["category"],
                "text": case["text"],
                "seconds": round(time.perf_counter() - started, 1),
                "outcomes": outcomes,
                "needs_manual_correction": needs_manual_correction(outcomes),
                "response": response.model_dump(),
            }
        )
    return {
        "reports": len(cases),
        "fields": len(cases) * len(FIELDS),
        "totals": dict(totals),
        "reports_without_correction": sum(
            not item.get("needs_manual_correction", True) for item in items
        ),
        "items": items,
    }


def select_analyses() -> list[AgriculturalAnalysisResponse]:
    """Primeiros casos do dataset em cada relação, analisados pelos agentes reais."""
    coordinator = build_coordinator()
    remaining = dict(EXPLANATION_SAMPLES_PER_AGREEMENT)
    selected = []
    for labeled in load_dataset(DEFAULT_OUTPUT_PATH).cases:
        analysis = coordinator.analyze(labeled.to_input_case())
        if remaining.get(analysis.agreement, 0) > 0:
            remaining[analysis.agreement] -= 1
            selected.append(analysis)
    return selected


class _RejectionLog(logging.Handler):
    """Guarda os motivos das explicações rejeitadas, registrados pelo serviço."""

    def __init__(self) -> None:
        super().__init__(level=logging.WARNING)
        self.messages: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.messages.append(record.getMessage())


def evaluate_explanation(service: LLMService) -> dict[str, Any]:
    items = []
    for analysis in select_analyses():
        rejections = _RejectionLog()
        service_logger.addHandler(rejections)
        started = time.perf_counter()
        try:
            response = service.explain(analysis)
            outcome: dict[str, Any] = {"explanation": response.explanation}
        except LLMError as error:
            outcome = {"error": error.code}
        finally:
            service_logger.removeHandler(rejections)
        items.append(
            {
                "case_id": analysis.case_id,
                "agreement": analysis.agreement,
                "final_hypothesis": analysis.final_hypothesis,
                "bayesian_top": analysis.bayesian_result.most_likely_hypothesis,
                "seconds": round(time.perf_counter() - started, 1),
                "rejected_attempts": rejections.messages,
                **outcome,
            }
        )
    return {
        "analyses": len(items),
        "accepted": sum("explanation" in item for item in items),
        "accepted_first_attempt": sum(
            "explanation" in item and not item["rejected_attempts"] for item in items
        ),
        "items": items,
    }


def require_llm() -> tuple[LLMService, str | None]:
    """Serviço e modelo em uso; encerra o script se o Ollama não estiver disponível."""
    service = build_llm_service()
    if service is None:
        raise SystemExit("Integração desativada (OLLAMA_ENABLED=false).")
    status = service.status()
    if status.status != "available":
        raise SystemExit(f"Ollama ou modelo indisponível: {status.status}.")
    return service, status.model


def main() -> None:
    service, model = require_llm()

    results = {
        "notice": "Avaliação exploratória sobre dados sintéticos; não mede eficácia real.",
        "model": model,
        "extraction": evaluate_extraction(service),
        "explanation": evaluate_explanation(service),
    }
    RESULTS_PATH.write_text(
        json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"Extração: {results['extraction']['totals']}")
    print(
        "Relatos sem correção: "
        f"{results['extraction']['reports_without_correction']}"
        f"/{results['extraction']['reports']}"
    )
    print(
        f"Explicações aceitas: {results['explanation']['accepted']}"
        f"/{results['explanation']['analyses']}"
    )
    print(f"Resultados em {RESULTS_PATH}")


if __name__ == "__main__":
    main()
