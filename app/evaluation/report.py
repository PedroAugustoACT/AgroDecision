"""Consolidação das métricas, gravação dos arquivos e relatórios da avaliação.

Todos os arquivos são determinísticos para a mesma semente e o mesmo dataset: não
há data/hora nem valores aleatórios não semeados nos resultados.
"""

import csv
import hashlib
import json
import platform
from collections.abc import Mapping, Sequence
from dataclasses import asdict
from importlib import metadata as importlib_metadata
from pathlib import Path
from typing import Any, Final

from app.agents.bayesian.agent import AGENT_VERSION as BAYESIAN_VERSION
from app.agents.neurosymbolic.agent import AGENT_VERSION as NEUROSYMBOLIC_VERSION
from app.agents.symbolic.agent import AGENT_VERSION as SYMBOLIC_VERSION
from app.evaluation import charts as chart_renderer
from app.evaluation.error_analysis import (
    AGENTS,
    ALL_CORRECT,
    analyze_errors,
    is_correct,
    ns_effect,
    predicted,
    top1_agree,
)
from app.evaluation.metrics import (
    LABELS,
    OVERALL_METRIC_NAMES,
    binary_metrics,
    classification_metrics,
    confusion_matrix,
    mcnemar_exact,
    mean_std,
    multilabel_counts,
    multilabel_overall,
    overall_metrics,
    paired_bootstrap_difference,
    per_class_metrics,
)
from app.evaluation.runner import EvaluatedCase, EvaluationRun
from app.evaluation.symbolic_top1 import DEFAULT_STRATEGY, REVERSE_RULE_ORDER
from app.models.dataset import TomatoDataset

NOTICE: Final = (
    "AVALIAÇÃO EXPERIMENTAL E EXPLORATÓRIA sobre dataset sintético. Os resultados "
    "descrevem o reconhecimento dos padrões do gerador e não demonstram desempenho "
    "em lavouras reais nem constituem diagnóstico agronômico."
)

AGENT_DISPLAY: Final[dict[str, str]] = {
    "symbolic_top1": "Simbólico (top-1)",
    "bayesian": "Bayesiano",
    "neurosymbolic": "Neuro-simbólico",
}

LIMITATIONS: Final[tuple[str, ...]] = (
    "O dataset é sintético: rótulos e atributos foram gerados em Python, sem validação agronômica.",
    "Os padrões de geração dos dados (distribuições, sobreposição entre classes, co-ocorrência) determinam os resultados.",
    "O agente Bayesiano é treinado com dados gerados pelo mesmo processo que produz os casos de avaliação; a validação cruzada não separa processos geradores diferentes.",
    "A avaliação não demonstra generalização para condições reais de cultivo.",
    "As regras simbólicas refletem hipóteses e limiares definidos previamente (artificiais), e leem os mesmos atributos que a rede Bayesiana.",
    "Com 200 casos (40 por classe, 8 por classe em cada fold), as estimativas têm grande incerteza; diferenças pequenas entre agentes não são conclusivas.",
    "As predições dos cinco folds não são avaliações independentes: os conjuntos de treino se sobrepõem em 75% dos casos, e média e desvio-padrão entre folds são apenas descritivos.",
    "A conversão do resultado simbólico para top-1 é uma convenção de desempate (a especificação não define prioridade entre regras) e descarta hipóteses.",
    "Os pesos do agente neuro-simbólico são os valores padrão da Sprint 5 (julgamento documentado, não ajustados nesta avaliação); outros pesos poderiam produzir resultados diferentes.",
)

STATISTICAL_NOTE: Final = (
    "Testes exploratórios. McNemar exato compara apenas a taxa de acerto (acurácia) "
    "em predições pareadas dos mesmos 200 casos; o bootstrap pareado descreve a "
    "incerteza da diferença de Macro F1 por reamostragem dos casos. Nenhum dos dois "
    "considera a variabilidade do treinamento por fold nem a dependência entre folds "
    "(treinos sobrepostos), e três comparações foram feitas (p ajustado por "
    "Bonferroni). Um p-valor pequeno ou um intervalo que exclui 0 seriam apenas "
    "indícios dentro do dataset sintético, nunca prova de superioridade geral."
)

CONFIDENCE_DEFINITION: Final = (
    "Confiança = probabilidade (Bayesiano) ou pontuação final (neuro-simbólico) "
    "atribuída à hipótese mais provável; margem = diferença entre a primeira e a "
    "segunda hipótese. Não são probabilidades calibradas."
)

COMPARISONS: Final[tuple[tuple[str, str], ...]] = (
    ("neurosymbolic", "bayesian"),
    ("neurosymbolic", "symbolic_top1"),
    ("bayesian", "symbolic_top1"),
)


# --- Construção do relatório estruturado -------------------------------------


def _round(value: Any) -> Any:
    if isinstance(value, float):
        return round(value, 6)
    if isinstance(value, dict):
        return {key: _round(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_round(item) for item in value]
    return value


def _by_fold(run: EvaluationRun) -> dict[int, list[EvaluatedCase]]:
    groups: dict[int, list[EvaluatedCase]] = {info.index: [] for info in run.folds}
    for item in run.cases:
        groups[item.fold].append(item)
    return groups


def _truth(cases: Sequence[EvaluatedCase]) -> list[str]:
    return [c.expected_class for c in cases]


def _summarize_over_folds(
    values_by_fold: Sequence[Mapping[str, float]], names: Sequence[str]
) -> dict[str, dict[str, float]]:
    summary: dict[str, dict[str, float]] = {}
    for name in names:
        mean, std = mean_std([values[name] for values in values_by_fold])
        summary[name] = {"fold_mean": mean, "fold_std": std}
    return summary


def _agent_report(
    run: EvaluationRun, groups: Mapping[int, Sequence[EvaluatedCase]], agent: str
) -> dict[str, Any]:
    y_true = _truth(run.cases)
    y_pred = [predicted(c, agent) for c in run.cases]
    matrix = confusion_matrix(y_true, y_pred)
    pooled = overall_metrics(matrix)

    fold_overall: list[dict[str, float]] = []
    fold_matrices: list[list[list[int]]] = []
    for fold in sorted(groups):
        fold_cases = groups[fold]
        fold_matrix = confusion_matrix(
            _truth(fold_cases), [predicted(c, agent) for c in fold_cases]
        )
        fold_matrices.append(fold_matrix)
        fold_overall.append(overall_metrics(fold_matrix))
    fold_summary = _summarize_over_folds(fold_overall, OVERALL_METRIC_NAMES)

    per_class = per_class_metrics(matrix)
    fold_per_class = [per_class_metrics(m) for m in fold_matrices]
    per_class_report: dict[str, Any] = {}
    for label in LABELS:
        f1_mean, f1_std = mean_std([item[label].f1 for item in fold_per_class])
        per_class_report[label] = {
            **asdict(per_class[label]),
            "f1_fold_mean": f1_mean,
            "f1_fold_std": f1_std,
        }

    report: dict[str, Any] = {
        "display_name": AGENT_DISPLAY[agent],
        "overall": {
            name: {"pooled": pooled[name], **fold_summary[name]}
            for name in OVERALL_METRIC_NAMES
        },
        "per_class": per_class_report,
        "confusion_matrix": matrix,
        "by_fold": [
            {"fold": fold, "n_cases": len(groups[fold]), **metrics}
            for fold, metrics in zip(sorted(groups), fold_overall)
        ],
    }
    if agent in ("bayesian", "neurosymbolic"):
        report["confidence"] = _confidence_summary(run.cases, agent)
    return report


def _confidence_summary(cases: Sequence[EvaluatedCase], agent: str) -> dict[str, float]:
    def parts(item: EvaluatedCase) -> tuple[float, float, dict[str, float]]:
        p = item.prediction.bayesian if agent == "bayesian" else item.prediction.neurosymbolic
        return p.confidence, p.margin, p.distribution

    confidences = [parts(c)[0] for c in cases]
    correct = [parts(c)[0] for c in cases if is_correct(c, agent)]
    wrong = [parts(c)[0] for c in cases if not is_correct(c, agent)]
    expected = [parts(c)[2][c.expected_class] for c in cases]
    return {
        "mean_confidence": sum(confidences) / len(confidences),
        "mean_confidence_when_correct": sum(correct) / len(correct) if correct else 0.0,
        "mean_confidence_when_wrong": sum(wrong) / len(wrong) if wrong else 0.0,
        "mean_margin": sum(parts(c)[1] for c in cases) / len(cases),
        "mean_probability_of_expected_class": sum(expected) / len(expected),
    }


def _symbolic_multilabel(
    run: EvaluationRun, groups: Mapping[int, Sequence[EvaluatedCase]]
) -> dict[str, Any]:
    def sets(cases: Sequence[EvaluatedCase]) -> list[tuple[str, ...]]:
        return [c.prediction.symbolic.hypotheses for c in cases]

    counts = multilabel_counts(_truth(run.cases), sets(run.cases))
    per_hypothesis = {
        label: {**asdict(counts[label]), **binary_metrics(counts[label])}
        for label in LABELS
    }
    pooled = multilabel_overall(_truth(run.cases), sets(run.cases))
    fold_values = [
        multilabel_overall(_truth(groups[fold]), sets(groups[fold]))
        for fold in sorted(groups)
    ]
    summary = _summarize_over_folds(fold_values, list(pooled))
    return {
        "description": (
            "Cada hipótese é uma classe binária independente: VP = esperada "
            "identificada; FP = não esperada identificada; FN = esperada não "
            "identificada; VN = não esperada não identificada."
        ),
        "per_hypothesis": per_hypothesis,
        "overall": {
            name: {"pooled": pooled[name], **summary[name]} for name in pooled
        },
    }


def _top1_sensitivity(run: EvaluationRun, multilabel_overall_pooled: Mapping[str, float]) -> dict[str, Any]:
    y_true = _truth(run.cases)
    primary = [c.prediction.symbolic.top1 for c in run.cases]
    reverse = [c.prediction.symbolic.top1_reverse for c in run.cases]
    multiple = [c for c in run.cases if len(c.prediction.symbolic.hypotheses) > 1]
    return {
        "primary_strategy": DEFAULT_STRATEGY,
        "primary_strategy_description": (
            "primeira regra de estresse ativada na ordem de ALL_RULES "
            "(H1 > H2 > H3 > H4); H0 se só a baseline foi ativada. É um critério "
            "de desempate, não uma prioridade definida pela especificação."
        ),
        "rule_order": classification_metrics(y_true, primary),
        REVERSE_RULE_ORDER: classification_metrics(y_true, reverse),
        "expected_accuracy_uniform_tie": multilabel_overall_pooled[
            "expected_accuracy_uniform_tie"
        ],
        "hit_rate_expected_in_set": multilabel_overall_pooled["hit_rate"],
        "cases_with_multiple_hypotheses": len(multiple),
        "note": (
            "A diferença entre as estratégias mostra quanto o top-1 simbólico "
            "depende da convenção de desempate adotada."
        ),
    }


def _statistical_tests(run: EvaluationRun, bootstrap_resamples: int) -> dict[str, Any]:
    y_true = _truth(run.cases)
    predictions = {a: [predicted(c, a) for c in run.cases] for a in AGENTS}
    correct = {a: [is_correct(c, a) for c in run.cases] for a in AGENTS}
    bootstrap = paired_bootstrap_difference(
        y_true,
        predictions,
        COMPARISONS,
        lambda t, p: classification_metrics(t, p)["macro_f1"],
        bootstrap_resamples,
        seed=run.seed,
    )
    comparisons = []
    for a, b in COMPARISONS:
        mc = mcnemar_exact(correct[a], correct[b])
        comparisons.append(
            {
                "agent_a": a,
                "agent_b": b,
                "mcnemar_only_a_correct": mc["only_a_correct"],
                "mcnemar_only_b_correct": mc["only_b_correct"],
                "mcnemar_discordant": mc["discordant"],
                "mcnemar_p_value": mc["p_value"],
                "mcnemar_p_value_bonferroni": min(1.0, mc["p_value"] * len(COMPARISONS)),
                "macro_f1_difference_a_minus_b": bootstrap[(a, b)]["observed_difference"],
                "macro_f1_difference_ci95_low": bootstrap[(a, b)]["ci95_low"],
                "macro_f1_difference_ci95_high": bootstrap[(a, b)]["ci95_high"],
            }
        )
    return {
        "note": STATISTICAL_NOTE,
        "bootstrap_resamples": bootstrap_resamples,
        "bootstrap_seed": run.seed,
        "comparisons": comparisons,
    }


def build_report(
    run: EvaluationRun,
    dataset: TomatoDataset,
    data_path: Path,
    bootstrap_resamples: int = 2000,
) -> dict[str, Any]:
    """Monta o relatório estruturado completo (JSON-serializável)."""
    groups = _by_fold(run)
    agents = {agent: _agent_report(run, groups, agent) for agent in AGENTS}
    multilabel = _symbolic_multilabel(run, groups)
    pooled_multilabel = {k: v["pooled"] for k, v in multilabel["overall"].items()}
    config = run.fusion_config

    report: dict[str, Any] = {
        "notice": NOTICE,
        "metadata": {
            "evaluation": "validacao_cruzada_estratificada",
            "seed": run.seed,
            "n_splits": run.n_splits,
            "n_cases": len(run.cases),
            "class_order": list(LABELS),
            "primary_metric": "macro_f1",
            "std_definition": "desvio-padrão amostral (n-1) entre os folds; descritivo",
            "zero_division": "0",
            "confidence_definition": CONFIDENCE_DEFINITION,
            "dataset": {
                "file": data_path.name,
                "sha256": hashlib.sha256(data_path.read_bytes()).hexdigest(),
                **dataset.metadata.model_dump(),
            },
            "agent_versions": {
                "symbolic": SYMBOLIC_VERSION,
                "bayesian": BAYESIAN_VERSION,
                "neurosymbolic": NEUROSYMBOLIC_VERSION,
            },
            "neurosymbolic_config": {
                "symbolic_weight": config.symbolic_weight,
                "baseline_factor": config.baseline_factor,
                "tie_margin": config.tie_margin,
                "rule_relevance": dict(config.rule_relevance),
                "origin": "valores padrão da Sprint 5; não ajustados com dados de avaliação",
            },
            "symbolic_top1_strategy": DEFAULT_STRATEGY,
            "environment": {
                "python": platform.python_version(),
                "pgmpy": importlib_metadata.version("pgmpy"),
            },
        },
        "folds": [
            {
                "fold": info.index,
                "n_train": len(info.train_ids),
                "n_test": len(info.test_ids),
                "train_class_counts": info.train_class_counts,
                "test_class_counts": info.test_class_counts,
            }
            for info in run.folds
        ],
        "agents": agents,
        "symbolic_multilabel": multilabel,
        "symbolic_top1_sensitivity": _top1_sensitivity(run, pooled_multilabel),
        "statistical_tests": _statistical_tests(run, bootstrap_resamples),
        "error_analysis": analyze_errors(run.cases),
        "limitations": list(LIMITATIONS),
    }
    return _round(report)


# --- Linhas tabulares ---------------------------------------------------------


def build_records(run: EvaluationRun) -> list[dict[str, Any]]:
    """Uma linha por caso avaliado, rastreável pelo ``case_id``."""
    rows: list[dict[str, Any]] = []
    for item in run.cases:
        p = item.prediction
        sym, bay, ns = p.symbolic, p.bayesian, p.neurosymbolic
        row: dict[str, Any] = {
            "case_id": item.case_id,
            "fold": item.fold,
            "expected_class": item.expected_class,
            "symbolic_hypotheses": "|".join(sym.hypotheses),
            "symbolic_rules": "|".join(sym.triggered_rules),
            "symbolic_n_hypotheses": len(sym.hypotheses),
            "symbolic_expected_in_set": item.expected_class in sym.hypotheses,
            "symbolic_top1": sym.top1,
            "symbolic_top1_correct": is_correct(item, "symbolic_top1"),
            "symbolic_top1_reverse": sym.top1_reverse,
            "bayesian_top": bay.top,
            "bayesian_correct": is_correct(item, "bayesian"),
            "bayesian_confidence": bay.confidence,
            "bayesian_margin": bay.margin,
        }
        for label in LABELS:
            row[f"bayesian_p_{label}"] = bay.distribution[label]
        row["bayesian_p_expected"] = bay.distribution[item.expected_class]
        row.update(
            {
                "neurosymbolic_top": ns.top,
                "neurosymbolic_correct": is_correct(item, "neurosymbolic"),
                "neurosymbolic_confidence": ns.confidence,
                "neurosymbolic_margin": ns.margin,
            }
        )
        for label in LABELS:
            row[f"neurosymbolic_score_{label}"] = ns.distribution[label]
        row.update(
            {
                "neurosymbolic_score_expected": ns.distribution[item.expected_class],
                "neurosymbolic_agreement": ns.agreement,
                "neurosymbolic_symbolic_weight": ns.symbolic_weight_applied,
                "neurosymbolic_final_close": "|".join(ns.final_close_hypotheses),
                "top1_all_agree": top1_agree(item),
                "ns_effect": ns_effect(item),
            }
        )
        rows.append({k: _round(v) for k, v in row.items()})
    return rows


# --- Gravação -----------------------------------------------------------------


def _write_csv(path: Path, header: Sequence[str], rows: Sequence[Sequence[Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(header)
        for row in rows:
            writer.writerow([_cell(value) for value in row])


def _cell(value: Any) -> Any:
    if isinstance(value, bool):
        return "true" if value else "false"
    return value


def _write_dict_csv(path: Path, rows: Sequence[Mapping[str, Any]], header: Sequence[str] | None = None) -> None:
    columns = list(header) if header is not None else (list(rows[0]) if rows else [])
    _write_csv(path, columns, [[row[c] for c in columns] for row in rows])


def _write_json(path: Path, data: Any) -> None:
    path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def write_outputs(
    run: EvaluationRun,
    report: Mapping[str, Any],
    output_dir: Path,
    charts: bool = True,
) -> list[Path]:
    """Grava todos os arquivos de resultados em ``output_dir`` e devolve os caminhos."""
    output_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []

    def target(name: str) -> Path:
        path = output_dir / name
        written.append(path)
        return path

    records = build_records(run)
    _write_dict_csv(target("predictions.csv"), records)
    _write_dict_csv(
        target("errors.csv"),
        [r for r in records if r["ns_effect"] != ALL_CORRECT],
        list(records[0]),
    )
    _write_dict_csv(
        target("disagreements.csv"),
        [r for r in records if not r["top1_all_agree"]],
        list(records[0]),
    )
    _write_csv(
        target("folds.csv"),
        ["fold", "case_id", "expected_class"],
        [[r["fold"], r["case_id"], r["expected_class"]] for r in records],
    )

    agents = report["agents"]
    _write_csv(
        target("metrics_overall.csv"),
        ["agent", "metric", "pooled", "fold_mean", "fold_std"],
        [
            [agent, name, m["pooled"], m["fold_mean"], m["fold_std"]]
            for agent in AGENTS
            for name, m in agents[agent]["overall"].items()
        ],
    )
    _write_csv(
        target("metrics_per_class.csv"),
        ["agent", "class", "precision", "recall", "f1", "support", "f1_fold_mean", "f1_fold_std"],
        [
            [agent, label, m["precision"], m["recall"], m["f1"], m["support"],
             m["f1_fold_mean"], m["f1_fold_std"]]
            for agent in AGENTS
            for label, m in agents[agent]["per_class"].items()
        ],
    )
    _write_csv(
        target("metrics_by_fold.csv"),
        ["agent", "fold", "n_cases", *OVERALL_METRIC_NAMES],
        [
            [agent, row["fold"], row["n_cases"], *[row[n] for n in OVERALL_METRIC_NAMES]]
            for agent in AGENTS
            for row in agents[agent]["by_fold"]
        ],
    )
    for agent in AGENTS:
        matrix = agents[agent]["confusion_matrix"]
        _write_csv(
            target(f"confusion_matrix_{agent}.csv"),
            ["true\\predicted", *LABELS],
            [[label, *matrix[i]] for i, label in enumerate(LABELS)],
        )
    _write_csv(
        target("confusion_pairs.csv"),
        ["agent", "true", "predicted", "count"],
        [
            [agent, pair["true"], pair["predicted"], pair["count"]]
            for agent in AGENTS
            for pair in report["error_analysis"]["confusion_pairs"][agent]
        ],
    )
    multilabel = report["symbolic_multilabel"]
    _write_csv(
        target("symbolic_multilabel_per_hypothesis.csv"),
        ["hypothesis", "tp", "fp", "fn", "tn", "precision", "recall", "f1", "specificity"],
        [
            [label, m["tp"], m["fp"], m["fn"], m["tn"], m["precision"], m["recall"],
             m["f1"], m["specificity"]]
            for label, m in multilabel["per_hypothesis"].items()
        ],
    )
    _write_csv(
        target("symbolic_multilabel_overall.csv"),
        ["metric", "pooled", "fold_mean", "fold_std"],
        [
            [name, m["pooled"], m["fold_mean"], m["fold_std"]]
            for name, m in multilabel["overall"].items()
        ],
    )
    _write_dict_csv(
        target("statistical_tests.csv"), report["statistical_tests"]["comparisons"]
    )
    _write_json(target("error_analysis.json"), report["error_analysis"])
    _write_json(target("report.json"), report)
    target("relatorio.md").write_text(
        render_markdown(report), encoding="utf-8", newline="\n"
    )

    if charts:
        names = [AGENT_DISPLAY[a] for a in AGENTS]
        subtitle = "5-fold estratificado, dados sintéticos; barras de erro = desvio-padrão entre folds"
        target("macro_f1_comparison.svg").write_text(
            chart_renderer.grouped_bar_chart(
                "Macro F1 por agente",
                ["Macro F1"],
                {n: [agents[a]["overall"]["macro_f1"]["pooled"]] for a, n in zip(AGENTS, names)},
                errors={n: [agents[a]["overall"]["macro_f1"]["fold_std"]] for a, n in zip(AGENTS, names)},
                subtitle=subtitle,
                y_label="Macro F1",
            ),
            encoding="utf-8",
            newline="\n",
        )
        metric_labels = ["Acurácia", "Prec. macro", "Rev. macro", "F1 macro", "Acur. balanc."]
        target("general_metrics_comparison.svg").write_text(
            chart_renderer.grouped_bar_chart(
                "Métricas gerais por agente",
                metric_labels,
                {n: [agents[a]["overall"][m]["pooled"] for m in OVERALL_METRIC_NAMES]
                 for a, n in zip(AGENTS, names)},
                errors={n: [agents[a]["overall"][m]["fold_std"] for m in OVERALL_METRIC_NAMES]
                        for a, n in zip(AGENTS, names)},
                subtitle=subtitle,
                y_label="valor da métrica",
            ),
            encoding="utf-8",
            newline="\n",
        )
        target("confusion_matrices.svg").write_text(
            chart_renderer.confusion_matrices_chart(
                "Matrizes de confusão (predições fora da amostra, 200 casos)",
                {AGENT_DISPLAY[a]: agents[a]["confusion_matrix"] for a in AGENTS},
                list(LABELS),
                subtitle="Dataset sintético; o simbólico usa a conversão top-1 'rule_order'",
            ),
            encoding="utf-8",
            newline="\n",
        )
    return written


# --- Apresentação -------------------------------------------------------------


def _md_table(header: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    lines += ["| " + " | ".join(str(cell) for cell in row) + " |" for row in rows]
    return "\n".join(lines)


def _f(value: float) -> str:
    return f"{value:.3f}"


def _pm(metric: Mapping[str, float]) -> str:
    return f"{metric['fold_mean']:.3f} ± {metric['fold_std']:.3f}"


def _matrix_md(matrix: Sequence[Sequence[int]]) -> str:
    return _md_table(
        ["real \\ predita", *LABELS],
        [[f"**{label}**", *row] for label, row in zip(LABELS, matrix)],
    )


def render_markdown(report: Mapping[str, Any]) -> str:
    """Relatório legível em Markdown, gerado a partir do relatório estruturado."""
    agents = report["agents"]
    meta = report["metadata"]
    out: list[str] = ["# Relatório da avaliação experimental (gerado automaticamente)", ""]
    out += [f"> {report['notice']}", ""]
    out += [
        f"- Casos: {meta['n_cases']}; folds: {meta['n_splits']}; semente: {meta['seed']}",
        f"- Dataset: `{meta['dataset']['file']}` (sha256 `{meta['dataset']['sha256'][:16]}…`)",
        f"- Neuro-simbólico: peso simbólico {meta['neurosymbolic_config']['symbolic_weight']}, "
        f"fator da baseline {meta['neurosymbolic_config']['baseline_factor']} "
        f"({meta['neurosymbolic_config']['origin']})",
        f"- Simbólico top-1: estratégia `{meta['symbolic_top1_strategy']}`",
        f"- {meta['confidence_definition']}",
        "",
    ]

    out += ["## Métricas gerais", "", "Valor agregado (200 predições fora da amostra) e média ± desvio-padrão entre os 5 folds.", ""]
    rows = []
    for name in OVERALL_METRIC_NAMES:
        rows.append(
            [name]
            + [f"{_f(agents[a]['overall'][name]['pooled'])} ({_pm(agents[a]['overall'][name])})" for a in AGENTS]
        )
    out += [_md_table(["Métrica", *[AGENT_DISPLAY[a] for a in AGENTS]], rows), ""]

    out += ["## Métricas por classe", ""]
    for agent in AGENTS:
        out += [f"### {AGENT_DISPLAY[agent]}", ""]
        out += [
            _md_table(
                ["Classe", "Precisão", "Revocação", "F1", "Casos", "F1 por fold"],
                [
                    [label, _f(m["precision"]), _f(m["recall"]), _f(m["f1"]), m["support"],
                     f"{m['f1_fold_mean']:.3f} ± {m['f1_fold_std']:.3f}"]
                    for label, m in agents[agent]["per_class"].items()
                ],
            ),
            "",
        ]

    out += ["## Matrizes de confusão (linhas = real, colunas = predita)", ""]
    for agent in AGENTS:
        out += [f"### {AGENT_DISPLAY[agent]}", "", _matrix_md(agents[agent]["confusion_matrix"]), ""]

    ml = report["symbolic_multilabel"]
    out += ["## Agente simbólico: avaliação multirrótulo", "", ml["description"], ""]
    out += [
        _md_table(
            ["Hipótese", "VP", "FP", "FN", "VN", "Precisão", "Revocação", "F1"],
            [
                [label, m["tp"], m["fp"], m["fn"], m["tn"], _f(m["precision"]), _f(m["recall"]), _f(m["f1"])]
                for label, m in ml["per_hypothesis"].items()
            ],
        ),
        "",
        _md_table(
            ["Métrica agregada", "Agregado", "Média ± desvio entre folds"],
            [[name, _f(m["pooled"]), _pm(m)] for name, m in ml["overall"].items()],
        ),
        "",
    ]
    sens = report["symbolic_top1_sensitivity"]
    out += [
        "### Sensibilidade da conversão top-1",
        "",
        _md_table(
            ["Conversão", "Acurácia", "Macro F1"],
            [
                ["rule_order (principal)", _f(sens["rule_order"]["accuracy"]), _f(sens["rule_order"]["macro_f1"])],
                ["reverse_rule_order", _f(sens[REVERSE_RULE_ORDER]["accuracy"]), _f(sens[REVERSE_RULE_ORDER]["macro_f1"])],
                ["desempate uniforme (acurácia esperada)", _f(sens["expected_accuracy_uniform_tie"]), "—"],
            ],
        ),
        "",
        sens["note"],
        "",
    ]

    err = report["error_analysis"]
    out += ["## Análise de erros", ""]
    out += [
        _md_table(
            ["Agente", "Casos errados"],
            [[AGENT_DISPLAY[a], err["misclassified_counts"][a]] for a in AGENTS],
        ),
        "",
        "Pares de classes com maior confusão (real → predita, contagem):",
        "",
    ]
    for agent in AGENTS:
        pairs = err["confusion_pairs"][agent][:5]
        out.append(
            f"- {AGENT_DISPLAY[agent]}: "
            + (", ".join(f"{p['true']}→{p['predicted']} ({p['count']})" for p in pairs) or "sem erros")
        )
    dis = err["top1_disagreement"]
    out += [
        "",
        f"Divergência entre os três top-1: {dis['disagree']} casos (os três concordam em {dis['all_three_agree']}).",
        "",
    ]
    effect = err["neurosymbolic_effect"]
    out += [
        _md_table(
            ["Efeito do neuro-simbólico", "Casos"],
            [[name, count] for name, count in effect["counts"].items()],
        ),
        "",
    ]

    out += ["## Comparação estatística exploratória", "", report["statistical_tests"]["note"], ""]
    out += [
        _md_table(
            ["A", "B", "Só A acerta", "Só B acerta", "p (McNemar)", "p (Bonferroni)", "Δ Macro F1 (A−B)", "IC95% bootstrap"],
            [
                [
                    AGENT_DISPLAY[c["agent_a"]], AGENT_DISPLAY[c["agent_b"]],
                    c["mcnemar_only_a_correct"], c["mcnemar_only_b_correct"],
                    _f(c["mcnemar_p_value"]), _f(c["mcnemar_p_value_bonferroni"]),
                    f"{c['macro_f1_difference_a_minus_b']:+.3f}",
                    f"[{c['macro_f1_difference_ci95_low']:+.3f}; {c['macro_f1_difference_ci95_high']:+.3f}]",
                ]
                for c in report["statistical_tests"]["comparisons"]
            ],
        ),
        "",
    ]
    out += ["## Limitações", ""] + [f"- {item}" for item in report["limitations"]] + [""]
    return "\n".join(out)


def format_summary(report: Mapping[str, Any]) -> str:
    """Resumo para o terminal."""
    agents = report["agents"]
    meta = report["metadata"]
    lines = [
        NOTICE,
        "",
        f"Casos: {meta['n_cases']} | folds: {meta['n_splits']} | semente: {meta['seed']}",
        "Métrica principal: Macro F1. Valores: agregado das predições fora da amostra"
        " (média ± desvio entre folds).",
        "",
        f"{'Métrica':<20}" + "".join(f"{AGENT_DISPLAY[a]:<30}" for a in AGENTS),
    ]
    for name in OVERALL_METRIC_NAMES:
        lines.append(
            f"{name:<20}"
            + "".join(
                f"{agents[a]['overall'][name]['pooled']:.3f} ({_pm(agents[a]['overall'][name])})".ljust(30)
                for a in AGENTS
            )
        )
    lines += ["", "F1 por classe (precisão/revocação/F1, casos):"]
    for agent in AGENTS:
        lines.append(f"  {AGENT_DISPLAY[agent]}")
        for label, m in agents[agent]["per_class"].items():
            lines.append(
                f"    {label}: P={m['precision']:.3f} R={m['recall']:.3f} "
                f"F1={m['f1']:.3f} n={m['support']}"
            )
    lines += ["", "Matrizes de confusão (linhas = real, colunas = predita; H0..H4):"]
    for agent in AGENTS:
        lines.append(f"  {AGENT_DISPLAY[agent]}")
        for label, row in zip(LABELS, agents[agent]["confusion_matrix"]):
            lines.append(f"    {label}  " + " ".join(f"{v:>3}" for v in row))
    ml = report["symbolic_multilabel"]["overall"]
    lines += [
        "",
        "Simbólico multirrótulo (agregado): "
        f"micro-F1={ml['micro_f1']['pooled']:.3f} macro-F1={ml['macro_f1']['pooled']:.3f} "
        f"hit-rate={ml['hit_rate']['pooled']:.3f} "
        f"subset-acc={ml['subset_accuracy']['pooled']:.3f} "
        f"tamanho-médio={ml['mean_set_size']['pooled']:.2f}",
    ]
    effect = report["error_analysis"]["neurosymbolic_effect"]["counts"]
    lines += ["", "Efeito do neuro-simbólico (casos): " + ", ".join(f"{k}={v}" for k, v in effect.items())]
    lines.append(
        "Divergência top-1 entre os três agentes: "
        f"{report['error_analysis']['top1_disagreement']['disagree']} casos"
    )
    lines += ["", "Comparações exploratórias (McNemar exato / bootstrap de Macro F1):"]
    for c in report["statistical_tests"]["comparisons"]:
        lines.append(
            f"  {AGENT_DISPLAY[c['agent_a']]} vs {AGENT_DISPLAY[c['agent_b']]}: "
            f"p={c['mcnemar_p_value']:.3f} (Bonferroni {c['mcnemar_p_value_bonferroni']:.3f}), "
            f"dif.MacroF1={c['macro_f1_difference_a_minus_b']:+.3f} "
            f"IC95%[{c['macro_f1_difference_ci95_low']:+.3f}; {c['macro_f1_difference_ci95_high']:+.3f}]"
        )
    lines += ["", "Limitações: dataset sintético; treino e avaliação vêm do mesmo gerador; sem prova de superioridade."]
    return "\n".join(lines)
