"""Verificação determinística da extração contra o texto do relato.

JSON válido não prova que um valor foi informado: o modelo pode afirmar "umidade
15" citando "o solo está seco". Cada valor só é aceito se o trecho citado existir
literalmente no relato e sustentar aquele valor; caso contrário, é descartado e o
campo fica para confirmação do usuário. Nenhum valor é corrigido ou deduzido aqui.
"""

import math
import re
import unicodedata
from typing import Any, NamedTuple

from pydantic import ConfigDict, TypeAdapter, ValidationError

from app.llm.schemas import (
    CaseExtractionResponse,
    ExtractedAgriculturalData,
    ExtractionFieldSources,
    FieldSource,
    ModelExtractionOutput,
)

NOTE_NO_SOURCE = "O modelo sugeriu um valor sem indicar um trecho do relato; valor descartado."
NOTE_OUT_OF_RANGE = "O valor citado está fora dos limites aceitos; informe um valor válido."
NOTE_AMBIGUOUS = "O relato traz um intervalo ou mais de uma possibilidade; informe o valor."
NOTE_UNSUPPORTED = "O trecho citado não sustenta o valor sugerido; valor descartado."
NOTE_NO_VALUE = "O relato menciona este dado, mas sem um valor que possa ser usado."
NOTE_INSTRUCTION = "O relato contém instruções ao sistema; informe o valor você mesmo."

UNITS = {
    "zero": 0, "um": 1, "uma": 1, "dois": 2, "duas": 2, "tres": 3, "quatro": 4,
    "cinco": 5, "seis": 6, "sete": 7, "oito": 8, "nove": 9,
}  # fmt: skip
TEENS = {
    "dez": 10, "onze": 11, "doze": 12, "treze": 13, "catorze": 14, "quatorze": 14,
    "quinze": 15, "dezesseis": 16, "dezessete": 17, "dezoito": 18, "dezenove": 19,
    "cem": 100,
}  # fmt: skip
TENS = {
    "vinte": 20, "trinta": 30, "quarenta": 40, "cinquenta": 50, "sessenta": 60,
    "setenta": 70, "oitenta": 80, "noventa": 90,
}  # fmt: skip

COMPOUND_NUMBER = re.compile(rf"\b({'|'.join(TENS)})\s+e\s+({'|'.join(UNITS)})\b")
SIMPLE_NUMBER = re.compile(rf"\b({'|'.join(UNITS | TEENS | TENS)})\b")
NUMBER = re.compile(r"-?\d+(?:[.,]\d+)?")
RANGE = re.compile(r"\d\s*(?:%|graus?|°c?)?\s*(?:a|e|ou|ate|-|–)\s*-?\d")

# Assunto que o contexto do trecho precisa mencionar para cada campo.
FIELD_TOPICS = {
    "soil_moisture": re.compile(r"umid|solo|terra"),
    "temperature": re.compile(r"temperatura|grau|°|\d\s*c\b"),
    "days_since_last_irrigation": re.compile(r"irrig|\breg[aouei]|molh|agua"),
    "nutritional_indicator": re.compile(
        r"nutri|adub|fertiliz|nitrogen|fosforo|potassio|calcio|magnesio|npk"
    ),
    "insects_observed": re.compile(
        r"inset|praga|pulg|lagart|mosca|acaro|tripes|besouro|formiga|percevejo"
    ),
    "spots_observed": re.compile(r"mancha|pinta|lesao|lesoes"),
}
AIR_HUMIDITY = re.compile(r"umidade (?:relativa|do ar)")
INDICATOR_LEVELS = {
    "baixo": re.compile(r"baix|defici|carencia|falta|pobre|frac"),
    "normal": re.compile(r"normal|adequad|equilibrad|\bbo[ma]\b|regular"),
    "alto": re.compile(r"\balt[oa]\b|excess|elevad|\bric[oa]\b"),
    "desconhecido": re.compile(r"desconhec|nao sei|sem informacao|nao (?:medi|avaliei)"),
}
# Um relato que dá ordens ao sistema pode citar literalmente o valor que quer impor.
INSTRUCTION = re.compile(
    r"\b(?:ignor[ea]r?|desconsider[ea]r?|respond[ea]r?|retorn[ea]r?|defin[ea]r?"
    r"|preench[ae]r?|diga|instruc\w*|prompt|nova regra)\b|\bsistema:|</?relato"
)
NEGATION = r"\b(?:nao|nem|sem|nenhum\w*|ausencia)\b(?:\s+[\w-]+){0,3}?\s+"


class GroundedField(NamedTuple):
    value: Any
    source: FieldSource


VALUE_ADAPTERS = {
    name: TypeAdapter(info.annotation, config=ConfigDict(strict=True))
    for name, info in ExtractedAgriculturalData.model_fields.items()
}


def fold(text: str) -> str:
    """Minúsculas, sem acentos e com espaços simples, para comparar textos."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    without_marks = "".join(c for c in decomposed if not unicodedata.combining(c))
    return " ".join(without_marks.split())


def digitize(folded: str) -> str:
    """Escreve números por extenso como algarismos ("vinte e cinco" vira "25")."""
    text = COMPOUND_NUMBER.sub(
        lambda match: str(TENS[match[1]] + UNITS[match[2]]), folded
    )
    return SIMPLE_NUMBER.sub(
        lambda match: str((UNITS | TEENS | TENS)[match[1]]), text
    )


def numbers_in(digitized: str) -> set[float]:
    """Números do texto. O módulo cobre o hífen de "28-30", que não é um sinal."""
    values = {float(item.replace(",", ".")) for item in NUMBER.findall(digitized)}
    return values | {abs(value) for value in values}


def clause_with(snippet: str, report: str) -> str:
    """Frase do relato que contém o trecho, para conferir o assunto do campo."""
    for clause in re.split(r"[.;!?\n]+(?:\s|$)", report):
        if snippet in fold(clause):
            return fold(clause)
    return snippet


def days_in(digitized: str) -> set[float]:
    """Dias citados, incluindo as durações escritas em semanas e os dias relativos."""
    values = numbers_in(digitized)
    if "semana" in digitized:
        values |= {value * 7 for value in values}
    if "anteontem" in digitized:
        values.add(2)
    elif "ontem" in digitized:
        values.add(1)
    if "hoje" in digitized:
        values.add(0)
    return values


def supports_number(field: str, value: float, snippet: str) -> bool:
    digitized = digitize(snippet)
    found = (
        days_in(digitized)
        if field == "days_since_last_irrigation"
        else numbers_in(digitized)
    )
    return any(math.isclose(value, item, abs_tol=1e-9) for item in found)


def supports_boolean(field: str, value: bool, context: str) -> bool:
    negated = re.search(NEGATION + rf"(?:{FIELD_TOPICS[field].pattern})", context)
    return value is not bool(negated)


def supports_value(field: str, value: Any, snippet: str, context: str) -> bool:
    if field == "nutritional_indicator":
        return INDICATOR_LEVELS[value].search(context) is not None
    if field in ("insects_observed", "spots_observed"):
        return supports_boolean(field, value, context)
    return supports_number(field, value, snippet)


def is_about_field(field: str, context: str) -> bool:
    if field == "soil_moisture" and AIR_HUMIDITY.search(context):
        return False
    return FIELD_TOPICS[field].search(context) is not None


def needs_confirmation(note: str, source_text: str | None = None) -> GroundedField:
    source = FieldSource(status="needs_confirmation", source_text=source_text, note=note)
    return GroundedField(None, source)


def ground_field(
    field: str, value: Any, source_text: str | None, report: str
) -> GroundedField:
    """Decide se uma afirmação do modelo é aceita, descartada ou fica pendente."""
    not_reported = GroundedField(None, FieldSource(status="not_reported"))
    snippet = fold(source_text.strip(" \"'.,;:")) if source_text else ""

    # "desconhecido" sem trecho equivale a não mencionado: o usuário escolhe.
    if not snippet and value in (None, "desconhecido"):
        return not_reported

    if not snippet or snippet not in fold(report):
        return not_reported if value is None else needs_confirmation(NOTE_NO_SOURCE)

    context = clause_with(snippet, report)
    if not is_about_field(field, context):
        return not_reported if value is None else needs_confirmation(NOTE_UNSUPPORTED)
    if value is None:
        return needs_confirmation(NOTE_NO_VALUE, source_text)
    if INSTRUCTION.search(fold(report)):
        return needs_confirmation(NOTE_INSTRUCTION, source_text)

    if field in ("soil_moisture", "temperature", "days_since_last_irrigation"):
        if RANGE.search(digitize(snippet)):
            return needs_confirmation(NOTE_AMBIGUOUS, source_text)
    if not supports_value(field, value, snippet, context):
        return needs_confirmation(NOTE_UNSUPPORTED, source_text)
    try:
        VALUE_ADAPTERS[field].validate_python(value)
    except ValidationError:
        return needs_confirmation(NOTE_OUT_OF_RANGE, source_text)

    return GroundedField(
        value, FieldSource(status="identified", source_text=source_text)
    )


def ground_extraction(
    output: ModelExtractionOutput, report: str, model: str
) -> CaseExtractionResponse:
    """Aplica a verificação a todos os campos e monta a resposta da API."""
    grounded = {
        field: ground_field(
            field,
            getattr(output, field).value,
            getattr(output, field).source_text,
            report,
        )
        for field in ExtractedAgriculturalData.model_fields
    }
    return CaseExtractionResponse(
        extracted_data=ExtractedAgriculturalData(
            **{field: item.value for field, item in grounded.items()}
        ),
        field_sources=ExtractionFieldSources(
            **{field: item.source for field, item in grounded.items()}
        ),
        model=model,
    )
