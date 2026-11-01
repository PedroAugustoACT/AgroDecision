"""Limiares artificiais das regras do agente simbólico.

Os valores abaixo foram definidos para o experimento acadêmico com dados
sintéticos. Não são parâmetros agronômicos validados nem recomendações.
"""

from typing import Final

# RULE_WATER_001: ativa quando umidade < limiar E dias desde a irrigação >= limiar.
SOIL_MOISTURE_LOW_THRESHOLD: Final[float] = 30.0
DAYS_SINCE_IRRIGATION_HIGH_THRESHOLD: Final[int] = 3

# RULE_THERMAL_001: ativa quando temperatura > limiar (estritamente maior).
TEMPERATURE_HIGH_THRESHOLD: Final[float] = 35.0

# RULE_NUTRITION_001: ativa quando o indicador nutricional é igual a este valor.
LOW_NUTRITIONAL_INDICATOR: Final[str] = "baixo"

