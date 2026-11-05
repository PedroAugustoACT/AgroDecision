"""Validação cruzada estratificada determinística (sem dependências externas).

Cada caso pertence a exatamente um fold de avaliação. Os casos de cada classe são
ordenados por ``case_id``, embaralhados com uma instância local de
``random.Random(seed)`` (o estado global do ``random`` nunca é alterado) e
distribuídos em rodízio entre os folds. O deslocamento do rodízio é carregado de
uma classe para a próxima para que os tamanhos dos folds fiquem equilibrados
mesmo quando o número de casos por classe não é múltiplo do número de folds.

Esta etapa usa ``expected_class`` apenas para estratificar (garantir a mesma
distribuição de classes em cada fold). Isso não é vazamento: o rótulo não chega a
nenhum agente nem ao treinamento além do que o próprio fold de treino já contém.
"""

import random
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from app.models.dataset import EXPECTED_CLASSES, LabeledCase

DEFAULT_N_SPLITS: Final = 5
DEFAULT_SEED: Final = 42


@dataclass(frozen=True)
class Fold:
    """Uma partição treino/avaliação. ``index`` começa em 1."""

    index: int
    train: tuple[LabeledCase, ...]
    test: tuple[LabeledCase, ...]

    def class_counts(self, part: str) -> dict[str, int]:
        """Contagem por classe (H0 a H4) de ``"train"`` ou ``"test"``."""
        if part not in ("train", "test"):
            raise ValueError(f"part deve ser 'train' ou 'test'; recebido: {part!r}")
        counts = Counter(case.expected_class for case in getattr(self, part))
        return {label: counts[label] for label in EXPECTED_CLASSES}


def stratified_folds(
    cases: Sequence[LabeledCase],
    n_splits: int = DEFAULT_N_SPLITS,
    seed: int = DEFAULT_SEED,
) -> list[Fold]:
    """Divide ``cases`` em ``n_splits`` folds estratificados por classe.

    A ordem dos casos dentro de cada fold segue a ordem original de ``cases``.
    A mesma entrada e a mesma semente produzem sempre os mesmos folds,
    independentemente da ordem em que os casos são fornecidos.

    Raises:
        ValueError: se ``n_splits`` for menor que 2, maior que o número de casos,
            ou se houver ``case_id`` duplicado.
    """
    if isinstance(n_splits, bool) or not isinstance(n_splits, int) or n_splits < 2:
        raise ValueError(f"n_splits deve ser um inteiro >= 2; recebido: {n_splits!r}")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError(f"seed deve ser um inteiro; recebido: {seed!r}")
    if len(cases) < n_splits:
        raise ValueError(
            f"São necessários ao menos {n_splits} casos; recebido: {len(cases)}"
        )
    ids = [case.case_id for case in cases]
    if len(set(ids)) != len(ids):
        raise ValueError("case_id duplicado: os casos precisam ter identificadores únicos")

    rng = random.Random(seed)
    assignment: dict[str, int] = {}
    offset = 0
    for label in EXPECTED_CLASSES:
        members = sorted(
            (case for case in cases if case.expected_class == label),
            key=lambda case: case.case_id,
        )
        rng.shuffle(members)
        for position, case in enumerate(members):
            assignment[case.case_id] = (offset + position) % n_splits
        offset = (offset + len(members)) % n_splits

    folds: list[Fold] = []
    for fold_number in range(n_splits):
        test = tuple(case for case in cases if assignment[case.case_id] == fold_number)
        train = tuple(case for case in cases if assignment[case.case_id] != fold_number)
        folds.append(Fold(index=fold_number + 1, train=train, test=test))
    return folds

