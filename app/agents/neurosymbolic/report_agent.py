"""Agente neuro-simbólico de relatos: LLM, validação, regras e rede em cadeia.

1. Neural: o LLM transforma o relato em fatos estruturados.
2. Validação simbólica: ``app/llm/grounding.py`` descarta o que o texto não sustenta.
3. Inferência simbólica: as regras operam sobre os fatos em três valores (``partial.py``).
4. Inferência probabilística: a rede marginaliza o que não foi informado.
5. Integração: a mesma fusão de ``fusion.py``, sem nenhuma alteração.

O LLM não vê as regras nem escolhe hipóteses: fornece fatos, e o raciocínio é simbólico
e probabilístico. Com todos os fatos conhecidos, o resultado é idêntico ao de
``NeuroSymbolicAgent`` para o mesmo caso.
"""

import math
from collections.abc import Callable, Mapping
from typing import Any, Final
from uuid import uuid4

from app.agents.bayesian.agent import BayesianAgent
from app.agents.neurosymbolic.fusion import (
    FusionConfig,
    classify_agreement,
    fuse,
    rank,
)
from app.agents.neurosymbolic.partial import assess_rules, partial_symbolic_result
from app.agents.neurosymbolic.report_schemas import FactInference, ReportAnalysisResult
from app.llm.schemas import CaseExtractionResponse
from app.models.neurosymbolic import HypothesisScore

AGENT_NAME: Final = "neurosymbolic_report"
AGENT_VERSION: Final = "1.0.0"

DISCLAIMER: Final = (
    "Análise preliminar de um relato, experimental e baseada em dados sintéticos; não "
    "substitui a análise do caso confirmado e não constitui diagnóstico nem "
    "recomendação agronômica."
)

TIE_TOLERANCE: Final = 1e-9

Extractor = Callable[[str], CaseExtractionResponse]


def build_explanation(inference: Mapping[str, Any]) -> str:
    """Rastro legível da inferência, gerado sem o LLM."""
    fired = [a.rule_id for a in inference["assessments"] if a.status == "fired"]
    undetermined = [
        a.rule_id for a in inference["assessments"] if a.status == "undetermined"
    ]
    parts = [
        "Sem fatos suficientes para distinguir as hipóteses."
        if inference["tied"]
        else f"Hipótese mais pontuada: {inference['top']}."
    ]
    parts.append(
        f"Regras ativadas: {', '.join(fired)}."
        if fired
        else "Nenhuma regra pôde ser ativada com os fatos disponíveis."
    )
    if undetermined:
        parts.append(f"Regras indeterminadas: {', '.join(undetermined)}.")
    if inference["unknown"]:
        parts.append(
            "A rede Bayesiana considerou todas as possibilidades para os dados não "
            "informados."
        )
    return " ".join(parts)


class ReportNeuroSymbolicAgent:
    """Integra o LLM (fatos) com as regras e a rede (raciocínio)."""

    def __init__(
        self,
        extract: Extractor,
        bayesian_agent: BayesianAgent,
        config: FusionConfig | None = None,
    ) -> None:
        self._extract = extract
        self._bayesian_agent = bayesian_agent
        self._config = config or FusionConfig()

    def analyze(self, report: str) -> ReportAnalysisResult:
        """Analisa um relato.

        Raises:
            app.llm.errors.LLMError: se a extração falhar.
        """
        extraction = self._extract(report)
        inference = self.infer(
            extraction.extracted_data.model_dump(), f"RELATO-{uuid4().hex[:8].upper()}"
        )
        return ReportAnalysisResult(
            **inference.model_dump(),
            agent_name=AGENT_NAME,
            agent_version=AGENT_VERSION,
            extraction=extraction,
            disclaimer=DISCLAIMER,
        )

    def infer(self, facts: Mapping[str, Any], case_id: str) -> FactInference:
        """Raciocina sobre fatos já validados, sem nenhuma chamada ao LLM."""
        assessments = assess_rules(facts)
        symbolic = partial_symbolic_result(assessments, facts, case_id)
        bayesian = self._bayesian_agent.analyze_partial(facts, case_id)

        outcome = fuse(symbolic, bayesian, self._config)
        ranking = rank(outcome.scores)
        tied = math.isclose(
            outcome.scores[ranking[0]], outcome.scores[ranking[1]], abs_tol=TIE_TOLERANCE
        )

        unknown = [field for field, value in facts.items() if value is None]
        decisive = [
            field
            for field in unknown
            if any(field in item.missing_fields for item in assessments)
        ]
        return FactInference(
            case_id=case_id,
            most_likely_hypothesis=ranking[0],
            tied_top=tied,
            hypotheses=[
                HypothesisScore(
                    hypothesis=hypothesis,
                    score=outcome.scores[hypothesis],
                    bayesian_probability=outcome.bayesian[hypothesis],
                    symbolic_support=outcome.symbolic_support[hypothesis],
                    supporting_rules=outcome.supporting_rules[hypothesis],
                )
                for hypothesis in ranking
            ],
            rule_assessments=assessments,
            agreement=(
                classify_agreement(symbolic, bayesian) if symbolic.evidences else None
            ),
            unknown_fields=unknown,
            decisive_fields=decisive,
            complete=not unknown,
            observed_states=bayesian.observed_states,
            explanation=build_explanation(
                {
                    "top": ranking[0],
                    "tied": tied,
                    "assessments": assessments,
                    "unknown": unknown,
                }
            ),
        )
