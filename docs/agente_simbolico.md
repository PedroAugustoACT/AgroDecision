# Agente simbólico

O agente simbólico é a primeira das três abordagens do AgroDecision. Ele aplica **regras explícitas e determinísticas** a um caso agrícola e devolve as **evidências** de cada regra ativada, associadas às hipóteses H0 a H4.

> [!IMPORTANT]
> Os limiares e as regras são **artificiais**, definidos para um experimento acadêmico com dados sintéticos. Não foram validados agronomicamente. O resultado **não é diagnóstico** nem recomendação de manejo.

## Hipóteses

| Código | Significado (categoria experimental) |
|---|---|
| H0 | Nenhuma regra identificou indicadores fortes de estresse (baseline) |
| H1 | Indicadores de estresse hídrico |
| H2 | Indicadores de estresse térmico |
| H3 | Indicadores de possível deficiência nutricional |
| H4 | Indicadores de possível estresse biótico |

Uma hipótese com evidência significa apenas que uma regra foi ativada. Não é uma conclusão sobre a planta.

## Regras

Implementadas em [`app/agents/symbolic/rules.py`](../app/agents/symbolic/rules.py). Os limiares ficam em [`thresholds.py`](../app/agents/symbolic/thresholds.py).

| ID | Hipótese | Condição |
|---|---|---|
| `RULE_WATER_001` | H1 | `soil_moisture < 30` **E** `days_since_last_irrigation >= 3` |
| `RULE_THERMAL_001` | H2 | `temperature > 35` |
| `RULE_NUTRITION_001` | H3 | `nutritional_indicator == "baixo"` |
| `RULE_BIOTIC_001` | H4 | `insects_observed` **OU** `spots_observed` |
| `RULE_BASELINE_001` | H0 | nenhuma das quatro regras anteriores foi ativada |

- Todas as regras são avaliadas; várias podem ser ativadas no mesmo caso.
- `soil_moisture = 30` e `temperature = 35` **não** ativam as regras (comparação estrita).
- `nutritional_indicator = "desconhecido"` **não** é tratado como `baixo`: não gera evidência de estresse.
- H0 só aparece sozinha. Ela não afirma que a planta está saudável.

## Uso

```python
from app.agents.symbolic import SymbolicAgent
from app.models.case import AgriculturalCase

case = AgriculturalCase(
    case_id="CASE-001",
    crop="tomateiro",
    soil_moisture=25,
    temperature=38,
    days_since_last_irrigation=4,
    nutritional_indicator="normal",
    insects_observed=True,
)

result = SymbolicAgent().analyze(case)
print(result.hypotheses)      # ['H1', 'H2', 'H4']
print(result.triggered_rules) # ['RULE_WATER_001', 'RULE_THERMAL_001', 'RULE_BIOTIC_001']
```

O agente aceita **somente** `AgriculturalCase`. Um `LabeledCase` é rejeitado com `TypeError`; para casos do dataset, use `to_input_case()`, que remove `expected_class`:

```python
from app.data.generator import DEFAULT_OUTPUT_PATH, load_dataset

dataset = load_dataset(DEFAULT_OUTPUT_PATH)
results = [agent.analyze(c.to_input_case()) for c in dataset.cases]
```

O agente não depende da API, não acessa arquivos, não guarda estado e não modifica a entrada.

## Resultado (`AgentResult`)

Definido em [`app/models/agent.py`](../app/models/agent.py).

| Campo | Descrição |
|---|---|
| `agent_name`, `agent_version` | Identificação do agente (`symbolic`) e da versão das regras |
| `case_id` | Identificador do caso analisado |
| `triggered_rules` | IDs das regras ativadas, na ordem de avaliação |
| `hypotheses` | Hipóteses com evidência, sem repetição |
| `evidences` | Lista de `Evidence` |
| `summary` | Resumo textual |

Cada `Evidence` tem `rule_id`, `hypothesis`, `description` e `observed_values` (os valores do caso que a regra inspecionou). O modelo verifica que `triggered_rules` e `hypotheses` correspondem às evidências e que H0 não coexiste com outras hipóteses.

Exemplo (trecho):

```json
{
  "rule_id": "RULE_WATER_001",
  "hypothesis": "H1",
  "description": "Indicadores de baixa umidade do solo associados a um intervalo elevado desde a última irrigação.",
  "observed_values": { "soil_moisture": 25.0, "days_since_last_irrigation": 4 }
}
```

Para a baseline, `observed_values` lista todos os atributos inspecionados pelas regras de estresse. Não há probabilidades nem níveis de confiança.

## Limitações

- Os limiares são fixos e arbitrários; casos próximos a eles mudam de resultado.
- As regras usam um atributo ou par de atributos, sem ponderar evidências nem representar incerteza (tarefa dos agentes seguintes).
- H0 significa apenas "nenhuma regra ativada". Um caso pode ter problemas não cobertos pelas regras.
- O dataset sobrepõe as classes de propósito. Por isso o agente não coincide com `expected_class` em todos os casos. Isso é esperado e não é um defeito a ser corrigido nas regras. Com a semente 42, em observação exploratória, 121 dos 200 casos receberam exatamente a hipótese do rótulo e, em 150, a hipótese do rótulo estava entre as identificadas. Esses números não são uma métrica de avaliação do projeto.

