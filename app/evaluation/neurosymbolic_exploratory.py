"""Avaliação EXPLORATÓRIA do agente neuro-simbólico.

ATENÇÃO: a rede Bayesiana é treinada e avaliada sobre os MESMOS 200 registros
sintéticos, sem divisão treino/teste. Os números descrevem o comportamento da
integração sobre o dataset sintético e NÃO são métricas de generalização. Os
pesos testados são uma análise de sensibilidade, não uma seleção de pesos
"otimizados" (isso exigiria dados independentes).

Uso:
    python -m app.evaluation.neurosymbolic_exploratory
"""

from collections import Counter
from collections.abc import Sequence

from app.agents.bayesian import BayesianAgent, train_network
from app.agents.neurosymbolic import FusionConfig, NeuroSymbolicAgent
from app.agents.symbolic import SymbolicAgent
from app.data.generator import DEFAULT_OUTPUT_PATH, load_dataset
from app.models.dataset import EXPECTED_CLASSES, LabeledCase

NOTICE = (
    "AVALIAÇÃO EXPLORATÓRIA: mesmos dados do treinamento da rede, sem divisão "
    "treino/teste. Não são métricas de generalização; dados e rótulos são sintéticos."
)

SENSITIVITY_WEIGHTS = (0.0, 0.15, 0.3, 0.5, 1.0)


def summarize(
    cases: Sequence[LabeledCase],
    symbolic_agent: SymbolicAgent,
    bayesian_agent: BayesianAgent,
    symbolic_weight: float,
) -> dict[str, object]:
    """Executa a integração (sem enviar o rótulo) e resume o comportamento."""
    agent = NeuroSymbolicAgent(
        symbolic_agent, bayesian_agent, FusionConfig(symbolic_weight=symbolic_weight)
    )
    top = Counter[str]()
    agreement = Counter[str]()
    correct = changed_vs_bayes = ambiguous = 0
    for labeled in cases:
        result = agent.analyze(labeled.to_input_case())  # sem expected_class
        top[result.most_likely_hypothesis] += 1
        agreement[result.agreement] += 1
        correct += result.most_likely_hypothesis == labeled.expected_class
        changed_vs_bayes += (
            result.most_likely_hypothesis != result.bayesian_result.most_likely_hypothesis
        )
        ambiguous += len(result.final_close_hypotheses) > 1
    return {
        "weight": symbolic_weight,
        "accuracy": correct / len(cases),
        "top": {h: top[h] for h in EXPECTED_CLASSES},
        "agreement": dict(agreement),
        "changed_vs_bayes": changed_vs_bayes,
        "ambiguous": ambiguous,
    }


def format_summary(rows: list[dict[str, object]], total: int) -> str:
    lines = [NOTICE, "", f"Casos: {total}", ""]
    lines.append("peso_simbólico  acurácia  mudou_vs_Bayes  ambíguos  H0/H1/H2/H3/H4")
    for row in rows:
        top = row["top"]
        assert isinstance(top, dict)
        lines.append(
            f"{row['weight']:<14}  {row['accuracy']:<8.3f}  "
            f"{row['changed_vs_bayes']:<14}  {row['ambiguous']:<8}  "
            + "/".join(str(top[h]) for h in EXPECTED_CLASSES)
        )
    lines += ["", f"Concordância entre os agentes: {rows[0]['agreement']}"]
    lines.append("(peso 0 = somente Bayesiano; peso 1 = somente simbólico, com baseline reduzida)")
    return "\n".join(lines)


def main() -> int:
    dataset = load_dataset(DEFAULT_OUTPUT_PATH)
    symbolic_agent = SymbolicAgent()
    bayesian_agent = BayesianAgent(train_network(dataset.cases))
    rows = [
        summarize(dataset.cases, symbolic_agent, bayesian_agent, weight)
        for weight in SENSITIVITY_WEIGHTS
    ]
    print(format_summary(rows, len(dataset.cases)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

