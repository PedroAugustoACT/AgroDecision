"""Avaliação EXPLORATÓRIA do agente Bayesiano.

ATENÇÃO: a rede é avaliada sobre os MESMOS registros usados no treinamento, sem
divisão treino/teste. Os números abaixo descrevem o comportamento da rede sobre
o dataset sintético e NÃO são métricas de generalização. Uma avaliação
experimental com divisão independente fica para uma sprint específica.

Uso:
    python -m app.evaluation.bayesian_exploratory
"""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from app.agents.bayesian import BayesianAgent, train_network
from app.data.generator import DEFAULT_OUTPUT_PATH, load_dataset
from app.models.dataset import EXPECTED_CLASSES, LabeledCase

NOTICE = (
    "AVALIAÇÃO EXPLORATÓRIA: mesmos dados do treinamento, sem divisão "
    "treino/teste. Não são métricas de generalização; dados e rótulos são "
    "sintéticos."
)


@dataclass(frozen=True)
class ExploratoryReport:
    total_cases: int
    most_likely_counts: dict[str, int]
    mean_probabilities: dict[str, dict[str, float]]  # classe esperada -> H -> média
    confusion_matrix: dict[str, dict[str, int]]  # classe esperada -> predita -> n
    accuracy: float


def evaluate_on_training_data(
    cases: Sequence[LabeledCase], agent: BayesianAgent
) -> ExploratoryReport:
    """Executa o agente sobre os casos (sem enviar o rótulo) e resume o resultado."""
    most_likely = Counter[str]()
    confusion = {expected: Counter[str]() for expected in EXPECTED_CLASSES}
    sums = {
        expected: dict.fromkeys(EXPECTED_CLASSES, 0.0) for expected in EXPECTED_CLASSES
    }
    per_class = Counter[str]()
    correct = 0

    for labeled in cases:
        result = agent.analyze(labeled.to_input_case())  # sem expected_class
        predicted = result.most_likely_hypothesis
        most_likely[predicted] += 1
        confusion[labeled.expected_class][predicted] += 1
        per_class[labeled.expected_class] += 1
        correct += predicted == labeled.expected_class
        for item in result.hypotheses:
            sums[labeled.expected_class][item.hypothesis] += item.probability

    return ExploratoryReport(
        total_cases=len(cases),
        most_likely_counts={h: most_likely[h] for h in EXPECTED_CLASSES},
        mean_probabilities={
            expected: {
                h: sums[expected][h] / per_class[expected] if per_class[expected] else 0.0
                for h in EXPECTED_CLASSES
            }
            for expected in EXPECTED_CLASSES
        },
        confusion_matrix={
            expected: {h: confusion[expected][h] for h in EXPECTED_CLASSES}
            for expected in EXPECTED_CLASSES
        },
        accuracy=correct / len(cases) if cases else 0.0,
    )


def format_report(report: ExploratoryReport) -> str:
    header = "esperada \\ predita " + "".join(f"{h:>7}" for h in EXPECTED_CLASSES)
    lines = [
        NOTICE,
        "",
        f"Casos: {report.total_cases}",
        f"Acurácia exploratória (dados de treinamento): {report.accuracy:.3f}",
        "",
        "Hipótese mais provável (contagem):",
        "  " + "  ".join(f"{h}={n}" for h, n in report.most_likely_counts.items()),
        "",
        "Matriz de confusão exploratória:",
        header,
    ]
    for expected in EXPECTED_CLASSES:
        row = report.confusion_matrix[expected]
        lines.append(f"{expected:<18} " + "".join(f"{row[h]:>7}" for h in EXPECTED_CLASSES))
    lines += ["", "Probabilidade média por classe esperada:", header]
    for expected in EXPECTED_CLASSES:
        row = report.mean_probabilities[expected]
        lines.append(
            f"{expected:<18} " + "".join(f"{row[h]:>7.2f}" for h in EXPECTED_CLASSES)
        )
    return "\n".join(lines)


def main() -> int:
    dataset = load_dataset(DEFAULT_OUTPUT_PATH)
    agent = BayesianAgent(train_network(dataset.cases))
    print(format_report(evaluate_on_training_data(dataset.cases, agent)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

