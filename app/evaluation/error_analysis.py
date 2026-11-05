"""Análise de erros e de divergências entre os agentes.

Trabalha somente sobre ``EvaluatedCase`` (predições já associadas ao rótulo).
O agente simbólico entra pela conversão top-1 principal (``rule_order``); veja
``symbolic_top1.py`` para a limitação dessa conversão.
"""

from collections import Counter
from collections.abc import Sequence
from typing import Final

from app.evaluation.metrics import LABELS
from app.evaluation.runner import EvaluatedCase

AGENTS: Final[tuple[str, ...]] = ("symbolic_top1", "bayesian", "neurosymbolic")

# Efeito do neuro-simbólico em relação aos dois agentes individuais, por caso.
ALL_CORRECT: Final = "all_correct"
NS_CORRECTED_ERROR: Final = "ns_corrected_error"
NS_INTRODUCED_ERROR: Final = "ns_introduced_error"
NS_WRONG_ONE_INDIVIDUAL_CORRECT: Final = "ns_wrong_one_individual_correct"
ALL_WRONG: Final = "all_wrong"
NS_EFFECTS: Final[tuple[str, ...]] = (
    ALL_CORRECT,
    NS_CORRECTED_ERROR,
    NS_INTRODUCED_ERROR,
    NS_WRONG_ONE_INDIVIDUAL_CORRECT,
    ALL_WRONG,
)


def predicted(item: EvaluatedCase, agent: str) -> str:
    """Hipótese top-1 prevista por ``agent`` para o caso."""
    prediction = item.prediction
    if agent == "symbolic_top1":
        return prediction.symbolic.top1
    if agent == "bayesian":
        return prediction.bayesian.top
    if agent == "neurosymbolic":
        return prediction.neurosymbolic.top
    raise ValueError(f"Agente desconhecido: {agent!r}")


def is_correct(item: EvaluatedCase, agent: str) -> bool:
    return predicted(item, agent) == item.expected_class


def ns_effect(item: EvaluatedCase) -> str:
    """Classifica o efeito da integração sobre o resultado dos agentes individuais.

    - ``all_correct``: os três acertaram.
    - ``ns_corrected_error``: o neuro-simbólico acertou e ao menos um agente
      individual errou.
    - ``ns_introduced_error``: os dois agentes individuais acertaram e o
      neuro-simbólico errou (erro introduzido pela integração).
    - ``ns_wrong_one_individual_correct``: o neuro-simbólico errou e exatamente um
      agente individual acertou.
    - ``all_wrong``: os três erraram.
    """
    symbolic_ok = is_correct(item, "symbolic_top1")
    bayesian_ok = is_correct(item, "bayesian")
    if is_correct(item, "neurosymbolic"):
        return ALL_CORRECT if symbolic_ok and bayesian_ok else NS_CORRECTED_ERROR
    if symbolic_ok and bayesian_ok:
        return NS_INTRODUCED_ERROR
    if symbolic_ok or bayesian_ok:
        return NS_WRONG_ONE_INDIVIDUAL_CORRECT
    return ALL_WRONG


def top1_agree(item: EvaluatedCase) -> bool:
    """Os três agentes indicam a mesma hipótese top-1 (independe do rótulo)."""
    return len({predicted(item, agent) for agent in AGENTS}) == 1


def confusion_pairs(
    cases: Sequence[EvaluatedCase], agent: str
) -> list[dict[str, object]]:
    """Pares (real, predita) com erro, do mais para o menos frequente."""
    counter = Counter(
        (item.expected_class, predicted(item, agent))
        for item in cases
        if not is_correct(item, agent)
    )
    order = {label: position for position, label in enumerate(LABELS)}
    ranked = sorted(
        counter.items(),
        key=lambda entry: (-entry[1], order[entry[0][0]], order[entry[0][1]]),
    )
    return [
        {"true": true, "predicted": pred, "count": count}
        for (true, pred), count in ranked
    ]


def analyze_errors(cases: Sequence[EvaluatedCase]) -> dict[str, object]:
    """Resumo estruturado dos erros, divergências e do efeito da integração."""
    def ids(items: Sequence[EvaluatedCase]) -> list[str]:
        return [item.case_id for item in items]

    misclassified = {
        agent: ids([c for c in cases if not is_correct(c, agent)]) for agent in AGENTS
    }

    effects: dict[str, list[str]] = {name: [] for name in NS_EFFECTS}
    for item in cases:
        effects[ns_effect(item)].append(item.case_id)

    pairwise: dict[str, int] = {}
    for position, first in enumerate(AGENTS):
        for second in AGENTS[position + 1 :]:
            pairwise[f"{first}__{second}"] = sum(
                1 for c in cases if predicted(c, first) != predicted(c, second)
            )

    disagreement = [c for c in cases if not top1_agree(c)]

    by_agreement: dict[str, dict[str, object]] = {}
    for status in ("agreement", "partial_agreement", "divergence"):
        subset = [c for c in cases if c.prediction.neurosymbolic.agreement == status]
        by_agreement[status] = {
            "cases": len(subset),
            "bayesian_accuracy": _rate(subset, "bayesian"),
            "neurosymbolic_accuracy": _rate(subset, "neurosymbolic"),
            "symbolic_top1_accuracy": _rate(subset, "symbolic_top1"),
        }

    patterns = Counter(
        (
            is_correct(c, "symbolic_top1"),
            is_correct(c, "bayesian"),
            is_correct(c, "neurosymbolic"),
        )
        for c in cases
    )

    symbolic_missed = [
        c for c in cases if c.expected_class not in c.prediction.symbolic.hypotheses
    ]
    symbolic_multiple = [c for c in cases if len(c.prediction.symbolic.hypotheses) > 1]

    return {
        "misclassified_counts": {a: len(v) for a, v in misclassified.items()},
        "misclassified_case_ids": misclassified,
        "confusion_pairs": {a: confusion_pairs(cases, a) for a in AGENTS},
        "top1_disagreement": {
            "all_three_agree": len(cases) - len(disagreement),
            "disagree": len(disagreement),
            "disagreement_case_ids": ids(disagreement),
            "pairwise_disagreements": pairwise,
        },
        "neurosymbolic_agreement_status": by_agreement,
        "neurosymbolic_effect": {
            "counts": {name: len(v) for name, v in effects.items()},
            "case_ids": effects,
            "corrected_vs_bayesian": ids(
                [
                    c
                    for c in cases
                    if is_correct(c, "neurosymbolic") and not is_correct(c, "bayesian")
                ]
            ),
            "regressed_vs_bayesian": ids(
                [
                    c
                    for c in cases
                    if not is_correct(c, "neurosymbolic") and is_correct(c, "bayesian")
                ]
            ),
            "corrected_vs_symbolic_top1": ids(
                [
                    c
                    for c in cases
                    if is_correct(c, "neurosymbolic")
                    and not is_correct(c, "symbolic_top1")
                ]
            ),
            "regressed_vs_symbolic_top1": ids(
                [
                    c
                    for c in cases
                    if not is_correct(c, "neurosymbolic")
                    and is_correct(c, "symbolic_top1")
                ]
            ),
        },
        "correctness_patterns": [
            {
                "symbolic_top1_correct": s,
                "bayesian_correct": b,
                "neurosymbolic_correct": n,
                "cases": count,
            }
            for (s, b, n), count in sorted(patterns.items(), reverse=True)
        ],
        "symbolic_multilabel": {
            "cases_with_multiple_hypotheses": len(symbolic_multiple),
            "cases_where_expected_not_identified": len(symbolic_missed),
            "expected_not_identified_case_ids": ids(symbolic_missed),
        },
    }


def _rate(cases: Sequence[EvaluatedCase], agent: str) -> float | None:
    if not cases:
        return None
    return sum(1 for c in cases if is_correct(c, agent)) / len(cases)
