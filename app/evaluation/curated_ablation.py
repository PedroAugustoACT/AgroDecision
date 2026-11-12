"""Ablação sobre a base de casos curados: o que muda quando cada agente é removido.

ATENÇÃO: casos, relatos e protocolos são sintéticos. Um acerto significa concordar
com a leitura dos protocolos (o gabarito), não com uma realidade agronômica.

Mesmas configurações e mesmo critério de voto de ``app/evaluation/ablation.py``, com
três diferenças:

- os relatos são os textos escritos à mão em ``data/curated_cases.json``, e não
  frases geradas a partir do caso;
- há casos com dados faltantes: o agente LLM de protocolos recebe um
  ``AgriculturalCase`` completo e não se aplica a eles (``n/a``);
- o gabarito pode aceitar mais de uma hipótese; um top-1 entre elas é acerto.

A rede é treinada com os 200 casos de ``tomato_cases.json``, que não incluem os
casos curados. Cada chamada ao LLM é feita uma vez por caso; as configurações são
derivadas dessas respostas.

Uso:
    python -m app.evaluation.curated_ablation
"""

import json
import logging
import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any, Final

from app.agents.bayesian import BayesianAgent, train_network
from app.agents.llm import LLMAgent, load_protocols
from app.agents.neurosymbolic import FusionConfig
from app.agents.neurosymbolic.report_agent import ReportNeuroSymbolicAgent
from app.data.generator import DEFAULT_OUTPUT_PATH, load_dataset
from app.evaluation.ablation import FAILURE, majority_vote, rules_top1
from app.evaluation.curated_cases import load_curated_cases
from app.evaluation.metrics import mcnemar_exact
from app.llm.errors import LLMError
from app.models.case import AgriculturalCase
from app.models.curated import CuratedCase

OUTPUT_PATH: Final = (
    Path(__file__).resolve().parents[2] / "data" / "curated_evaluation" / "ablation.json"
)

NOT_APPLICABLE: Final = "n/a"
REFERENCE: Final = "completo"

CONFIGURATIONS: Final = (
    "completo",
    "sem_llm_extracao",
    "sem_simbolico",
    "sem_bayesiano",
    "sem_neurosimbolico",
    "sem_agente_llm",
    "agente_llm_isolado",
)

Facts = dict[str, Any]
Extractor = Callable[[str], Facts]
LLMOpinion = Callable[[AgriculturalCase], str]


def _no_extraction(report: str) -> Any:
    raise AssertionError("as configurações recebem os fatos já extraídos")


def complete_case(case: CuratedCase) -> AgriculturalCase | None:
    if case.missing_fields:
        return None
    return AgriculturalCase(case_id=case.case_id, crop="tomateiro", **case.facts.model_dump())


def run_llm_steps(
    case: CuratedCase, extract: Extractor, llm_opinion: LLMOpinion
) -> tuple[Facts | None, str]:
    """As duas etapas caras: extração do relato e opinião do agente LLM."""
    try:
        extracted: Facts | None = extract(case.report)
    except LLMError:
        extracted = None

    complete = complete_case(case)
    if complete is None:
        llm_top = NOT_APPLICABLE
    else:
        try:
            llm_top = llm_opinion(complete)
        except LLMError:
            llm_top = FAILURE
    return extracted, llm_top


def configurations(
    case: CuratedCase,
    extracted: Facts | None,
    llm_top: str,
    bayesian: BayesianAgent,
) -> dict[str, str]:
    """Resposta top-1 de cada configuração, a partir das etapas já executadas."""
    full = ReportNeuroSymbolicAgent(_no_extraction, bayesian)
    no_rules = ReportNeuroSymbolicAgent(
        _no_extraction, bayesian, FusionConfig(symbolic_weight=0.0)
    )
    structured = case.facts.model_dump()

    if extracted is None:
        completo = sem_simbolico = sem_bayesiano = FAILURE
    else:
        completo = full.infer(extracted, case.case_id).most_likely_hypothesis
        sem_simbolico = no_rules.infer(extracted, case.case_id).most_likely_hypothesis
        sem_bayesiano = rules_top1(extracted, case.case_id)

    votes = {"simbolico": sem_bayesiano, "bayesiano": sem_simbolico}
    if llm_top != NOT_APPLICABLE:
        votes["llm"] = llm_top

    return {
        "completo": completo,
        # O usuário preenche o formulário; o que não sabe continua em branco.
        "sem_llm_extracao": full.infer(structured, case.case_id).most_likely_hypothesis,
        "sem_simbolico": sem_simbolico,
        "sem_bayesiano": sem_bayesiano,
        "sem_neurosimbolico": majority_vote(votes),
        # O agente LLM de protocolos não define a hipótese final.
        "sem_agente_llm": completo,
        "agente_llm_isolado": llm_top,
    }


def summarize(items: Sequence[Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
    """Acertos por configuração e comparação pareada com o sistema completo.

    Cada configuração é comparada com o completo nos casos em que ela se aplica.
    """
    summary: dict[str, dict[str, Any]] = {}
    for name in CONFIGURATIONS:
        applicable = [i for i in items if i["answers"][name] != NOT_APPLICABLE]
        correct = [i["correct"][name] for i in applicable]
        reference = [i["correct"][REFERENCE] for i in applicable]
        by_category: dict[str, list[int]] = {}
        for item in applicable:
            hits = by_category.setdefault(item["category"], [0, 0])
            hits[0] += item["correct"][name]
            hits[1] += 1
        test = mcnemar_exact(reference, correct)
        summary[name] = {
            "correct": sum(correct),
            "evaluated": len(applicable),
            "accuracy": round(sum(correct) / len(applicable), 4),
            "by_category": {k: f"{v[0]}/{v[1]}" for k, v in by_category.items()},
            "failures": sum(i["answers"][name] == FAILURE for i in applicable),
            "changed_predictions": [
                i["case_id"]
                for i in applicable
                if i["answers"][name] != i["answers"][REFERENCE]
            ],
            "only_reference_correct": test["only_a_correct"],
            "only_candidate_correct": test["only_b_correct"],
            "mcnemar_p": round(test["p_value"], 4),
        }
    return summary


def evaluate(
    cases: Sequence[CuratedCase],
    bayesian: BayesianAgent,
    extract: Extractor,
    llm_opinion: LLMOpinion,
) -> dict[str, Any]:
    items = []
    for case in cases:
        started = time.perf_counter()
        extracted, llm_top = run_llm_steps(case, extract, llm_opinion)
        answers = configurations(case, extracted, llm_top, bayesian)
        accepted = set(case.gabarito.accepted_hypotheses)
        structured = case.facts.model_dump()
        items.append(
            {
                "case_id": case.case_id,
                "category": case.category,
                "accepted": sorted(accepted),
                "seconds": round(time.perf_counter() - started, 1),
                "answers": answers,
                "correct": {
                    name: answer in accepted
                    for name, answer in answers.items()
                    if answer != NOT_APPLICABLE
                },
                "facts_correct": (
                    None
                    if extracted is None
                    else sum(extracted[f] == structured[f] for f in structured)
                ),
            }
        )
        print(f"{case.case_id}: {answers[REFERENCE]}", flush=True)
    return {"summary": summarize(items), "items": items}


def print_table(summary: Mapping[str, Mapping[str, Any]]) -> None:
    print("| Configuração | Acertos | Fáceis | Ambíguos | Faltantes | Alteradas | p |")
    print("|---|---|---|---|---|---|---|")
    for name, row in summary.items():
        cats = row["by_category"]
        print(
            f"| {name} | {row['correct']}/{row['evaluated']} | "
            f"{cats.get('facil', '-')} | {cats.get('ambiguo', '-')} | "
            f"{cats.get('dados_faltantes', '-')} | "
            f"{', '.join(row['changed_predictions']) or '-'} | {row['mcnemar_p']} |"
        )


def main() -> None:
    logging.basicConfig(level=logging.ERROR)
    from app.evaluation.llm_exploratory import require_llm

    service, model = require_llm()
    base = load_curated_cases()
    bayesian = BayesianAgent(train_network(load_dataset(DEFAULT_OUTPUT_PATH).cases))
    llm_agent = LLMAgent(service.client, load_protocols())

    result = evaluate(
        base.cases,
        bayesian,
        lambda report: service.extract(report).extracted_data.model_dump(),
        lambda case: llm_agent.analyze(case).most_likely_hypothesis,
    )
    output = {
        "notice": "Ablação exploratória sobre casos, relatos e protocolos sintéticos; "
        "um acerto é concordar com o gabarito dos protocolos, não com uma realidade "
        "agronômica.",
        "base_version": base.metadata.version,
        "model": model,
        **result,
    }
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(
        json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print_table(result["summary"])
    print(f"Resultados em {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
