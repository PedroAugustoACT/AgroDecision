"""Contratos de saída dos agentes (evidências e resultado)."""

from typing import Annotated, Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, model_validator

HypothesisCode = Literal["H0", "H1", "H2", "H3", "H4"]

ObservedValue = int | float | str | bool


class Evidence(BaseModel):
    """Evidência produzida pela ativação de uma regra."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    rule_id: str
    hypothesis: HypothesisCode
    description: str
    observed_values: dict[str, ObservedValue]


class AgentResult(BaseModel):
    """Resultado da análise de um caso por um agente.

    Não contém probabilidades nem níveis de confiança. ``triggered_rules`` e
    ``hypotheses`` são derivados de ``evidences`` e verificados na construção.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    agent_name: str
    agent_version: str
    case_id: str
    triggered_rules: list[str]
    hypotheses: list[HypothesisCode]
    evidences: list[Evidence]
    summary: str

    @model_validator(mode="after")
    def check_traceability(self) -> "AgentResult":
        """Garante que regras e hipóteses correspondem às evidências."""
        evidence_rules = [evidence.rule_id for evidence in self.evidences]
        if self.triggered_rules != evidence_rules:
            raise ValueError(
                "triggered_rules deve listar, na mesma ordem, as regras das "
                f"evidências: {evidence_rules}; recebido: {self.triggered_rules}"
            )

        evidence_hypotheses = {evidence.hypothesis for evidence in self.evidences}
        if set(self.hypotheses) != evidence_hypotheses or len(self.hypotheses) != len(
            evidence_hypotheses
        ):
            raise ValueError(
                "hypotheses deve conter, sem repetição, as hipóteses das "
                f"evidências: {sorted(evidence_hypotheses)}; "
                f"recebido: {self.hypotheses}"
            )

        if "H0" in self.hypotheses and len(self.hypotheses) > 1:
            raise ValueError("H0 (baseline) não pode coexistir com outras hipóteses")
        return self



class HypothesisProbability(BaseModel):
    """Probabilidade posterior de uma hipótese, obtida por inferência."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    hypothesis: HypothesisCode
    probability: Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]


class BayesianResult(BaseModel):
    """Resultado do agente Bayesiano para um caso.

    Contém a distribuição posterior das cinco hipóteses, ordenada de forma
    decrescente (empates desfeitos pela ordem H0 a H4). As probabilidades vêm
    exclusivamente da inferência na rede treinada com dados sintéticos; não são
    estimativas agronômicas reais. ``observed_states`` registra os estados
    discretos fornecidos à rede como evidência.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    agent_name: str
    agent_version: str
    case_id: str
    hypotheses: list[HypothesisProbability]
    most_likely_hypothesis: HypothesisCode
    observed_states: dict[str, str]

    @model_validator(mode="after")
    def check_distribution(self) -> "BayesianResult":
        """Garante as cinco hipóteses, soma ≈ 1 e ordenação decrescente."""
        codes = [item.hypothesis for item in self.hypotheses]
        if sorted(codes) != sorted(get_args(HypothesisCode)):
            raise ValueError(
                f"hypotheses deve conter H0 a H4 exatamente uma vez; recebido: {codes}"
            )

        total = sum(item.probability for item in self.hypotheses)
        if abs(total - 1.0) > 1e-6:
            raise ValueError(f"as probabilidades devem somar 1; soma = {total}")

        probabilities = [item.probability for item in self.hypotheses]
        if probabilities != sorted(probabilities, reverse=True):
            raise ValueError("hypotheses deve estar em ordem decrescente de probabilidade")

        if self.most_likely_hypothesis != codes[0]:
            raise ValueError(
                "most_likely_hypothesis deve ser a primeira hipótese da lista "
                f"({codes[0]}); recebido: {self.most_likely_hypothesis}"
            )
        return self
