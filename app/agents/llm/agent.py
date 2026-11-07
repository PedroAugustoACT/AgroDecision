"""Agente LLM: compara um caso com protocolos sintéticos e justifica a conclusão.

Raciocina em linguagem natural, sem regras nem probabilidades, e por isso pode errar
comparações que os outros agentes fazem de forma exata. Sua conclusão é uma opinião
exibida ao lado das demais e não define a hipótese final. O que é verificável é
conferido: todo critério precisa ser avaliado, e a hipótese é derivada do critério
atendido, nunca declarada pelo modelo.
"""

import logging
from typing import Annotated, Final

from pydantic import BaseModel, ConfigDict, Field

from app.llm.client import OllamaClient
from app.llm.errors import LLMInvalidResponseError
from app.llm.fidelity import find_overclaims, find_unknown_numbers, known_numbers
from app.llm.prompts import CORRECTION_PROMPT
from app.llm.service import parse_output
from app.models.case import AgriculturalCase
from app.models.llm_agent import (
    LLMAgentResult,
    LLMHypothesisAssessment,
    Protocol,
    ProtocolCitation,
    ProtocolCriterion,
    ProtocolSet,
)

logger = logging.getLogger(__name__)

AGENT_NAME: Final = "llm"
AGENT_VERSION: Final = "1.0.0"
MAX_ATTEMPTS: Final = 2

DISCLAIMER: Final = (
    "Opinião de um modelo de linguagem baseada em protocolos sintéticos; não define a "
    "hipótese final e não constitui diagnóstico nem recomendação agronômica."
)

NO_STRESS_JUSTIFICATION: Final = (
    "Nenhum critério de estresse dos protocolos foi considerado atendido neste caso."
)

SYSTEM_PROMPT: Final = """\
Você compara um caso de cultivo de tomateiro com protocolos fictícios de um experimento \
acadêmico. Use somente os DADOS DO CASO e os CRITÉRIOS abaixo.

CRITÉRIOS:
{criteria}

Como responder:
1. Em evaluations, avalie todos os critérios acima, um item para cada, nessa ordem.
2. Em cada item, comparison vem primeiro: uma frase simples que compara o dado do caso \
com o critério. Atenção aos números: "abaixo de 30%" não vale para 30% ou mais, e \
"acima de 35 °C" não vale para 35 °C ou menos. Quando houver duas condições ligadas por \
"e", as duas precisam valer.
3. Depois, met é true somente se o caso atende ao critério, e false caso contrário.
4. Em main_criterion_id, informe o critério atendido mais evidente, ou null se nenhum \
foi atendido.

Proibido: dizer que algo foi confirmado, dar diagnóstico, recomendação ou orientação de \
manejo, e citar números que não estejam no caso ou nos critérios.
"""


class ModelEvaluation(BaseModel):
    """A comparação vem antes da conclusão, para o modelo comparar antes de decidir."""

    model_config = ConfigDict(extra="forbid", strict=True)

    criterion_id: str
    comparison: Annotated[str, Field(min_length=1)]
    met: bool


class ModelProtocolOutput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    evaluations: Annotated[list[ModelEvaluation], Field(min_length=1)]
    main_criterion_id: str | None


def format_criteria(protocols: ProtocolSet) -> str:
    """Critérios de estresse: H0 não é avaliada, é a ausência de todos eles."""
    return "\n".join(
        f"- {criterion.criterion_id} ({protocol.title}): {criterion.text}"
        for protocol in protocols.protocols
        if protocol.hypothesis != "H0"
        for criterion in protocol.criteria
    )


def format_case(case: AgriculturalCase) -> str:
    """Somente os atributos observados: nenhum rótulo chega ao modelo."""
    yes_no = {True: "sim", False: "não"}
    return (
        "DADOS DO CASO:\n"
        f"- Umidade do solo: {case.soil_moisture:g}%\n"
        f"- Temperatura: {case.temperature:g} °C\n"
        f"- Dias desde a última irrigação: {case.days_since_last_irrigation}\n"
        f"- Indicador nutricional: {case.nutritional_indicator}\n"
        f"- Insetos observados: {yes_no[case.insects_observed]}\n"
        f"- Manchas observadas: {yes_no[case.spots_observed]}"
    )


class LLMAgent:
    """Agente baseado em LLM. Criá-lo não contata o Ollama."""

    def __init__(self, client: OllamaClient, protocols: ProtocolSet) -> None:
        self._client = client
        self._protocols = protocols
        self._system_prompt = SYSTEM_PROMPT.format(criteria=format_criteria(protocols))
        self._criteria: dict[str, tuple[Protocol, ProtocolCriterion]] = {
            criterion.criterion_id: (protocol, criterion)
            for protocol in protocols.protocols
            for criterion in protocol.criteria
        }
        self._stress_ids = {
            criterion_id
            for criterion_id, (protocol, _) in self._criteria.items()
            if protocol.hypothesis != "H0"
        }
        self._no_stress_id = next(
            criterion_id
            for criterion_id, (protocol, _) in self._criteria.items()
            if protocol.hypothesis == "H0"
        )
        self._protocol_numbers = known_numbers(format_criteria(protocols))

    def analyze(self, case: AgriculturalCase) -> LLMAgentResult:
        """Avalia o caso contra os protocolos.

        Raises:
            TypeError: se ``case`` não for exatamente um ``AgriculturalCase``.
            app.llm.errors.LLMError: se o modelo falhar ou a resposta for rejeitada.
        """
        if type(case) is not AgriculturalCase:
            raise TypeError(
                "LLMAgent.analyze() espera um AgriculturalCase; recebido: "
                f"{type(case).__name__}. Para casos rotulados, use to_input_case()."
            )

        facts = format_case(case)
        prompt = facts
        for attempt in range(1, MAX_ATTEMPTS + 1):
            completion = self._client.chat(
                self._system_prompt, prompt, ModelProtocolOutput.model_json_schema()
            )
            output = parse_output(completion, ModelProtocolOutput)
            violations = self._find_violations(output, facts)
            if not violations:
                return self._build_result(case, output, attempt)
            logger.warning("Avaliação do agente LLM rejeitada: %s", "; ".join(violations))
            correction = CORRECTION_PROMPT.format(violations="; ".join(violations))
            prompt = f"{facts}\n\n{correction}"
        raise LLMInvalidResponseError

    def _find_violations(self, output: ModelProtocolOutput, facts: str) -> list[str]:
        violations = []
        evaluated = [item.criterion_id for item in output.evaluations]
        if sorted(evaluated) != sorted(self._stress_ids):
            violations.append(
                f"avalie exatamente os critérios {sorted(self._stress_ids)}"
            )

        known = known_numbers(facts) | self._protocol_numbers
        for item in output.evaluations:
            for token in find_unknown_numbers(item.comparison, known):
                violations.append(f"o número {token} não está no caso nem nos critérios")
            for term in find_overclaims(item.comparison):
                violations.append(f"a expressão '{term}' não é permitida")

        met = [item.criterion_id for item in output.evaluations if item.met]
        if met and output.main_criterion_id not in met:
            violations.append(f"main_criterion_id deve ser um destes: {met}")
        return violations

    def _assessment(self, criterion_id: str, justification: str) -> LLMHypothesisAssessment:
        protocol, criterion = self._criteria[criterion_id]
        return LLMHypothesisAssessment(
            hypothesis=protocol.hypothesis,
            justification=justification.strip(),
            citation=ProtocolCitation(
                protocol_id=protocol.protocol_id,
                protocol_title=protocol.title,
                criterion_id=criterion.criterion_id,
                criterion_text=criterion.text,
            ),
        )

    def _build_result(
        self, case: AgriculturalCase, output: ModelProtocolOutput, attempts: int
    ) -> LLMAgentResult:
        met = [item for item in output.evaluations if item.met]
        # O critério principal vem primeiro; a ordem dos demais é a dos protocolos.
        met.sort(key=lambda item: item.criterion_id != output.main_criterion_id)
        assessments = [
            self._assessment(item.criterion_id, item.comparison) for item in met
        ] or [self._assessment(self._no_stress_id, NO_STRESS_JUSTIFICATION)]
        return LLMAgentResult(
            agent_name=AGENT_NAME,
            agent_version=AGENT_VERSION,
            case_id=case.case_id,
            model=self._client.model,
            protocols_version=self._protocols.metadata.version,
            most_likely_hypothesis=assessments[0].hypothesis,
            assessments=assessments,
            attempts=attempts,
            disclaimer=DISCLAIMER,
        )
