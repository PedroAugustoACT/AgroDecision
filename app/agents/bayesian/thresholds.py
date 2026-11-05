"""Limiares artificiais usados na discretização do agente Bayesiano.

São específicos da modelagem probabilística e independentes das regras do
agente simbólico (que possui os próprios limiares). Foram definidos para o
experimento acadêmico com dados sintéticos; não são parâmetros agronômicos.
"""

from typing import Final

# Umidade do solo: baixa < 30; normal entre 30 e 70 (inclusive); alta > 70.
SOIL_MOISTURE_LOW_BELOW: Final[float] = 30.0
SOIL_MOISTURE_HIGH_ABOVE: Final[float] = 70.0

# Temperatura: normal <= 35; elevada > 35.
TEMPERATURE_HIGH_ABOVE: Final[float] = 35.0

# Intervalo desde a última irrigação: recente < 3 dias; elevado >= 3 dias.
IRRIGATION_INTERVAL_HIGH_FROM_DAYS: Final[int] = 3

