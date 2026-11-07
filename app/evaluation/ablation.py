"""Teste de ablação: o que muda quando cada agente é removido.

ATENÇÃO: dados e rótulos são sintéticos, e os relatos são gerados por um modelo de
texto a partir dos casos. Os números descrevem este experimento, não a eficácia em
lavouras reais. Cada caso é avaliado com uma rede treinada sem ele (mesmos folds da
avaliação experimental). O rótulo só é usado depois da inferência.

Duas etapas:

1. Sem LLM, nos 200 casos: reproduz a avaliação experimental e mede a remoção de
   fatos, para ver o efeito da inferência sobre dados ausentes.
2. Com o LLM real, em uma amostra estratificada: mede a remoção de cada agente.

Exige o Ollama na segunda etapa e não baixa nada. Salva em ``data/ablation/``, sem
tocar em ``data/evaluation/``.

Uso:
    python -m app.evaluation.ablation
"""

import json
import logging
import time
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any, Final

from app.agents.bayesian import BayesianAgent, train_network
from app.agents.llm import LLMAgent, load_protocols
from app.agents.neurosymbolic import FusionConfig, NeuroSymbolicAgent
from app.agents.neurosymbolic.partial import assess_rules, partial_symbolic_result
from app.agents.neurosymbolic.report_agent import ReportNeuroSymbolicAgent
from app.agents.symbolic import SymbolicAgent
from app.data.generator import DEFAULT_OUTPUT_PATH, load_dataset
from app.evaluation.cross_validation import Fold, stratified_folds
from app.evaluation.metrics import LABELS, mcnemar_exact
from app.evaluation.symbolic_top1 import symbolic_top1
from app.llm.errors import LLMError
from app.llm.schemas import ExtractedAgriculturalData
from app.llm.service import LLMService, build_llm_service
from app.models.agent import HypothesisCode
from app.models.case import AgriculturalCase
from app.models.dataset import LabeledCase

OUTPUT_DIR: Final = Path(__file__).resolve().parents[2] / "data" / "ablation"
RESULTS_PATH: Final = OUTPUT_DIR / "results.json"

CASES_PER_CLASS_PER_FOLD: Final = 2
FAILURE: Final = "FALHA"
FACT_FIELDS: Final = tuple(ExtractedAgriculturalData.model_fields)

# Definida antes da execução. Em "sem_neurosimbolico" não há integração: os agentes
# votam, e sem maioria vale o Bayesiano, o único com uma ordem entre as hipóteses.
TIE_BREAK: Final = "bayesiano"

Prediction = str  # hipótese ou ``FAILURE``


def render_report(case: AgriculturalCase) -> str:
    """Relato completo em frases separadas, sem nenhum rótulo."""
    moisture = f"{case.soil_moisture:g}".replace(".", ",")
    temperature = f"{case.temperature:g}".replace(".", ",")
    days = case.days_since_last_irrigation
    irrigation = {0: "Irriguei hoje.", 1: "Irriguei há 1 dia."}.get(
        days, f"Irriguei há {days} dias."
    )
    nutrition = (
        "Não sei qual é o indicador nutricional."
        if case.nutritional_indicator == "desconhecido"
        else f"O indicador nutricional está {case.nutritional_indicator}."
    )
    return " ".join(
        (
            f"A umidade do solo está em {moisture}%.",
            f"A temperatura é de {temperature} graus.",
            irrigation,
            nutrition,
            "Vi insetos nas plantas." if case.insects_observed else "Não vi insetos.",
            "Vi manchas nas folhas." if case.spots_observed else "Não vi manchas.",
        )
    )


def select_sample(
    folds: Sequence[Fold], per_class: int = CASES_PER_CLASS_PER_FOLD
) -> dict[int, list[LabeledCase]]:
    """Primeiros casos de cada classe em cada fold, pela ordem de ``case_id``."""
    sample: dict[int, list[LabeledCase]] = {}
    for fold in folds:
        chosen: list[LabeledCase] = []
        for label in LABELS:
            members = sorted(
                (case for case in fold.test if case.expected_class == label),
                key=lambda case: case.case_id,
            )
            chosen.extend(members[:per_class])
        sample[fold.index] = chosen
    return sample


def majority_vote(votes: Mapping[str, Prediction]) -> Prediction:
    """Maioria entre os agentes; sem maioria, vale ``TIE_BREAK``."""
    valid = [vote for vote in votes.values() if vote != FAILURE]
    if not valid:
        return FAILURE
    top, count = Counter(valid).most_common(1)[0]
    return top if count > 1 else votes[TIE_BREAK]


def score(y_true: Sequence[str], y_pred: Sequence[Prediction]) -> dict[str, float]:
    """Métricas macro sobre as cinco classes; uma falha conta como erro."""
    correct = sum(true == predicted for true, predicted in zip(y_true, y_pred))
    return {
        "accuracy": round(correct / len(y_true), 4),
        "macro_f1": round(macro_f1(y_true, y_pred), 4),
        "failures": sum(prediction == FAILURE for prediction in y_pred),
    }


def macro_f1(y_true: Sequence[str], y_pred: Sequence[str]) -> float:
    """Média do F1 das cinco classes; ``FAILURE`` não é uma delas."""
    f1_values = []
    for label in LABELS:
        tp = sum(t == label and p == label for t, p in zip(y_true, y_pred))
        fp = sum(t != label and p == label for t, p in zip(y_true, y_pred))
        fn = sum(t == label and p != label for t, p in zip(y_true, y_pred))
        f1_values.append(2 * tp / (2 * tp + fp + fn) if tp else 0.0)
    return sum(f1_values) / len(f1_values)


def compare_with_reference(
    y_true: Sequence[str],
    reference: Sequence[Prediction],
    candidate: Sequence[Prediction],
) -> dict[str, float]:
    """Casos em que a resposta mudou e teste pareado de acertos."""
    test = mcnemar_exact(
        [p == t for p, t in zip(reference, y_true)],
        [p == t for p, t in zip(candidate, y_true)],
    )
    return {
        "changed_predictions": sum(a != b for a, b in zip(reference, candidate)),
        "only_reference_correct": test["only_a_correct"],
        "only_candidate_correct": test["only_b_correct"],
        "mcnemar_p": round(test["p_value"], 4),
    }


def rules_top1(facts: Mapping[str, Any], case_id: str) -> HypothesisCode:
    """Top-1 só das regras; sem nenhuma regra decidida, assume-se H0."""
    result = partial_symbolic_result(assess_rules(facts), facts, case_id)
    return symbolic_top1(result) if result.evidences else "H0"


def case_facts(case: AgriculturalCase) -> dict[str, Any]:
    return {field: getattr(case, field) for field in FACT_FIELDS}


def evaluate_without_llm(cases: Sequence[LabeledCase]) -> dict[str, Any]:
    """Etapa 1: agentes determinísticos e remoção de fatos, nos 200 casos."""
    true_labels: list[str] = []
    predictions: dict[str, list[Prediction]] = {
        name: [] for name in ("simbolico_top1", "bayesiano", "neurosimbolico")
    }
    masked: dict[str, dict[str, list[Prediction]]] = {
        field: {"neurosimbolico": [], "regras": []} for field in FACT_FIELDS
    }

    for fold in stratified_folds(cases):
        bayesian = BayesianAgent(train_network(fold.train))
        symbolic = SymbolicAgent()
        hybrid = NeuroSymbolicAgent(symbolic, bayesian)
        partial = ReportNeuroSymbolicAgent(_no_extraction, bayesian)
        for labeled in fold.test:
            case = labeled.to_input_case()
            true_labels.append(labeled.expected_class)
            predictions["simbolico_top1"].append(symbolic_top1(symbolic.analyze(case)))
            predictions["bayesiano"].append(bayesian.analyze(case).most_likely_hypothesis)
            predictions["neurosimbolico"].append(hybrid.analyze(case).most_likely_hypothesis)
            for field in FACT_FIELDS:
                facts = {**case_facts(case), field: None}
                masked[field]["neurosimbolico"].append(
                    partial.infer(facts, case.case_id).most_likely_hypothesis
                )
                masked[field]["regras"].append(rules_top1(facts, case.case_id))

    return {
        "cases": len(true_labels),
        "complete_facts": {
            name: score(true_labels, values) for name, values in predictions.items()
        },
        "without_one_fact": {
            field: {name: score(true_labels, values) for name, values in result.items()}
            for field, result in masked.items()
        },
    }


def _no_extraction(report: str) -> Any:
    raise AssertionError("esta etapa não usa o LLM")


def evaluate_case(
    case: AgriculturalCase,
    extract: Callable[[str], Any],
    llm_agent: LLMAgent,
    bayesian: BayesianAgent,
) -> dict[str, Any]:
    """Executa uma vez cada etapa cara e deriva todas as configurações."""
    symbolic = SymbolicAgent()
    hybrid = NeuroSymbolicAgent(symbolic, bayesian)
    full = ReportNeuroSymbolicAgent(extract, bayesian)
    no_rules = ReportNeuroSymbolicAgent(
        extract, bayesian, FusionConfig(symbolic_weight=0.0)
    )
    without_llm = hybrid.analyze(case).most_likely_hypothesis

    extraction_failed = False
    try:
        extraction = extract(render_report(case))
        facts = extraction.extracted_data.model_dump()
    except LLMError:
        extraction_failed, facts = True, None

    try:
        llm_top: Prediction = llm_agent.analyze(case).most_likely_hypothesis
    except LLMError:
        llm_top = FAILURE

    if extraction_failed:
        completo = sem_simbolico = sem_bayesiano = bayes_top = FAILURE
        facts_correct = 0
    else:
        completo = full.infer(facts, case.case_id).most_likely_hypothesis
        sem_simbolico = bayes_top = no_rules.infer(
            facts, case.case_id
        ).most_likely_hypothesis
        sem_bayesiano = rules_top1(facts, case.case_id)
        facts_correct = sum(facts[f] == getattr(case, f) for f in FACT_FIELDS)

    return {
        "completo": completo,
        "sem_llm_extracao": without_llm,
        "sem_simbolico": sem_simbolico,
        "sem_bayesiano": sem_bayesiano,
        "sem_neurosimbolico": majority_vote(
            {"simbolico": sem_bayesiano, "bayesiano": bayes_top, "llm": llm_top}
        ),
        "sem_agente_llm": completo,
        "agente_llm_isolado": llm_top,
        "_facts_correct": facts_correct,
    }


def evaluate_with_llm(cases: Sequence[LabeledCase], service: LLMService) -> dict[str, Any]:
    """Etapa 2: remoção de cada agente, com o LLM real, na amostra."""
    folds = stratified_folds(cases)
    sample = select_sample(folds)
    llm_agent = LLMAgent(service.client, load_protocols())

    items: list[dict[str, Any]] = []
    for fold in folds:
        bayesian = BayesianAgent(train_network(fold.train))
        for labeled in sample[fold.index]:
            started = time.perf_counter()
            result = evaluate_case(
                labeled.to_input_case(), service.extract, llm_agent, bayesian
            )
            items.append(
                {
                    "case_id": labeled.case_id,
                    "fold": fold.index,
                    "expected": labeled.expected_class,
                    "seconds": round(time.perf_counter() - started, 1),
                    **result,
                }
            )
            print(f"{labeled.case_id}: {result['completo']}", flush=True)

    y_true = [item["expected"] for item in items]
    configurations = [
        key
        for key in items[0]
        if key not in ("case_id", "fold", "expected", "seconds")
        and not key.startswith("_")
    ]
    reference = [item["completo"] for item in items]
    return {
        "cases": len(items),
        "fact_accuracy": round(
            sum(item["_facts_correct"] for item in items)
            / (len(items) * len(FACT_FIELDS)),
            4,
        ),
        "configurations": {
            name: {
                **score(y_true, [item[name] for item in items]),
                **compare_with_reference(
                    y_true, reference, [item[name] for item in items]
                ),
            }
            for name in configurations
        },
        "items": items,
    }


def main() -> None:
    logging.basicConfig(level=logging.ERROR)
    cases = load_dataset(DEFAULT_OUTPUT_PATH).cases
    results: dict[str, Any] = {
        "notice": (
            "Ablação exploratória sobre dados sintéticos e relatos gerados por modelo "
            "de texto; não mede eficácia real."
        ),
        "without_llm": evaluate_without_llm(cases),
    }
    print(json.dumps(results["without_llm"]["complete_facts"], indent=2), flush=True)

    service = build_llm_service()
    if service is None:
        raise SystemExit("Integração desativada (OLLAMA_ENABLED=false).")
    status = service.status()
    if status.status != "available":
        raise SystemExit(f"Ollama ou modelo indisponível: {status.status}.")
    results["model"] = status.model
    results["with_llm"] = evaluate_with_llm(cases, service)

    OUTPUT_DIR.mkdir(exist_ok=True)
    RESULTS_PATH.write_text(
        json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(results["with_llm"]["configurations"], indent=2), flush=True)
    print(f"Resultados em {RESULTS_PATH}")


if __name__ == "__main__":
    main()
