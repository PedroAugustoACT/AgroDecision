"""Coordenador geral: orquestra os agentes e consolida seus resultados.

O coordenador integra, mas não calcula: regras, inferência e fusão continuam nos
respectivos agentes. Não depende do FastAPI, portanto pode ser usado por testes ou
por outras interfaces.
"""

import logging
from collections.abc import Callable
from typing import Final

from app.agents.bayesian.agent import AGENT_NAME as BAYESIAN_AGENT_NAME
from app.agents.bayesian.agent import BayesianAgent
from app.agents.llm.agent import AGENT_NAME as LLM_AGENT_NAME
from app.agents.llm.agent import LLMAgent
from app.agents.neurosymbolic.agent import AGENT_NAME as NEUROSYMBOLIC_AGENT_NAME
from app.agents.neurosymbolic.agent import NeuroSymbolicAgent
from app.agents.neurosymbolic.report_agent import AGENT_NAME as REPORT_AGENT_NAME
from app.agents.neurosymbolic.report_agent import ReportNeuroSymbolicAgent
from app.agents.neurosymbolic.report_schemas import ReportAnalysisResult
from app.agents.symbolic.agent import AGENT_NAME as SYMBOLIC_AGENT_NAME
from app.agents.symbolic.agent import SymbolicAgent
from app.llm.errors import LLMDisabledError, LLMError
from app.models.agent import AgentResult, BayesianResult
from app.models.analysis import (
    AgriculturalAnalysisResponse,
    AnalysisTraceability,
    TrainingProvenance,
)
from app.models.case import AgriculturalCase
from app.models.llm_agent import LLMAgentResult
from app.models.neurosymbolic import NeuroSymbolicResult

logger = logging.getLogger(__name__)

COORDINATOR_VERSION: Final = "1.0.0"

DISCLAIMER: Final = (
    "Resultado experimental baseado em dataset sintético; não constitui diagnóstico "
    "nem recomendação agronômica."
)


class AgentExecutionError(Exception):
    """Um agente falhou durante a análise de um caso.

    A mensagem é segura para o cliente; a causa técnica fica em ``__cause__`` e no
    log do servidor.
    """

    def __init__(self, agent_name: str) -> None:
        super().__init__(f"Falha na execução do agente {agent_name}.")
        self.agent_name = agent_name


class AnalysisCoordinator:
    """Executa os agentes sobre um ``AgriculturalCase`` e consolida os resultados.

    Recebe os agentes já construídos (veja ``factory.build_coordinator``) e não
    treina nem lê arquivos. Não guarda estado entre análises, e os agentes
    recebidos também não: a mesma instância atende chamadas concorrentes.

    Os agentes que usam LLM são opcionais e têm rotas próprias: ``analyze`` nunca os
    executa, portanto a análise consolidada não depende do Ollama.
    """

    def __init__(
        self,
        symbolic_agent: SymbolicAgent,
        bayesian_agent: BayesianAgent,
        neurosymbolic_agent: NeuroSymbolicAgent,
        training: TrainingProvenance,
        llm_agent: LLMAgent | None = None,
        report_agent: ReportNeuroSymbolicAgent | None = None,
    ) -> None:
        self._symbolic_agent = symbolic_agent
        self._bayesian_agent = bayesian_agent
        self._neurosymbolic_agent = neurosymbolic_agent
        self._llm_agent = llm_agent
        self._report_agent = report_agent
        self._traceability = AnalysisTraceability(
            coordinator_version=COORDINATOR_VERSION, bayesian_training=training
        )

    def analyze(self, case: AgriculturalCase) -> AgriculturalAnalysisResponse:
        """Executa a análise completa e consolida os três resultados.

        O agente neuro-simbólico já executa os outros dois e preserva os resultados
        originais; reutilizá-los faz com que cada agente rode uma única vez.

        Raises:
            TypeError: se ``case`` não for exatamente um ``AgriculturalCase``.
            AgentExecutionError: se algum agente falhar.
        """
        integrated = self.analyze_neurosymbolic(case)
        return AgriculturalAnalysisResponse(
            case_id=case.case_id,
            crop=case.crop,
            symbolic_result=integrated.symbolic_result,
            bayesian_result=integrated.bayesian_result,
            neurosymbolic_result=integrated,
            final_hypothesis=integrated.most_likely_hypothesis,
            agreement=integrated.agreement,
            traceability=self._traceability,
            disclaimer=DISCLAIMER,
        )

    def analyze_symbolic(self, case: AgriculturalCase) -> AgentResult:
        """Executa somente o agente simbólico (mesmas exceções de ``analyze``)."""
        return self._execute(SYMBOLIC_AGENT_NAME, self._symbolic_agent.analyze, case)

    def analyze_bayesian(self, case: AgriculturalCase) -> BayesianResult:
        """Executa somente o agente Bayesiano (mesmas exceções de ``analyze``)."""
        return self._execute(BAYESIAN_AGENT_NAME, self._bayesian_agent.analyze, case)

    def analyze_neurosymbolic(self, case: AgriculturalCase) -> NeuroSymbolicResult:
        """Executa a análise híbrida (mesmas exceções de ``analyze``)."""
        return self._execute(
            NEUROSYMBOLIC_AGENT_NAME, self._neurosymbolic_agent.analyze, case
        )

    def analyze_llm(self, case: AgriculturalCase) -> LLMAgentResult:
        """Executa o agente LLM sobre o caso.

        Raises:
            app.llm.errors.LLMError: se o LLM estiver desativado ou falhar.
            AgentExecutionError: em qualquer outra falha.
        """
        if self._llm_agent is None:
            raise LLMDisabledError
        return self._execute(LLM_AGENT_NAME, self._llm_agent.analyze, case)

    def analyze_report(self, report: str) -> ReportAnalysisResult:
        """Executa a análise neuro-simbólica de um relato.

        Raises:
            app.llm.errors.LLMError: se o LLM estiver desativado ou falhar.
            AgentExecutionError: em qualquer outra falha.
        """
        if self._report_agent is None:
            raise LLMDisabledError
        try:
            return self._report_agent.analyze(report)
        except LLMError:
            raise
        except Exception as error:
            logger.exception("Falha do agente %s.", REPORT_AGENT_NAME)
            raise AgentExecutionError(REPORT_AGENT_NAME) from error

    @staticmethod
    def _execute[ResultT](
        agent_name: str,
        analyze: Callable[[AgriculturalCase], ResultT],
        case: AgriculturalCase,
    ) -> ResultT:
        # Entrada incompatível é erro de quem chama, não falha do agente.
        if type(case) is not AgriculturalCase:
            raise TypeError(
                "AnalysisCoordinator espera um AgriculturalCase; recebido: "
                f"{type(case).__name__}. Para casos rotulados, use to_input_case()."
            )
        try:
            return analyze(case)
        except LLMError:
            # Falha prevista do LLM: o cliente recebe o código específico.
            raise
        except Exception as error:
            logger.exception(
                "Falha do agente %s ao analisar o caso %r.", agent_name, case.case_id
            )
            raise AgentExecutionError(agent_name) from error
