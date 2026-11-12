"""Executa os agentes sobre a base de casos curados e compara com o gabarito.

ATENÇÃO: casos e protocolos são sintéticos. Um acerto significa concordar com a
leitura dos protocolos, não com uma realidade agronômica.

A rede é treinada com os 200 casos de ``tomato_cases.json``, que não incluem os casos
curados. Cada caso é analisado por:

- regras: lógica de três valores sobre os fatos (``partial.py``), que aceita dados
  faltantes;
- rede Bayesiana: marginaliza os fatos não informados;
- neuro-simbólico sobre os fatos estruturados (sem LLM);
- com ``--llm``: o agente LLM de protocolos (só casos completos, pois ele recebe um
  ``AgriculturalCase``) e o neuro-simbólico de relatos, em que o LLM extrai os fatos
  do texto e as regras e a rede raciocinam sobre eles.

Uso:
    python -m app.evaluation.curated_cases          # agentes determinísticos
    python -m app.evaluation.curated_cases --llm    # inclui os agentes com LLM
"""

import argparse
import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, Final

from app.agents.bayesian import BayesianAgent, train_network
from app.agents.llm import LLMAgent, load_protocols
from app.agents.neurosymbolic.partial import assess_rules, partial_symbolic_result
from app.agents.neurosymbolic.report_agent import ReportNeuroSymbolicAgent
from app.data.generator import DEFAULT_OUTPUT_PATH, load_dataset
from app.evaluation.symbolic_top1 import symbolic_top1
from app.llm.errors import LLMError
from app.models.case import AgriculturalCase
from app.models.curated import CriterionStatus, CuratedCase, CuratedCaseBase
from app.models.llm_agent import ProtocolSet

ROOT: Final = Path(__file__).resolve().parents[2]
CURATED_CASES_PATH: Final = ROOT / "data" / "curated_cases.json"
RESULTS_PATH: Final = ROOT / "data" / "curated_evaluation" / "results.json"

FAILURE: Final = "FALHA"
NOT_APPLICABLE: Final = "n/a"

STATUS_BY_RULE: Final[dict[str, CriterionStatus]] = {
    "fired": "atendido",
    "not_fired": "nao_atendido",
    "undetermined": "indeterminado",
}

AGENTS: Final = (
    "regras",
    "bayesiano",
    "neurosimbolico",
    "llm",
    "neurosimbolico_relato",
)


def load_curated_cases(path: Path = CURATED_CASES_PATH) -> CuratedCaseBase:
    return CuratedCaseBase.model_validate_json(path.read_text(encoding="utf-8"))


def criterion_by_hypothesis(protocols: ProtocolSet) -> dict[str, str]:
    """Cada hipótese tem exatamente um critério nos protocolos sintéticos."""
    return {
        protocol.hypothesis: criterion.criterion_id
        for protocol in protocols.protocols
        for criterion in protocol.criteria
    }


def read_protocols(facts: Mapping[str, Any], protocols: ProtocolSet) -> dict[str, CriterionStatus]:
    """Situação de cada critério para os fatos, pelo motor de regras."""
    criteria = criterion_by_hypothesis(protocols)
    return {
        criteria[item.hypothesis]: STATUS_BY_RULE[item.status]
        for item in assess_rules(facts)
    }


def _complete_case(case: CuratedCase) -> AgriculturalCase | None:
    if case.missing_fields:
        return None
    return AgriculturalCase(
        case_id=case.case_id, crop="tomateiro", **case.facts.model_dump()
    )


def _rules_answer(facts: Mapping[str, Any], case_id: str) -> dict[str, Any]:
    assessments = assess_rules(facts)
    fired = [a.hypothesis for a in assessments if a.status == "fired"]
    undetermined = [a.hypothesis for a in assessments if a.status == "undetermined"]
    result = partial_symbolic_result(assessments, facts, case_id)
    return {
        "fired": fired,
        "undetermined": undetermined,
        "rules": [a.rule_id for a in assessments if a.status == "fired"],
        # Sem regra decidida, a resposta das regras são as hipóteses possíveis.
        "answer": sorted(fired or undetermined),
        "top1": symbolic_top1(result) if result.evidences else None,
    }


def evaluate_case(
    case: CuratedCase,
    bayesian: BayesianAgent,
    llm_agent: LLMAgent | None = None,
    report_agent: ReportNeuroSymbolicAgent | None = None,
) -> dict[str, Any]:
    facts = case.facts.model_dump()
    accepted = set(case.gabarito.accepted_hypotheses)
    rules = _rules_answer(facts, case.case_id)

    probabilities = bayesian.analyze_partial(facts, case.case_id).hypotheses
    hybrid = ReportNeuroSymbolicAgent(_no_extraction, bayesian).infer(facts, case.case_id)

    answers: dict[str, Any] = {
        "regras": rules["answer"],
        "bayesiano": probabilities[0].hypothesis,
        "neurosimbolico": hybrid.most_likely_hypothesis,
        "llm": None,
        "neurosimbolico_relato": None,
    }
    details: dict[str, Any] = {
        "regras": rules,
        "bayesiano": {
            h.hypothesis: round(h.probability, 4) for h in probabilities
        },
        "neurosimbolico": {
            "scores": {h.hypothesis: round(h.score, 4) for h in hybrid.hypotheses},
            "agreement": hybrid.agreement,
            "decisive_fields": hybrid.decisive_fields,
        },
    }

    if llm_agent is not None:
        complete = _complete_case(case)
        if complete is None:
            answers["llm"] = NOT_APPLICABLE
        else:
            try:
                result = llm_agent.analyze(complete)
                answers["llm"] = result.most_likely_hypothesis
                details["llm"] = {
                    "criteria_cited": [
                        a.citation.criterion_id for a in result.assessments
                    ],
                    "justification": result.assessments[0].justification,
                }
            except LLMError:
                answers["llm"] = FAILURE

    if report_agent is not None:
        try:
            analysis = report_agent.analyze(case.report)
            extracted = analysis.extraction.extracted_data.model_dump()
            answers["neurosimbolico_relato"] = analysis.most_likely_hypothesis
            details["neurosimbolico_relato"] = {
                "facts_correct": sum(extracted[f] == facts[f] for f in facts),
                "facts_total": len(facts),
                "wrong_facts": {
                    f: {"esperado": facts[f], "extraido": extracted[f]}
                    for f in facts
                    if extracted[f] != facts[f]
                },
                "decisive_fields": analysis.decisive_fields,
            }
        except LLMError:
            answers["neurosimbolico_relato"] = FAILURE

    return {
        "case_id": case.case_id,
        "category": case.category,
        "accepted": sorted(accepted),
        "answers": answers,
        "correct": {
            agent: _is_correct(agent, answer, accepted)
            for agent, answer in answers.items()
            if answer not in (None, NOT_APPLICABLE)
        },
        "decisive_fields_match": sorted(hybrid.decisive_fields)
        == sorted(case.gabarito.decisive_missing_fields),
        "disagreements": find_disagreements(answers),
        "expected_disagreement": (
            case.expected_disagreement.agents if case.expected_disagreement else None
        ),
        "details": details,
    }


def _is_correct(agent: str, answer: Any, accepted: set[str]) -> bool:
    if agent == "regras":
        return set(answer) == accepted
    return answer in accepted


def find_disagreements(answers: Mapping[str, Any]) -> list[str]:
    """Pares de agentes cuja resposta principal não é compatível.

    As regras podem indicar várias hipóteses; outro agente concorda com elas se a sua
    resposta estiver entre essas hipóteses.
    """
    single = {
        agent: answer
        for agent, answer in answers.items()
        if agent != "regras" and answer not in (None, NOT_APPLICABLE, FAILURE)
    }
    pairs = [
        f"regras x {agent}"
        for agent, answer in single.items()
        if answer not in answers["regras"]
    ]
    names = list(single)
    pairs += [
        f"{a} x {b}"
        for i, a in enumerate(names)
        for b in names[i + 1 :]
        if single[a] != single[b]
    ]
    return pairs


def summarize(results: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    summary: dict[str, Any] = {}
    for agent in AGENTS:
        evaluated = [r for r in results if agent in r["correct"]]
        if not evaluated:
            continue
        by_category: dict[str, list[int]] = {}
        for r in evaluated:
            hits = by_category.setdefault(r["category"], [0, 0])
            hits[0] += r["correct"][agent]
            hits[1] += 1
        summary[agent] = {
            "correct": sum(r["correct"][agent] for r in evaluated),
            "evaluated": len(evaluated),
            "by_category": {k: f"{v[0]}/{v[1]}" for k, v in by_category.items()},
        }
    summary["cases_with_disagreement"] = [
        r["case_id"] for r in results if r["disagreements"]
    ]
    return summary


def _no_extraction(report: str) -> Any:
    raise AssertionError("a análise sobre fatos estruturados não usa o LLM")


def print_table(results: Sequence[Mapping[str, Any]]) -> None:
    header = "| Caso | Categoria | Gabarito | " + " | ".join(AGENTS) + " |"
    print(header)
    print("|" + "---|" * (3 + len(AGENTS)))
    for r in results:
        cells = []
        for agent in AGENTS:
            answer = r["answers"][agent]
            if answer is None:
                cells.append("")
                continue
            text = ", ".join(answer) if isinstance(answer, list) else answer
            mark = {True: " (ok)", False: " (erro)"}.get(r["correct"].get(agent), "")
            cells.append(f"{text}{mark}")
        print(
            f"| {r['case_id']} | {r['category']} | {', '.join(r['accepted'])} | "
            + " | ".join(cells)
            + " |"
        )


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--llm", action="store_true", help="inclui os agentes com LLM")
    args = parser.parse_args(argv)

    base = load_curated_cases()
    bayesian = BayesianAgent(train_network(load_dataset(DEFAULT_OUTPUT_PATH).cases))
    llm_agent = report_agent = None
    model = None
    if args.llm:
        from app.evaluation.llm_exploratory import require_llm

        service, model = require_llm()
        llm_agent = LLMAgent(service.client, load_protocols())
        report_agent = ReportNeuroSymbolicAgent(service.extract, bayesian)

    results = []
    for case in base.cases:
        print(f"{case.case_id}...", flush=True)
        results.append(evaluate_case(case, bayesian, llm_agent, report_agent))

    output = {
        "notice": "Casos e protocolos sintéticos; um acerto é concordar com a leitura "
        "dos protocolos, não com uma realidade agronômica.",
        "base_version": base.metadata.version,
        "model": model,
        "summary": summarize(results),
        "cases": results,
    }
    RESULTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    RESULTS_PATH.write_text(
        json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print_table(results)
    print(json.dumps(output["summary"], ensure_ascii=False, indent=2))
    print(f"Resultados em {RESULTS_PATH}")


if __name__ == "__main__":
    main()
