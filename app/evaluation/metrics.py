"""Métricas de avaliação (implementadas em Python puro).

Convenções:

- ``zero_division = 0``: precisão (ou revocação) sem denominador vale 0.
- Médias *macro* são calculadas sobre as cinco classes H0 a H4, com peso igual.
- A acurácia balanceada é a média da revocação das classes com ao menos um caso
  real. Com todas as classes presentes, ela coincide matematicamente com a
  revocação macro.
- Desvio-padrão: amostral (n - 1), apenas descritivo da variação entre folds.
"""

import math
import random
import statistics
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Final

from app.models.dataset import EXPECTED_CLASSES

LABELS: Final[tuple[str, ...]] = tuple(EXPECTED_CLASSES)
OVERALL_METRIC_NAMES: Final[tuple[str, ...]] = (
    "accuracy",
    "macro_precision",
    "macro_recall",
    "macro_f1",
    "balanced_accuracy",
)


def _divide(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator else 0.0


def _f1(precision: float, recall: float) -> float:
    return _divide(2 * precision * recall, precision + recall)


# --- Multiclasse --------------------------------------------------------------


def confusion_matrix(
    y_true: Sequence[str],
    y_pred: Sequence[str],
    labels: Sequence[str] = LABELS,
) -> list[list[int]]:
    """Matriz de confusão: linhas = classe real, colunas = classe predita.

    A ordem das linhas e colunas segue ``labels`` (padrão H0 a H4).

    Raises:
        ValueError: se os tamanhos diferirem ou houver rótulo fora de ``labels``.
    """
    if len(y_true) != len(y_pred):
        raise ValueError(
            f"y_true e y_pred têm tamanhos diferentes: {len(y_true)} != {len(y_pred)}"
        )
    index = {label: position for position, label in enumerate(labels)}
    matrix = [[0] * len(labels) for _ in labels]
    for true, predicted in zip(y_true, y_pred):
        if true not in index or predicted not in index:
            raise ValueError(f"Rótulo desconhecido: real={true!r}, predito={predicted!r}")
        matrix[index[true]][index[predicted]] += 1
    return matrix


@dataclass(frozen=True)
class ClassMetrics:
    precision: float
    recall: float
    f1: float
    support: int


def per_class_metrics(
    matrix: Sequence[Sequence[int]], labels: Sequence[str] = LABELS
) -> dict[str, ClassMetrics]:
    """Precisão, revocação, F1 e quantidade de casos reais de cada classe."""
    result: dict[str, ClassMetrics] = {}
    for position, label in enumerate(labels):
        true_positive = matrix[position][position]
        predicted = sum(row[position] for row in matrix)
        support = sum(matrix[position])
        precision = _divide(true_positive, predicted)
        recall = _divide(true_positive, support)
        result[label] = ClassMetrics(precision, recall, _f1(precision, recall), support)
    return result


def overall_metrics(
    matrix: Sequence[Sequence[int]], labels: Sequence[str] = LABELS
) -> dict[str, float]:
    """Acurácia, precisão/revocação/F1 macro e acurácia balanceada."""
    per_class = per_class_metrics(matrix, labels)
    total = sum(sum(row) for row in matrix)
    correct = sum(matrix[position][position] for position in range(len(labels)))
    values = list(per_class.values())
    with_support = [item.recall for item in values if item.support > 0]
    return {
        "accuracy": _divide(correct, total),
        "macro_precision": statistics.fmean(item.precision for item in values),
        "macro_recall": statistics.fmean(item.recall for item in values),
        "macro_f1": statistics.fmean(item.f1 for item in values),
        "balanced_accuracy": statistics.fmean(with_support) if with_support else 0.0,
    }


def classification_metrics(
    y_true: Sequence[str], y_pred: Sequence[str]
) -> dict[str, float]:
    """Atalho: métricas gerais direto a partir dos rótulos."""
    return overall_metrics(confusion_matrix(y_true, y_pred))


# --- Multirrótulo (agente simbólico) -----------------------------------------


@dataclass(frozen=True)
class BinaryCounts:
    tp: int
    fp: int
    fn: int
    tn: int


def multilabel_counts(
    y_true: Sequence[str],
    predicted_sets: Sequence[Sequence[str]],
    labels: Sequence[str] = LABELS,
) -> dict[str, BinaryCounts]:
    """Trata cada hipótese como uma classe binária independente.

    - VP: a hipótese é a esperada e está entre as identificadas.
    - FP: a hipótese não é a esperada e foi identificada.
    - FN: a hipótese é a esperada e não foi identificada.
    - VN: a hipótese não é a esperada e não foi identificada.
    """
    if len(y_true) != len(predicted_sets):
        raise ValueError("y_true e predicted_sets têm tamanhos diferentes")
    counts = {label: [0, 0, 0, 0] for label in labels}  # tp, fp, fn, tn
    for true, predicted in zip(y_true, predicted_sets):
        if true not in counts:
            raise ValueError(f"Rótulo esperado desconhecido: {true!r}")
        chosen = set(predicted)
        unknown = chosen - set(labels)
        if unknown:
            raise ValueError(f"Hipóteses desconhecidas: {sorted(unknown)}")
        for label in labels:
            expected = label == true
            identified = label in chosen
            if expected and identified:
                counts[label][0] += 1
            elif identified:
                counts[label][1] += 1
            elif expected:
                counts[label][2] += 1
            else:
                counts[label][3] += 1
    return {label: BinaryCounts(*values) for label, values in counts.items()}


def binary_metrics(counts: BinaryCounts) -> dict[str, float]:
    precision = _divide(counts.tp, counts.tp + counts.fp)
    recall = _divide(counts.tp, counts.tp + counts.fn)
    return {
        "precision": precision,
        "recall": recall,
        "f1": _f1(precision, recall),
        "specificity": _divide(counts.tn, counts.tn + counts.fp),
    }


def multilabel_overall(
    y_true: Sequence[str],
    predicted_sets: Sequence[Sequence[str]],
    labels: Sequence[str] = LABELS,
) -> dict[str, float]:
    """Métricas agregadas da avaliação multirrótulo.

    - ``micro_*``: somam VP/FP/FN de todas as hipóteses antes de calcular.
    - ``macro_*``: média simples das métricas por hipótese.
    - ``subset_accuracy``: o conjunto identificado é exatamente ``{esperada}``.
    - ``hit_rate``: a hipótese esperada está no conjunto (igual à revocação micro,
      pois há um único rótulo esperado por caso).
    - ``hamming_loss``: fração de decisões binárias (caso x hipótese) erradas.
    - ``mean_set_size``: tamanho médio do conjunto de hipóteses identificadas.
    - ``multiple_hypotheses_rate``: fração de casos com mais de uma hipótese.
    - ``expected_accuracy_uniform_tie``: acurácia esperada se, em cada caso, uma
      hipótese do conjunto fosse escolhida uniformemente (cálculo exato, sem
      sorteio): soma de 1/|conjunto| quando a esperada pertence ao conjunto.
    """
    counts = multilabel_counts(y_true, predicted_sets, labels)
    n = len(y_true)
    per_label = [binary_metrics(c) for c in counts.values()]

    tp = sum(c.tp for c in counts.values())
    fp = sum(c.fp for c in counts.values())
    fn = sum(c.fn for c in counts.values())
    micro_precision = _divide(tp, tp + fp)
    micro_recall = _divide(tp, tp + fn)

    sets = [set(s) for s in predicted_sets]
    return {
        "micro_precision": micro_precision,
        "micro_recall": micro_recall,
        "micro_f1": _f1(micro_precision, micro_recall),
        "macro_precision": statistics.fmean(m["precision"] for m in per_label),
        "macro_recall": statistics.fmean(m["recall"] for m in per_label),
        "macro_f1": statistics.fmean(m["f1"] for m in per_label),
        "subset_accuracy": _divide(
            sum(1 for t, s in zip(y_true, sets) if s == {t}), n
        ),
        "hit_rate": _divide(sum(1 for t, s in zip(y_true, sets) if t in s), n),
        "hamming_loss": _divide(fp + fn, n * len(labels)),
        "mean_set_size": _divide(sum(len(s) for s in sets), n),
        "multiple_hypotheses_rate": _divide(sum(1 for s in sets if len(s) > 1), n),
        "expected_accuracy_uniform_tie": _divide(
            sum(1 / len(s) for t, s in zip(y_true, sets) if t in s), n
        ),
    }


# --- Estatística descritiva e inferencial ------------------------------------


def mean_std(values: Sequence[float]) -> tuple[float, float]:
    """Média e desvio-padrão amostral (0 se houver menos de dois valores)."""
    if not values:
        raise ValueError("É necessário ao menos um valor.")
    mean = statistics.fmean(values)
    return mean, statistics.stdev(values) if len(values) > 1 else 0.0


def mcnemar_exact(correct_a: Sequence[bool], correct_b: Sequence[bool]) -> dict[str, float]:
    """Teste de McNemar exato (binomial bilateral) para predições pareadas.

    Compara as taxas de acerto de dois classificadores avaliados nos **mesmos**
    casos. Considera apenas os casos discordantes: ``b`` (só A acertou) e ``c``
    (só B acertou). Sob H0 de mesma taxa de acerto, ``b ~ Binomial(b + c, 0,5)``.
    """
    if len(correct_a) != len(correct_b):
        raise ValueError("As sequências de acertos têm tamanhos diferentes")
    only_a = sum(1 for a, b in zip(correct_a, correct_b) if a and not b)
    only_b = sum(1 for a, b in zip(correct_a, correct_b) if b and not a)
    discordant = only_a + only_b
    if discordant == 0:
        p_value = 1.0
    else:
        tail = sum(math.comb(discordant, i) for i in range(min(only_a, only_b) + 1))
        p_value = min(1.0, 2 * tail / 2**discordant)
    return {
        "only_a_correct": only_a,
        "only_b_correct": only_b,
        "discordant": discordant,
        "p_value": p_value,
    }


def paired_bootstrap_difference(
    y_true: Sequence[str],
    predictions: Mapping[str, Sequence[str]],
    pairs: Sequence[tuple[str, str]],
    metric: Callable[[Sequence[str], Sequence[str]], float],
    n_resamples: int,
    seed: int,
) -> dict[tuple[str, str], dict[str, float]]:
    """Intervalo bootstrap percentil (95%) da diferença ``metric(A) - metric(B)``.

    Reamostra os **casos** com reposição e recalcula a métrica dos dois agentes
    nos mesmos casos reamostrados (pareado). Os mesmos índices são usados em todos
    os pares. Descreve a incerteza de amostragem sobre os 200 casos, mas não a
    variabilidade do treinamento nem a de um processo gerador diferente.
    """
    if n_resamples < 1:
        raise ValueError("n_resamples deve ser >= 1")
    n = len(y_true)
    rng = random.Random(seed)
    diffs: dict[tuple[str, str], list[float]] = {pair: [] for pair in pairs}
    for _ in range(n_resamples):
        indices = [rng.randrange(n) for _ in range(n)]
        truth = [y_true[i] for i in indices]
        scores = {
            name: metric(truth, [predictions[name][i] for i in indices])
            for name in {name for pair in pairs for name in pair}
        }
        for a, b in pairs:
            diffs[(a, b)].append(scores[a] - scores[b])

    result: dict[tuple[str, str], dict[str, float]] = {}
    for (a, b), values in diffs.items():
        values.sort()
        observed = metric(y_true, predictions[a]) - metric(y_true, predictions[b])
        low = values[math.floor(0.025 * n_resamples)]
        high = values[math.ceil(0.975 * n_resamples) - 1]
        result[(a, b)] = {
            "observed_difference": observed,
            "ci95_low": low,
            "ci95_high": high,
        }
    return result

