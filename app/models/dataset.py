"""Modelos do dataset sintético de avaliação.

O rótulo ``expected_class`` pertence apenas ao dataset de avaliação. Ele não faz
parte de ``AgriculturalCase`` (contrato de entrada da API) e não deve ser usado
como atributo preditor por nenhum agente.
"""

from collections import Counter
from typing import Annotated, Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.case import AgriculturalCase

ExpectedClass = Literal["H0", "H1", "H2", "H3", "H4"]
EXPECTED_CLASSES: tuple[ExpectedClass, ...] = get_args(ExpectedClass)


class LabeledCase(AgriculturalCase):
    """Caso agrícola acompanhado do rótulo esperado, definido pelo gerador.

    Herda de ``AgriculturalCase`` para reaproveitar integralmente suas regras de
    validação, sem duplicar as definições dos atributos agrícolas.
    """

    expected_class: ExpectedClass

    def to_input_case(self) -> AgriculturalCase:
        """Retorna apenas os atributos agrícolas, sem o rótulo esperado."""
        return AgriculturalCase.model_validate(
            self.model_dump(exclude={"expected_class"})
        )


class DatasetMetadata(BaseModel):
    """Metadados que descrevem como o dataset foi gerado."""

    model_config = ConfigDict(extra="forbid", strict=True)

    dataset_name: Literal["tomato_cases"]
    version: str
    seed: int
    total_cases: Annotated[int, Field(ge=1)]
    cases_per_class: Annotated[int, Field(ge=1)]
    crop: Literal["tomateiro"]
    synthetic: Literal[True]
    disclaimer: str


class TomatoDataset(BaseModel):
    """Dataset completo: metadados e casos rotulados."""

    model_config = ConfigDict(extra="forbid", strict=True)

    metadata: DatasetMetadata
    cases: list[LabeledCase]

    @model_validator(mode="after")
    def check_consistency(self) -> "TomatoDataset":
        """Verifica contagens, distribuição por classe e unicidade dos IDs."""
        problems: list[str] = []
        metadata = self.metadata

        if len(self.cases) != metadata.total_cases:
            problems.append(
                f"metadata.total_cases={metadata.total_cases}, "
                f"mas o dataset contém {len(self.cases)} casos"
            )

        expected_total = metadata.cases_per_class * len(EXPECTED_CLASSES)
        if metadata.total_cases != expected_total:
            problems.append(
                f"metadata.total_cases={metadata.total_cases} é incompatível com "
                f"cases_per_class={metadata.cases_per_class} "
                f"({len(EXPECTED_CLASSES)} classes => {expected_total} casos)"
            )

        counts = Counter(case.expected_class for case in self.cases)
        for expected_class in EXPECTED_CLASSES:
            if counts[expected_class] != metadata.cases_per_class:
                problems.append(
                    f"classe {expected_class} possui {counts[expected_class]} casos; "
                    f"esperado: {metadata.cases_per_class}"
                )

        id_counts = Counter(case.case_id for case in self.cases)
        duplicated = sorted(case_id for case_id, n in id_counts.items() if n > 1)
        if duplicated:
            problems.append(f"case_id duplicado(s): {', '.join(duplicated)}")

        if problems:
            raise ValueError("Dataset inconsistente: " + "; ".join(problems))
        return self

