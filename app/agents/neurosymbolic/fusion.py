"""Integração (fusão) dos resultados dos agentes simbólico e Bayesiano.

Estratégia: **combinação linear de opiniões** (linear opinion pool). Para cada
hipótese ``h``:

    score(h) = (1 - w) * p(h) + w * q(h)

- ``p`` é a distribuição posterior do agente Bayesiano.
- ``q`` é a distribuição de **suporte simbólico**, derivada das regras ativadas:
  a massa 1 é dividida entre as hipóteses de estresse com evidência,
  proporcionalmente à soma das relevâncias das regras ativadas para cada uma
  (relevância padrão 1 por regra). Mais hipóteses ativadas diluem o suporte de
  cada uma, o que reflete a ambiguidade simbólica.
- ``w`` é o peso do componente simbólico (``FusionConfig.symbolic_weight``).
  Se nenhuma regra de estresse foi ativada (apenas a baseline H0), ``q`` concentra-se
  em H0, mas com peso reduzido ``w * baseline_factor``, porque H0 simbólica
  significa apenas ausência de evidências detectadas, e não confirma saúde.

Por que combinação linear e não produto: as regras e a rede leem os mesmos
atributos, então não são evidências independentes. Multiplicar as distribuições
(ou somar log-verossimilhanças) contaria a mesma informação duas vezes e ainda
permitiria que um dos agentes eliminasse uma hipótese. A média ponderada trata
cada agente como uma opinião sobre o mesmo caso, mantém a massa de
probabilidade de hipóteses sem suporte simbólico, preserva divergências e produz
sempre uma distribuição normalizada (soma 1), pois combina duas distribuições
com pesos convexos.

Os pesos padrão são julgamentos documentados, não valores ajustados ou
validados com dados reais (veja ``docs/agente_neurosimbolico.md``).
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Final, get_args

from app.agents.symbolic.rules import ALL_RULES
from app.models.agent import AgentResult, BayesianResult, HypothesisCode
from app.models.neurosymbolic import AgreementStatus, HypothesisScore

HYPOTHESES: Final[tuple[HypothesisCode, ...]] = get_args(HypothesisCode)

# Peso do componente simbólico. O Bayesiano recebe 1 - w = 0,7. A rede combina
# todos os atributos e foi estimada do dataset, enquanto cada regra é binária,
# usa um limiar único e vê só um atributo ou par de atributos; por isso o
# simbólico pesa menos. Ainda assim 0,3 é suficiente para que uma evidência
# explícita eleve de forma relevante uma hipótese que a rede considerou pouco
# provável, sem anulá-la ou deixar o simbólico decidir sozinho.
DEFAULT_SYMBOLIC_WEIGHT: Final = 0.3
# Fator aplicado ao peso simbólico quando só a baseline H0 foi ativada.
DEFAULT_BASELINE_FACTOR: Final = 0.5
# Margem para sinalizar pontuações próximas (apenas relatório; não altera notas).
DEFAULT_TIE_MARGIN: Final = 0.10

_KNOWN_RULE_IDS: Final = frozenset(rule.rule_id for rule in ALL_RULES)


@dataclass(frozen=True)
class FusionConfig:
    """Parâmetros configuráveis da fusão.

    Attributes:
        symbolic_weight: peso ``w`` do componente simbólico, em [0, 1].
        baseline_factor: fator em [0, 1] aplicado a ``w`` quando só H0 foi ativada.
        tie_margin: diferença máxima, em [0, 1], para considerar pontuações próximas.
        rule_relevance: relevância (> 0) por ``rule_id``; regras ausentes valem 1.
    """

    symbolic_weight: float = DEFAULT_SYMBOLIC_WEIGHT
    baseline_factor: float = DEFAULT_BASELINE_FACTOR
    tie_margin: float = DEFAULT_TIE_MARGIN
    rule_relevance: Mapping[str, float] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for name in ("symbolic_weight", "baseline_factor", "tie_margin"):
            value = getattr(self, name)
            if isinstance(value, bool) or not 0.0 <= value <= 1.0:
                raise ValueError(f"{name} deve estar entre 0 e 1; recebido: {value!r}")
        for rule_id, relevance in self.rule_relevance.items():
            if rule_id not in _KNOWN_RULE_IDS:
                raise ValueError(
                    f"rule_relevance contém regra desconhecida: {rule_id!r}; "
                    f"conhecidas: {sorted(_KNOWN_RULE_IDS)}"
                )
            if not relevance > 0:
                raise ValueError(
                    f"A relevância de {rule_id} deve ser maior que 0; "
                    f"recebido: {relevance!r}"
                )

    def relevance_of(self, rule_id: str) -> float:
        return self.rule_relevance.get(rule_id, 1.0)


@dataclass(frozen=True)
class FusionOutcome:
    """Resultado numérico da fusão, antes de montar o contrato de saída."""

    scores: dict[HypothesisCode, float]
    bayesian: dict[HypothesisCode, float]
    symbolic_support: dict[HypothesisCode, float]
    supporting_rules: dict[HypothesisCode, list[str]]
    symbolic_weight_applied: float
    baseline_only: bool


def compute_symbolic_support(
    symbolic: AgentResult, config: FusionConfig
) -> tuple[dict[HypothesisCode, float], dict[HypothesisCode, list[str]], float, bool]:
    """Converte o resultado simbólico em ``q`` e no peso efetivo do componente.

    Retorna ``(suporte, regras de suporte por hipótese, peso efetivo, só_baseline)``.
    """
    support: dict[HypothesisCode, float] = dict.fromkeys(HYPOTHESES, 0.0)
    rules: dict[HypothesisCode, list[str]] = {h: [] for h in HYPOTHESES}

    stress = [e for e in symbolic.evidences if e.hypothesis != "H0"]
    if stress:
        weights: dict[HypothesisCode, float] = dict.fromkeys(HYPOTHESES, 0.0)
        for evidence in stress:
            weights[evidence.hypothesis] += config.relevance_of(evidence.rule_id)
            rules[evidence.hypothesis].append(evidence.rule_id)
        total = sum(weights.values())
        for hypothesis in HYPOTHESES:
            support[hypothesis] = weights[hypothesis] / total
        return support, rules, config.symbolic_weight, False

    baseline = [e for e in symbolic.evidences if e.hypothesis == "H0"]
    if baseline:
        support["H0"] = 1.0
        rules["H0"] = [e.rule_id for e in baseline]
        return support, rules, config.symbolic_weight * config.baseline_factor, True

    # Sem nenhuma evidência simbólica: o componente simbólico não contribui.
    return support, rules, 0.0, False


def fuse(
    symbolic: AgentResult, bayesian: BayesianResult, config: FusionConfig
) -> FusionOutcome:
    """Combina linearmente a distribuição Bayesiana e o suporte simbólico."""
    p = {item.hypothesis: item.probability for item in bayesian.hypotheses}
    q, rules, weight, baseline_only = compute_symbolic_support(symbolic, config)

    raw = {h: (1.0 - weight) * p[h] + weight * q[h] for h in HYPOTHESES}
    total = sum(raw.values())  # ≈ 1; normalizado para absorver erro de ponto flutuante
    scores = {h: raw[h] / total for h in HYPOTHESES}
    return FusionOutcome(
        scores=scores,
        bayesian=p,
        symbolic_support=q,
        supporting_rules=rules,
        symbolic_weight_applied=weight,
        baseline_only=baseline_only,
    )


def rank(distribution: Mapping[HypothesisCode, float]) -> list[HypothesisCode]:
    """Ordem decrescente por valor; empates desfeitos pela ordem H0 a H4."""
    return sorted(distribution, key=lambda h: (-distribution[h], h))


def ranked_scores(
    outcome: FusionOutcome, ranking: list[HypothesisCode]
) -> list[HypothesisScore]:
    """Detalhe da fusão por hipótese, na ordem de ``ranking``."""
    return [
        HypothesisScore(
            hypothesis=hypothesis,
            score=outcome.scores[hypothesis],
            bayesian_probability=outcome.bayesian[hypothesis],
            symbolic_support=outcome.symbolic_support[hypothesis],
            supporting_rules=outcome.supporting_rules[hypothesis],
        )
        for hypothesis in ranking
    ]


def classify_agreement(
    symbolic: AgentResult, bayesian: BayesianResult
) -> AgreementStatus:
    """Compara a hipótese mais provável da rede com as hipóteses simbólicas.

    - ``agreement``: a rede e o simbólico apontam exatamente a mesma hipótese.
    - ``partial_agreement``: a mais provável da rede está entre as simbólicas, que
      indicam também outras.
    - ``divergence``: a mais provável da rede não está entre as simbólicas.
    """
    top = bayesian.most_likely_hypothesis
    symbolic_set = set(symbolic.hypotheses)
    if top not in symbolic_set:
        return "divergence"
    return "agreement" if symbolic_set == {top} else "partial_agreement"


def close_hypotheses(
    distribution: Mapping[HypothesisCode, float], margin: float
) -> list[HypothesisCode]:
    """Hipóteses cuja pontuação está a até ``margin`` da maior (inclui a maior)."""
    ordered = rank(distribution)
    best = distribution[ordered[0]]
    return [h for h in ordered if best - distribution[h] <= margin + 1e-12]


def build_explanation(
    outcome: FusionOutcome,
    symbolic: AgentResult,
    bayesian: BayesianResult,
    agreement: AgreementStatus,
    bayesian_close: list[HypothesisCode],
    final_close: list[HypothesisCode],
    final_top: HypothesisCode,
) -> str:
    """Explica objetivamente por que a hipótese final recebeu a maior pontuação."""
    w = outcome.symbolic_weight_applied
    bayes_top = bayesian.most_likely_hypothesis
    parts = [
        f"Hipótese final: {final_top} (pontuação {outcome.scores[final_top]:.3f}).",
        (
            f"Agente Bayesiano: {bayes_top} é a mais provável "
            f"({outcome.bayesian[bayes_top]:.3f})."
        ),
    ]

    if outcome.baseline_only:
        parts.append(
            "Agente simbólico: nenhuma regra de estresse foi ativada (H0 indica apenas "
            "ausência de evidências detectadas pelas regras; não confirma que a planta "
            "esteja saudável)."
        )
    elif symbolic.evidences:
        parts.append(
            "Agente simbólico: evidências para "
            + ", ".join(symbolic.hypotheses)
            + " (regras "
            + ", ".join(symbolic.triggered_rules)
            + ")."
        )
    else:
        parts.append("Agente simbólico: nenhuma evidência foi retornada.")

    if agreement == "agreement":
        parts.append("Os agentes concordam na hipótese mais provável.")
    elif agreement == "partial_agreement":
        parts.append(
            f"Concordância parcial: {bayes_top} está entre as hipóteses simbólicas, "
            "que indicam também outras."
        )
    else:
        parts.append(
            f"Divergência: {bayes_top}, a mais provável da rede, não está entre as "
            "hipóteses simbólicas; nenhuma das duas abordagens foi descartada."
        )

    parts.append(
        f"Composição de {final_top}: {1 - w:.2f} × {outcome.bayesian[final_top]:.3f} "
        f"(probabilidade Bayesiana) + {w:.2f} × "
        f"{outcome.symbolic_support[final_top]:.3f} (suporte simbólico) = "
        f"{outcome.scores[final_top]:.3f}."
    )

    if final_top != bayes_top:
        parts.append(
            f"A hipótese final difere da mais provável da rede ({bayes_top}) "
            "por causa do reforço simbólico."
        )
    if len(bayesian_close) > 1:
        parts.append(
            "As probabilidades Bayesianas eram próximas entre "
            + ", ".join(bayesian_close)
            + "."
        )
    if len(final_close) > 1:
        parts.append(
            "As pontuações finais são próximas entre "
            + ", ".join(final_close)
            + ": a decisão é ambígua."
        )
    parts.append(
        "Resultado experimental sobre dados sintéticos; não constitui diagnóstico "
        "agronômico."
    )
    return " ".join(parts)

