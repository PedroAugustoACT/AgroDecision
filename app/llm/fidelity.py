"""Verificação da explicação contra os resultados dos agentes.

Texto livre não pode ser provado correto, mas os erros graves são detectáveis:
números, regras e hipóteses que não existem nos resultados, relação entre agentes
trocada e afirmações de certeza. Um único problema rejeita a explicação inteira.
"""

import re

from app.llm.grounding import fold
from app.llm.prompts import build_explanation_facts
from app.llm.schemas import ModelExplanationOutput
from app.models.analysis import AgriculturalAnalysisResponse

RULE_ID = re.compile(r"\bRULE_[A-Z0-9_]+\b")
HYPOTHESIS = re.compile(r"\bH[0-9]\b")
NUMBER = re.compile(r"(?<![\w.,])\d+(?:[.,]\d+)?")

AGREEMENT_TERMS = {
    "agreement": ("concord", ("parcial", "divergen")),
    "partial_agreement": ("parcial", ("divergen",)),
    "divergence": ("divergen", ("parcial",)),
}

OVERCLAIM = re.compile(
    r"confirm\w*|comprov\w*|com certeza|certamente|sem duvida|diagnostic\w*"
    r"|recomend\w*|aconselh\w*|sugiro|sugere-se|deve(?:m|ria|riam)? (?:irrigar|adubar"
    r"|aplicar|tratar|corrigir|aumentar|reduzir)"
)
NO_RULES_CLAIM = re.compile(
    r"(?:nenhuma|nao (?:houve|foi|foram|ha|teve)[\w ]{0,20}) regras?"
    r"|sem regras?|nao (?:foi|foram) ativad"
)
NEGATED_CONTEXT = re.compile(r"\b(?:nao|nem|sem)\b")
CONTEXT_WINDOW = 30


def _decimal_places(token: str) -> int:
    parts = re.split(r"[.,]", token)
    return len(parts[1]) if len(parts) > 1 else 0


def _as_number(token: str) -> float:
    return float(token.replace(",", "."))


def _is_known_number(token: str, known: set[float]) -> bool:
    """Aceita o número citado, inclusive arredondado para menos casas."""
    value = _as_number(token)
    places = _decimal_places(token)
    return any(round(item, places) == value for item in known)


def _strip_identifiers(text: str) -> str:
    return HYPOTHESIS.sub(" ", RULE_ID.sub(" ", text))


def known_numbers(text: str) -> set[float]:
    """Números citados em um texto de referência, sem identificadores."""
    return {_as_number(token) for token in NUMBER.findall(_strip_identifiers(text))}


def find_unknown_numbers(text: str, known: set[float]) -> list[str]:
    """Números do texto que não existem em ``known``, nem arredondados."""
    return [
        token
        for token in NUMBER.findall(_strip_identifiers(text))
        if not _is_known_number(token, known)
    ]


def find_overclaims(text: str) -> list[str]:
    """Termos de certeza, diagnóstico ou recomendação que não estão negados."""
    folded = fold(text)
    found = []
    for match in OVERCLAIM.finditer(folded):
        before = folded[max(0, match.start() - CONTEXT_WINDOW) : match.start()]
        if not NEGATED_CONTEXT.search(before):
            found.append(match[0])
    return found


def find_violations(
    output: ModelExplanationOutput, analysis: AgriculturalAnalysisResponse
) -> list[str]:
    """Lista, em texto para o modelo, o que contraria os resultados dos agentes."""
    symbolic = analysis.symbolic_result
    bayesian_top = analysis.bayesian_result.most_likely_hypothesis
    sections = (
        output.final_result,
        output.evidence,
        output.probabilities,
        output.agent_relationship,
    )
    text = "\n".join(sections)
    violations = []

    known = known_numbers(build_explanation_facts(analysis))
    for token in find_unknown_numbers(text, known):
        violations.append(f"o número {token} não existe nos fatos")

    for rule in sorted(set(RULE_ID.findall(text)) - set(symbolic.triggered_rules)):
        violations.append(f"a regra {rule} não foi ativada")

    first_final_code = HYPOTHESIS.search(output.final_result)
    if first_final_code is None or first_final_code[0] != analysis.final_hypothesis:
        violations.append(f"a hipótese final é {analysis.final_hypothesis}")

    if bayesian_top not in HYPOTHESIS.findall(output.probabilities):
        violations.append(f"a hipótese mais provável da rede é {bayesian_top}")

    evidence_codes = set(HYPOTHESIS.findall(output.evidence))
    for code in sorted(evidence_codes - set(symbolic.hypotheses) - {"H0"}):
        violations.append(f"a hipótese {code} não tem evidências simbólicas")

    has_stress_rules = any(e.hypothesis != "H0" for e in symbolic.evidences)
    if has_stress_rules and NO_RULES_CLAIM.search(fold(output.evidence)):
        violations.append("houve regras de estresse ativadas")

    relationship = fold(output.agent_relationship)
    required, forbidden = AGREEMENT_TERMS[analysis.agreement]
    if required not in relationship or any(term in relationship for term in forbidden):
        violations.append(f"a relação entre os agentes é {analysis.agreement}")

    for term in find_overclaims(text):
        violations.append(f"a expressão '{term}' não é permitida")

    return violations
