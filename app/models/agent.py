"""Contratos de saída dos agentes (evidências e resultado)."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, model_validator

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

