"""Gerador reproduzível do dataset sintético de tomateiro.

Uso pela linha de comando::

    python -m app.data.generator --seed 42 --cases-per-class 40

Os casos são amostrados a partir de distribuições condicionadas à classe
esperada, com sobreposição deliberada entre classes (veja
``docs/dataset_sintetico.md``). Os parâmetros abaixo são artificiais e não foram
validados agronomicamente. Eles são independentes dos limiares das regras do
futuro agente simbólico, para que o dataset não seja uma cópia dessas regras.

Toda aleatoriedade vem de uma instância local de ``random.Random``; o estado
global do módulo ``random`` nunca é lido nem alterado.
"""

import argparse
import json
import random
from collections import Counter
from pathlib import Path
from typing import Final

from app.models.dataset import (
    EXPECTED_CLASSES,
    DatasetMetadata,
    ExpectedClass,
    LabeledCase,
    TomatoDataset,
)

DEFAULT_SEED: Final = 42
DEFAULT_CASES_PER_CLASS: Final = 40
DATASET_NAME: Final = "tomato_cases"
DATASET_VERSION: Final = "1.0"
DISCLAIMER: Final = (
    "Dados artificiais gerados em Python. Rótulos e regras de geração não foram "
    "validados agronomicamente; não constituem diagnóstico nem recomendação."
)
DEFAULT_OUTPUT_PATH: Final = (
    Path(__file__).resolve().parents[2] / "data" / "tomato_cases.json"
)

# --- Parâmetros de geração (artificiais) -------------------------------------

# Probabilidade de um atributo numérico seguir a distribuição "de estresse" quando
# o sinal correspondente está ativo; caso contrário, segue a distribuição neutra.
SIGNAL_RELIABILITY: Final = 0.85
# Probabilidade de um sinal de outra classe também aparecer em um caso H1-H4.
CO_OCCURRENCE_PROBABILITY: Final = 0.10

# Distribuições normais truncadas: (média, desvio padrão).
NEUTRAL_SOIL_MOISTURE: Final = (55.0, 12.0)
WATER_SOIL_MOISTURE: Final = (22.0, 9.0)
NEUTRAL_DAYS_SINCE_IRRIGATION: Final = (1.5, 1.5)
WATER_DAYS_SINCE_IRRIGATION: Final = (6.5, 2.5)
NEUTRAL_TEMPERATURE: Final = (25.0, 4.0)
THERMAL_TEMPERATURE: Final = (37.0, 3.0)

MAX_DAYS_SINCE_IRRIGATION: Final = 30

NUTRITIONAL_STATES: Final = ("baixo", "normal", "alto", "desconhecido")
NEUTRAL_NUTRITIONAL_WEIGHTS: Final = (0.07, 0.78, 0.08, 0.07)
LOW_NUTRITIONAL_WEIGHTS: Final = (0.70, 0.15, 0.03, 0.12)

# Probabilidade de observação de insetos/manchas sem sinal biótico (independentes).
NEUTRAL_BIOTIC_PROBABILITY: Final = 0.06
# Com sinal biótico: (insetos, manchas) e seus pesos.
BIOTIC_PATTERNS: Final = ((True, False), (False, True), (True, True), (False, False))
BIOTIC_WEIGHTS: Final = (0.30, 0.30, 0.25, 0.15)

# Cada classe de estresse tem um sinal característico; H0 não tem sinal.
CLASS_SIGNAL: Final[dict[ExpectedClass, str]] = {
    "H1": "water",
    "H2": "thermal",
    "H3": "nutrition",
    "H4": "biotic",
}


def _truncated_gauss(
    rng: random.Random,
    params: tuple[float, float],
    low: float,
    high: float,
) -> float:
    """Amostra uma normal truncada em [low, high] por rejeição."""
    mean, std = params
    while True:
        value = rng.gauss(mean, std)
        if low <= value <= high:
            return value


def _numeric(
    rng: random.Random,
    signal_active: bool,
    stress: tuple[float, float],
    neutral: tuple[float, float],
    low: float,
    high: float,
) -> float:
    use_stress = signal_active and rng.random() < SIGNAL_RELIABILITY
    return _truncated_gauss(rng, stress if use_stress else neutral, low, high)


def _generate_attributes(
    rng: random.Random, expected_class: ExpectedClass
) -> dict[str, object]:
    """Gera os atributos agrícolas de um caso da classe informada."""
    active: set[str] = set()
    if expected_class != "H0":
        own_signal = CLASS_SIGNAL[expected_class]
        active.add(own_signal)
        for signal in CLASS_SIGNAL.values():
            if signal != own_signal and rng.random() < CO_OCCURRENCE_PROBABILITY:
                active.add(signal)

    soil_moisture = _numeric(
        rng, "water" in active, WATER_SOIL_MOISTURE, NEUTRAL_SOIL_MOISTURE, 0, 100
    )
    days = _numeric(
        rng,
        "water" in active,
        WATER_DAYS_SINCE_IRRIGATION,
        NEUTRAL_DAYS_SINCE_IRRIGATION,
        0,
        MAX_DAYS_SINCE_IRRIGATION,
    )
    temperature = _numeric(
        rng, "thermal" in active, THERMAL_TEMPERATURE, NEUTRAL_TEMPERATURE, -10, 60
    )

    nutritional_weights = (
        LOW_NUTRITIONAL_WEIGHTS
        if "nutrition" in active
        else NEUTRAL_NUTRITIONAL_WEIGHTS
    )
    nutritional_indicator = rng.choices(
        NUTRITIONAL_STATES, weights=nutritional_weights
    )[0]

    if "biotic" in active:
        insects, spots = rng.choices(BIOTIC_PATTERNS, weights=BIOTIC_WEIGHTS)[0]
    else:
        insects = rng.random() < NEUTRAL_BIOTIC_PROBABILITY
        spots = rng.random() < NEUTRAL_BIOTIC_PROBABILITY

    return {
        "soil_moisture": round(soil_moisture, 1),
        "temperature": round(temperature, 1),
        "days_since_last_irrigation": round(days),
        "nutritional_indicator": nutritional_indicator,
        "insects_observed": insects,
        "spots_observed": spots,
    }


def _check_parameters(n_per_class: object, seed: object) -> None:
    if (
        isinstance(n_per_class, bool)
        or not isinstance(n_per_class, int)
        or n_per_class < 1
    ):
        raise ValueError(
            "n_per_class deve ser um inteiro maior ou igual a 1; "
            f"recebido: {n_per_class!r}"
        )
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError(f"seed deve ser um inteiro; recebido: {seed!r}")


def generate_dataset(
    n_per_class: int = DEFAULT_CASES_PER_CLASS,
    seed: int = DEFAULT_SEED,
) -> TomatoDataset:
    """Gera o dataset sintético, de forma determinística para uma mesma semente.

    Os casos são embaralhados antes de receberem os identificadores, para que
    nem a posição nem o ``case_id`` revelem a classe esperada.

    Raises:
        ValueError: se ``n_per_class`` ou ``seed`` forem inválidos.
        pydantic.ValidationError: se algum caso gerado violar os modelos.
    """
    _check_parameters(n_per_class, seed)
    rng = random.Random(seed)

    labeled: list[tuple[ExpectedClass, dict[str, object]]] = [
        (expected_class, _generate_attributes(rng, expected_class))
        for expected_class in EXPECTED_CLASSES
        for _ in range(n_per_class)
    ]
    rng.shuffle(labeled)

    cases = [
        LabeledCase(
            case_id=f"CASE-{index:04d}",
            crop="tomateiro",
            expected_class=expected_class,
            **attributes,
        )
        for index, (expected_class, attributes) in enumerate(labeled, start=1)
    ]
    metadata = DatasetMetadata(
        dataset_name=DATASET_NAME,
        version=DATASET_VERSION,
        seed=seed,
        total_cases=len(cases),
        cases_per_class=n_per_class,
        crop="tomateiro",
        synthetic=True,
        disclaimer=DISCLAIMER,
    )
    return TomatoDataset(metadata=metadata, cases=cases)


def dataset_to_json(dataset: TomatoDataset) -> str:
    """Serializa o dataset em JSON (UTF-8, sem NaN/infinito)."""
    return (
        json.dumps(
            dataset.model_dump(mode="json"),
            indent=2,
            ensure_ascii=False,
            allow_nan=False,
        )
        + "\n"
    )


def write_dataset(dataset: TomatoDataset, path: Path) -> None:
    """Grava o dataset em ``path``, criando o diretório pai se necessário."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dataset_to_json(dataset), encoding="utf-8", newline="\n")


def load_dataset(path: Path) -> TomatoDataset:
    """Carrega e valida um dataset gravado em JSON."""
    return TomatoDataset.model_validate_json(path.read_text(encoding="utf-8"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m app.data.generator",
        description=(
            "Gera o dataset sintético de tomateiro em data/tomato_cases.json "
            "(o arquivo é atualizado se já existir)."
        ),
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=DEFAULT_SEED,
        help=f"semente aleatória (padrão: {DEFAULT_SEED})",
    )
    parser.add_argument(
        "--cases-per-class",
        type=int,
        default=DEFAULT_CASES_PER_CLASS,
        help=f"casos por classe H0-H4 (padrão: {DEFAULT_CASES_PER_CLASS})",
    )
    args = parser.parse_args(argv)

    try:
        dataset = generate_dataset(n_per_class=args.cases_per_class, seed=args.seed)
    except ValueError as error:
        parser.error(str(error))

    write_dataset(dataset, DEFAULT_OUTPUT_PATH)

    counts = Counter(case.expected_class for case in dataset.cases)
    print(f"Dataset gerado em: {DEFAULT_OUTPUT_PATH}")
    print(f"Total de casos: {dataset.metadata.total_cases}")
    print(f"Semente: {dataset.metadata.seed}")
    print("Casos por classe:")
    for expected_class in EXPECTED_CLASSES:
        print(f"  {expected_class}: {counts[expected_class]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
