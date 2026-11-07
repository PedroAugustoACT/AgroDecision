"""Operações de extração e explicação sobre o LLM local.

O serviço não conhece o coordenador nem os agentes: a extração só prepara dados
para revisão e a explicação só descreve resultados já calculados.
"""

import logging

from pydantic import BaseModel, ValidationError

from app.llm.client import ChatCompletion, OllamaClient
from app.llm.config import OllamaSettings
from app.llm.errors import LLMError, LLMInvalidResponseError
from app.llm.fidelity import find_violations
from app.llm.grounding import ground_extraction
from app.llm.prompts import (
    CORRECTION_PROMPT,
    EXPLANATION_SYSTEM_PROMPT,
    EXTRACTION_SYSTEM_PROMPT,
    FIXED_LIMITATIONS,
    build_explanation_facts,
    build_extraction_prompt,
    final_differs_note,
)
from app.llm.schemas import (
    CaseExplanationResponse,
    CaseExtractionResponse,
    ExplanationMetadata,
    LLMStatusResponse,
    ModelExplanationOutput,
    ModelExtractionOutput,
)
from app.models.analysis import AgriculturalAnalysisResponse

logger = logging.getLogger(__name__)

# Uma nova tentativa com o motivo da rejeição; depois disso, a falha é informada.
MAX_EXPLANATION_ATTEMPTS = 2


def parse_output[T: BaseModel](completion: ChatCompletion, model: type[T]) -> T:
    """Valida a saída do modelo; nenhum campo é ajustado ou completado."""
    try:
        return model.model_validate_json(completion.content)
    except ValidationError as error:
        logger.warning("Saída do LLM fora do schema: %s", error)
        raise LLMInvalidResponseError from error


class LLMService:
    def __init__(self, client: OllamaClient) -> None:
        self._client = client

    @property
    def client(self) -> OllamaClient:
        return self._client

    def close(self) -> None:
        self._client.close()

    def status(self) -> LLMStatusResponse:
        """Informa se o Ollama e o modelo estão disponíveis, sem carregar o modelo."""
        try:
            availability = self._client.check_model()
        except LLMError:
            return LLMStatusResponse(status="unavailable", model=self._client.model)
        return LLMStatusResponse(status=availability, model=self._client.model)

    def extract(self, report: str) -> CaseExtractionResponse:
        """Extrai do relato os campos sustentados pelo texto, para revisão do usuário.

        Raises:
            LLMError: se o modelo falhar ou a resposta estiver fora do schema.
        """
        completion = self._client.chat(
            EXTRACTION_SYSTEM_PROMPT,
            build_extraction_prompt(report),
            ModelExtractionOutput.model_json_schema(),
        )
        output = parse_output(completion, ModelExtractionOutput)
        return ground_extraction(output, report, self._client.model)

    def explain(
        self, analysis: AgriculturalAnalysisResponse
    ) -> CaseExplanationResponse:
        """Descreve em texto uma análise já concluída, sem alterá-la.

        Raises:
            LLMError: se o modelo falhar ou o texto contrariar os resultados.
        """
        facts = f"FATOS:\n{build_explanation_facts(analysis)}"
        prompt = facts
        for attempt in range(1, MAX_EXPLANATION_ATTEMPTS + 1):
            completion = self._client.chat(
                EXPLANATION_SYSTEM_PROMPT,
                prompt,
                ModelExplanationOutput.model_json_schema(),
            )
            output = parse_output(completion, ModelExplanationOutput)
            violations = find_violations(output, analysis)
            if not violations:
                return self._build_explanation(analysis, output, completion, attempt)
            logger.warning("Explicação rejeitada: %s", "; ".join(violations))
            correction = CORRECTION_PROMPT.format(violations="; ".join(violations))
            prompt = f"{facts}\n\n{correction}"
        raise LLMInvalidResponseError

    def _build_explanation(
        self,
        analysis: AgriculturalAnalysisResponse,
        output: ModelExplanationOutput,
        completion: ChatCompletion,
        attempts: int,
    ) -> CaseExplanationResponse:
        # Fatos que não podem faltar não dependem do modelo.
        paragraphs = [
            output.final_result,
            output.evidence,
            output.probabilities,
            output.agent_relationship,
            final_differs_note(analysis),
            FIXED_LIMITATIONS,
        ]
        return CaseExplanationResponse(
            case_id=analysis.case_id,
            explanation="\n\n".join(item.strip() for item in paragraphs if item),
            model=self._client.model,
            metadata=ExplanationMetadata(
                attempts=attempts,
                duration_ms=completion.duration_ms,
                prompt_tokens=completion.prompt_tokens,
                completion_tokens=completion.completion_tokens,
            ),
        )


def build_llm_service() -> LLMService | None:
    """Monta o serviço sem contatar o Ollama; ``None`` se estiver desativado."""
    settings = OllamaSettings()
    return LLMService(OllamaClient(settings)) if settings.enabled else None
