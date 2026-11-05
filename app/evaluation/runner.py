"""Execução da avaliação experimental (validação cruzada estratificada).

Uso, a partir da raiz do projeto::

    python -m app.evaluation.runner

Fluxo:

1. Carrega o dataset sintético (200 casos).
2. Divide em folds estratificados (semente fixa).
3. Em cada fold, treina um agente Bayesiano **somente** com os casos de treino.
4. Executa os três agentes sobre exatamente os mesmos casos de avaliação do fold.
5. Só depois, junta as predições ao ``expected_class`` (etapa de avaliação).
6. Calcula métricas, grava arquivos e imprime o resumo.

Prevenção de vazamento: a função de inferência (``predict_fold``) recebe apenas
``AgriculturalCase`` (sem rótulo) para os casos de avaliação, e os registros de
predição (``CasePrediction``) não têm campo de rótulo. Os agentes ainda rejeitam
``LabeledCase``. O rótulo só é lido em ``evaluate_predictions``.

A rede Bayesiana nunca é treinada com o dataset completo. Os parâmetros do agente
neuro-simbólico são os valores padrão de ``FusionConfig``, definidos na Sprint 5
(com justificativa documentada) e **não são ajustados** com nenhum resultado de
avaliação.
"""

import argparse
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from pgmpy.models import DiscreteBayesianNetwork

from app.agents.bayesian import BayesianAgent, train_network
from app.agents.neurosymbolic import FusionConfig, NeuroSymbolicAgent
from app.agents.symbolic import SymbolicAgent
from app.data.generator import DEFAULT_OUTPUT_PATH, load_dataset
from app.evaluation.cross_validation import (
    DEFAULT_N_SPLITS,
    DEFAULT_SEED,
    Fold,
    stratified_folds,
)
from app.evaluation.symbolic_top1 import (
    DEFAULT_STRATEGY,
    REVERSE_RULE_ORDER,
    symbolic_top1,
)
from app.models.case import AgriculturalCase
from app.models.dataset import LabeledCase

DEFAULT_EVALUATION_DIR: Final = (
    Path(__file__).resolve().parents[2] / "data" / "evaluation"
)
DEFAULT_BOOTSTRAP_RESAMPLES: Final = 2000

TrainFunction = Callable[[Sequence[LabeledCase]], DiscreteBayesianNetwork]


# --- Predições (sem rótulo) ---------------------------------------------------


@dataclass(frozen=True)
class SymbolicPrediction:
    hypotheses: tuple[str, ...]
    triggered_rules: tuple[str, ...]
    top1: str
    top1_reverse: str


@dataclass(frozen=True)
class BayesianPrediction:
    top: str
    distribution: dict[str, float]  # H0..H4 -> probabilidade
    confidence: float  # probabilidade da hipótese mais provável
    margin: float  # diferença entre a primeira e a segunda


@dataclass(frozen=True)
class NeuroSymbolicPrediction:
    top: str
    distribution: dict[str, float]  # H0..H4 -> pontuação final
    confidence: float  # pontuação da hipótese final
    margin: float
    agreement: str
    symbolic_hypotheses: tuple[str, ...]
    bayesian_top: str
    symbolic_weight_applied: float
    final_close_hypotheses: tuple[str, ...]


@dataclass(frozen=True)
class CasePrediction:
    """Predições dos três agentes para um caso. Não contém o rótulo esperado."""

    fold: int
    case_id: str
    symbolic: SymbolicPrediction
    bayesian: BayesianPrediction
    neurosymbolic: NeuroSymbolicPrediction


@dataclass(frozen=True)
class EvaluatedCase:
    """Predição já associada ao rótulo (somente na etapa de avaliação)."""

    expected_class: str
    prediction: CasePrediction

    @property
    def case_id(self) -> str:
        return self.prediction.case_id

    @property
    def fold(self) -> int:
        return self.prediction.fold


@dataclass(frozen=True)
class FoldInfo:
    index: int
    train_ids: tuple[str, ...]
    test_ids: tuple[str, ...]
    train_class_counts: dict[str, int]
    test_class_counts: dict[str, int]


@dataclass(frozen=True)
class EvaluationRun:
    seed: int
    n_splits: int
    fusion_config: FusionConfig
    folds: tuple[FoldInfo, ...]
    cases: tuple[EvaluatedCase, ...]  # ordenados por case_id


# --- Inferência ---------------------------------------------------------------


def _margin(values: Sequence[float]) -> float:
    ordered = sorted(values, reverse=True)
    return ordered[0] - ordered[1]


def predict_fold(
    fold_index: int,
    train_cases: Sequence[LabeledCase],
    test_inputs: Sequence[AgriculturalCase],
    fusion_config: FusionConfig | None = None,
    train_fn: TrainFunction = train_network,
) -> list[CasePrediction]:
    """Treina o agente Bayesiano com ``train_cases`` e prevê ``test_inputs``.

    ``test_inputs`` são ``AgriculturalCase`` (sem ``expected_class``). Cada fold
    recebe uma rede nova, treinada somente com seus casos de treino.

    Raises:
        RuntimeError: se o resultado do agente neuro-simbólico não for idêntico
            aos resultados dos agentes simbólico e Bayesiano executados
            isoladamente sobre o mesmo caso (a comparação seria inválida).
    """
    symbolic_agent = SymbolicAgent()
    bayesian_agent = BayesianAgent(train_fn(train_cases))
    neurosymbolic_agent = NeuroSymbolicAgent(
        symbolic_agent, bayesian_agent, fusion_config
    )

    predictions: list[CasePrediction] = []
    for case in test_inputs:
        symbolic = symbolic_agent.analyze(case)
        bayesian = bayesian_agent.analyze(case)
        hybrid = neurosymbolic_agent.analyze(case)

        if hybrid.symbolic_result != symbolic or hybrid.bayesian_result != bayesian:
            raise RuntimeError(
                f"{case.case_id}: o agente neuro-simbólico não reproduziu os "
                "resultados dos agentes individuais."
            )

        predictions.append(
            CasePrediction(
                fold=fold_index,
                case_id=case.case_id,
                symbolic=SymbolicPrediction(
                    hypotheses=tuple(symbolic.hypotheses),
                    triggered_rules=tuple(symbolic.triggered_rules),
                    top1=symbolic_top1(symbolic, DEFAULT_STRATEGY),
                    top1_reverse=symbolic_top1(symbolic, REVERSE_RULE_ORDER),
                ),
                bayesian=BayesianPrediction(
                    top=bayesian.most_likely_hypothesis,
                    distribution={
                        item.hypothesis: item.probability
                        for item in sorted(
                            bayesian.hypotheses, key=lambda i: i.hypothesis
                        )
                    },
                    confidence=bayesian.hypotheses[0].probability,
                    margin=_margin([i.probability for i in bayesian.hypotheses]),
                ),
                neurosymbolic=NeuroSymbolicPrediction(
                    top=hybrid.most_likely_hypothesis,
                    distribution={
                        item.hypothesis: item.score
                        for item in sorted(
                            hybrid.hypotheses, key=lambda i: i.hypothesis
                        )
                    },
                    confidence=hybrid.hypotheses[0].score,
                    margin=_margin([i.score for i in hybrid.hypotheses]),
                    agreement=hybrid.agreement,
                    symbolic_hypotheses=tuple(symbolic.hypotheses),
                    bayesian_top=bayesian.most_likely_hypothesis,
                    symbolic_weight_applied=hybrid.symbolic_weight_applied,
                    final_close_hypotheses=tuple(hybrid.final_close_hypotheses),
                ),
            )
        )
    return predictions


# --- Avaliação ----------------------------------------------------------------


def evaluate_predictions(
    predictions: Sequence[CasePrediction], cases: Sequence[LabeledCase]
) -> list[EvaluatedCase]:
    """Associa cada predição ao ``expected_class`` (etapa pós-inferência)."""
    expected = {case.case_id: case.expected_class for case in cases}
    return [EvaluatedCase(expected[p.case_id], p) for p in predictions]


def run_cross_validation(
    cases: Sequence[LabeledCase],
    seed: int = DEFAULT_SEED,
    n_splits: int = DEFAULT_N_SPLITS,
    fusion_config: FusionConfig | None = None,
    train_fn: TrainFunction = train_network,
    folds: Sequence[Fold] | None = None,
) -> EvaluationRun:
    """Executa a validação cruzada estratificada completa.

    ``train_fn`` permite inspecionar (ou substituir, nos testes) o treinamento do
    agente Bayesiano. ``folds`` permite fornecer uma partição já calculada.
    """
    config = fusion_config or FusionConfig()
    partition = list(folds) if folds is not None else stratified_folds(cases, n_splits, seed)

    all_predictions: list[CasePrediction] = []
    infos: list[FoldInfo] = []
    for fold in partition:
        inputs = [case.to_input_case() for case in fold.test]  # remove expected_class
        all_predictions.extend(
            predict_fold(fold.index, fold.train, inputs, config, train_fn)
        )
        infos.append(
            FoldInfo(
                index=fold.index,
                train_ids=tuple(case.case_id for case in fold.train),
                test_ids=tuple(case.case_id for case in fold.test),
                train_class_counts=fold.class_counts("train"),
                test_class_counts=fold.class_counts("test"),
            )
        )

    evaluated = sorted(
        evaluate_predictions(all_predictions, cases), key=lambda item: item.case_id
    )
    return EvaluationRun(
        seed=seed,
        n_splits=len(partition),
        fusion_config=config,
        folds=tuple(infos),
        cases=tuple(evaluated),
    )


# --- Linha de comando ---------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    # Importação tardia: report importa este módulo (tipos), evitando ciclo.
    from app.evaluation.report import (
        build_report,
        format_summary,
        write_outputs,
    )

    parser = argparse.ArgumentParser(
        prog="python -m app.evaluation.runner",
        description=(
            "Avaliação experimental exploratória dos agentes simbólico, Bayesiano e "
            "neuro-simbólico com validação cruzada estratificada."
        ),
    )
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--folds", type=int, default=DEFAULT_N_SPLITS)
    parser.add_argument("--data", type=Path, default=DEFAULT_OUTPUT_PATH)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_EVALUATION_DIR)
    parser.add_argument(
        "--bootstrap-resamples", type=int, default=DEFAULT_BOOTSTRAP_RESAMPLES
    )
    parser.add_argument(
        "--no-charts", action="store_true", help="não gera os gráficos SVG"
    )
    args = parser.parse_args(argv)

    dataset = load_dataset(args.data)
    run = run_cross_validation(dataset.cases, seed=args.seed, n_splits=args.folds)
    report = build_report(
        run,
        dataset,
        args.data,
        bootstrap_resamples=args.bootstrap_resamples,
    )
    written = write_outputs(run, report, args.output_dir, charts=not args.no_charts)

    print(format_summary(report))
    print("\nArquivos gerados:")
    for path in written:
        print(f"  {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

