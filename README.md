# AgroDecision

Protótipo acadêmico de apoio à decisão no monitoramento de culturas agrícolas. A cultura escolhida para o experimento é o **tomateiro**.

O objetivo do projeto é comparar abordagens de análise sobre casos agrícolas sintéticos. O estado atual cobre a fundação do projeto (Sprint 1: API que valida a estrutura e os valores de entrada dos casos), a geração do dataset sintético de avaliação (Sprint 2) e o agente simbólico (Sprint 3).

## Escopo experimental e limitações

- Projeto acadêmico e experimental.
- Os dados, rótulos e regras serão **sintéticos**, gerados em Python.
- Nada neste repositório representa recomendação agronômica validada.
- Os intervalos de validação (por exemplo, umidade do solo entre 0 e 100) são limites técnicos do protótipo, não faixas agronômicas.
- Nesta etapa **não há** agente Bayesiano, agente neuro-simbólico, coordenador, banco de dados, interface web nem integração com LLM.

## Tecnologias

- Python 3.12
- [FastAPI](https://fastapi.tiangolo.com/)
- [Pydantic](https://docs.pydantic.dev/) v2
- pytest e httpx (testes)

## Pré-requisitos

- Python 3.12 instalado (no Windows, o launcher `py -3.12`).
- Windows PowerShell.

## Ambiente virtual e dependências

Criação do ambiente (apenas na primeira vez):

```powershell
py -3.12 -m venv .venv
```

Ativação do ambiente virtual:

```powershell
.\.venv\Scripts\Activate.ps1
```

Instalação das dependências:

```powershell
python -m pip install -r requirements.txt
```

## Iniciar a API

```powershell
fastapi dev app/main.py
```

A API ficará disponível em `http://127.0.0.1:8000`.

## Documentação interativa

Com a API em execução:

- Swagger UI: http://127.0.0.1:8000/docs
- ReDoc: http://127.0.0.1:8000/redoc

## Endpoints

### `GET /health`

Verifica se a API está em execução. Retorna HTTP `200`:

```json
{ "status": "ok" }
```

### `POST /cases/validate`

Valida a estrutura e os valores de um caso agrícola. **Não realiza diagnóstico agrícola.**

Campos:

| Campo | Tipo | Regra |
|---|---|---|
| `case_id` | string | Obrigatório e não vazio |
| `crop` | string | Somente `tomateiro` |
| `soil_moisture` | número | Entre 0 e 100 |
| `temperature` | número | Entre -10 e 60 |
| `days_since_last_irrigation` | inteiro | Maior ou igual a 0 |
| `nutritional_indicator` | string | `baixo`, `normal`, `alto` ou `desconhecido` |
| `insects_observed` | booleano | Opcional, padrão `false` |
| `spots_observed` | booleano | Opcional, padrão `false` |

A validação é estrita: campos desconhecidos são rejeitados e valores não são convertidos silenciosamente (por exemplo, `"true"` não é aceito como booleano).

Exemplo de requisição:

```powershell
curl.exe -X POST http://127.0.0.1:8000/cases/validate `
  -H "Content-Type: application/json" `
  -d '{\"case_id\":\"CASE-001\",\"crop\":\"tomateiro\",\"soil_moisture\":25,\"temperature\":32,\"days_since_last_irrigation\":4,\"nutritional_indicator\":\"normal\",\"insects_observed\":false,\"spots_observed\":false}'
```

Resposta para entrada válida (HTTP `200`):

```json
{
  "valid": true,
  "message": "Caso validado com sucesso.",
  "case": {
    "case_id": "CASE-001",
    "crop": "tomateiro",
    "soil_moisture": 25.0,
    "temperature": 32.0,
    "days_since_last_irrigation": 4,
    "nutritional_indicator": "normal",
    "insects_observed": false,
    "spots_observed": false
  }
}
```

Entradas inválidas retornam HTTP `422`, com os detalhes do erro no formato padrão do FastAPI.

## Dataset sintético

O arquivo `data/tomato_cases.json` é um dataset de **avaliação** com **200 casos de tomateiro** (40 por classe), gerado em Python com semente fixa. Ele servirá para desenvolver e comparar os agentes das próximas sprints.

> **Atenção:** os dados são artificiais. As regras de geração e os rótulos **não foram validados agronomicamente** e não constituem diagnóstico nem recomendação. O rótulo `expected_class` é definido pelo próprio gerador, não é uma verdade agronômica independente. Resultados altos neste dataset indicam reconhecimento dos padrões do gerador, não desempenho em lavouras reais.

### Classes

| Classe | Significado (categoria experimental sintética) |
|---|---|
| `H0` | Sem estresse identificado |
| `H1` | Indicadores de estresse hídrico |
| `H2` | Indicadores de estresse térmico |
| `H3` | Indicadores de possível deficiência nutricional |
| `H4` | Indicadores de possível estresse biótico |

Cada classe tem indicadores **predominantes, mas não exclusivos**: os casos são amostrados de distribuições probabilísticas que se sobrepõem, com exceções e co-ocorrência de sinais. Os detalhes estão em [docs/dataset_sintetico.md](docs/dataset_sintetico.md).

### Campos e formato

Cada caso contém os campos de `AgriculturalCase` (descritos em `POST /cases/validate`) mais o campo `expected_class` (`H0` a `H4`), usado só para avaliação.

```json
{
  "metadata": {
    "dataset_name": "tomato_cases",
    "version": "1.0",
    "seed": 42,
    "total_cases": 200,
    "cases_per_class": 40,
    "crop": "tomateiro",
    "synthetic": true,
    "disclaimer": "..."
  },
  "cases": [
    {
      "case_id": "CASE-0001",
      "crop": "tomateiro",
      "soil_moisture": 62.6,
      "temperature": 23.1,
      "days_since_last_irrigation": 1,
      "nutritional_indicator": "baixo",
      "insects_observed": false,
      "spots_observed": false,
      "expected_class": "H3"
    }
  ]
}
```

Os casos são embaralhados antes de receberem os IDs; nem a posição nem o `case_id` indicam a classe.

### Separação entre atributos e rótulo

`expected_class` **não** faz parte de `AgriculturalCase` nem do contrato da API (`POST /cases/validate` o rejeita com HTTP `422`). O rótulo existe no modelo `LabeledCase` (`app/models/dataset.py`), que herda de `AgriculturalCase`. O método `to_input_case()` devolve apenas os atributos, sem o rótulo. O rótulo nunca deve ser enviado aos agentes nem usado como atributo preditor.

### Gerar o dataset

A semente padrão é **42**. Com o ambiente virtual ativado:

```powershell
python -m app.data.generator
```

O comando cria ou atualiza `data/tomato_cases.json` e mostra o caminho, o total de casos, a semente e a contagem por classe. Para personalizar:

```powershell
python -m app.data.generator --seed 7 --cases-per-class 10
```

> Com parâmetros diferentes do padrão, o arquivo `data/tomato_cases.json` também é sobrescrito. Para restaurar o dataset de referência, execute o comando sem argumentos.

A mesma semente produz exatamente o mesmo arquivo, para a mesma versão do gerador e do Python. Uso em Python:

```python
from app.data.generator import generate_dataset, load_dataset, DEFAULT_OUTPUT_PATH

dataset = generate_dataset(n_per_class=40, seed=42)  # gera em memória
dataset = load_dataset(DEFAULT_OUTPUT_PATH)          # carrega e valida o JSON
for case in dataset.cases:
    features = case.to_input_case()  # sem expected_class
    label = case.expected_class      # somente para avaliação
```

## Agente simbólico

O agente simbólico aplica **regras explícitas e determinísticas** a um caso agrícola (`AgriculturalCase`) e retorna as evidências de cada regra ativada, associadas às hipóteses H0 a H4 (mesmo significado das classes do dataset). Ele não calcula probabilidades, não usa aprendizado de máquina nem LLM, e **não está exposto na API** nesta etapa.

> **Atenção:** os limiares são artificiais, definidos para o experimento acadêmico, e não foram validados agronomicamente. O resultado não é diagnóstico agronômico. Uma hipótese com evidência significa apenas que uma regra foi ativada.

| ID da regra | Hipótese | Condição |
|---|---|---|
| `RULE_WATER_001` | H1 | `soil_moisture < 30` **E** `days_since_last_irrigation >= 3` |
| `RULE_THERMAL_001` | H2 | `temperature > 35` |
| `RULE_NUTRITION_001` | H3 | `nutritional_indicator == "baixo"` |
| `RULE_BIOTIC_001` | H4 | `insects_observed` **OU** `spots_observed` |
| `RULE_BASELINE_001` | H0 | nenhuma das quatro regras anteriores foi ativada |

Várias regras podem ser ativadas no mesmo caso. H0 aparece somente sozinha e não afirma que a planta está saudável. Os limiares ficam centralizados em `app/agents/symbolic/thresholds.py`.

```python
from app.agents.symbolic import SymbolicAgent
from app.models.case import AgriculturalCase

case = AgriculturalCase(
    case_id="CASE-001", crop="tomateiro", soil_moisture=25, temperature=38,
    days_since_last_irrigation=4, nutritional_indicator="normal", insects_observed=True,
)
result = SymbolicAgent().analyze(case)

result.hypotheses       # ['H1', 'H2', 'H4']
result.triggered_rules  # ['RULE_WATER_001', 'RULE_THERMAL_001', 'RULE_BIOTIC_001']
result.evidences[0]     # rule_id, hypothesis, description e observed_values
```

Para interpretar o resultado, leia `evidences`: cada item identifica a regra, a hipótese e os valores do caso que justificaram a ativação (`observed_values`). O agente só aceita `AgriculturalCase`; casos do dataset devem passar por `to_input_case()`, que remove `expected_class`. Mais detalhes, formato do resultado e limitações em [docs/agente_simbolico.md](docs/agente_simbolico.md).

## Testes

```powershell
python -m pytest -v
```

Os testes cobrem a API (`tests/test_api.py`), o dataset (`tests/test_dataset.py`) e o agente simbólico (`tests/test_symbolic_agent.py` e, com os 200 casos do dataset, `tests/test_symbolic_agent_dataset.py`).

## Próximas sprints

Já implementados: fundação da API e validação de casos (Sprint 1), geração do dataset sintético (Sprint 2) e agente simbólico (Sprint 3).

Ainda **não implementados**:

- Agente Bayesiano, baseado em rede Bayesiana (próxima etapa).
- Agente neuro-simbólico, combinando aprendizado de máquina e regras simbólicas.
- Coordenador que integra os resultados dos agentes e os expõe pela API.
- Uso de LLM (somente na última fase) para extrair informações de descrições em linguagem natural e explicar resultados já calculados, sem alterar regras, probabilidades ou resultados dos agentes.
