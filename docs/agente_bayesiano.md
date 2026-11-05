# Agente Bayesiano

O agente Bayesiano é a segunda abordagem do AgroDecision. Ele estima a **probabilidade de cada hipótese (H0 a H4)** para um caso agrícola usando uma Rede Bayesiana implementada com [pgmpy](https://pgmpy.org/) 1.1.2.

> [!IMPORTANT]
> As probabilidades **não são estimativas agronômicas reais**. Elas vêm de uma rede treinada com um dataset **sintético**, cujos rótulos foram definidos pelo próprio gerador (veja [dataset_sintetico.md](dataset_sintetico.md)). Descrevem apenas o quanto um caso se parece com os padrões desse gerador.

## O que é uma Rede Bayesiana

É um modelo probabilístico em forma de grafo acíclico dirigido. Cada nó é uma variável discreta, e cada aresta indica dependência direta. Cada nó guarda uma tabela de probabilidade condicional (CPD) dado seus pais. A inferência calcula a distribuição posterior de uma variável (aqui, a hipótese) dadas as evidências observadas, pelo teorema de Bayes.

## Estrutura escolhida

```mermaid
flowchart TD
    hypothesis --> soil_moisture
    hypothesis --> irrigation_interval
    hypothesis --> temperature
    hypothesis --> nutritional_indicator
    hypothesis --> biotic_indicators
    soil_moisture --> irrigation_interval
```

Arestas: `hypothesis → {soil_moisture, irrigation_interval, temperature, nutritional_indicator, biotic_indicators}` e `soil_moisture → irrigation_interval`.

| Nó | Estados |
|---|---|
| `hypothesis` (latente) | `H0`, `H1`, `H2`, `H3`, `H4` |
| `soil_moisture` | `baixa`, `normal`, `alta` |
| `irrigation_interval` | `recente`, `elevado` |
| `temperature` | `normal`, `elevada` |
| `nutritional_indicator` | `baixo`, `normal`, `alto`, `desconhecido` |
| `biotic_indicators` | `nenhum`, `insetos`, `manchas`, `ambos` |

Justificativa:

- Um **Naive Bayes** é a estrutura mais simples e interpretável: cada indicador depende diretamente da hipótese.
- A aresta `soil_moisture → irrigation_interval` existe porque ambos refletem a mesma condição hídrica. No dataset, o sinal hídrico altera os dois atributos juntos, inclusive em casos de outras classes (co-ocorrência). Tratá-los como independentes dado a hipótese subestimaria essa dependência.
- Temperatura, indicador nutricional e indicadores bióticos ficam condicionalmente independentes dado a hipótese. Com 200 registros, mais arestas produziriam tabelas esparsas.
- A suposição de independência condicional é uma simplificação: a rede pode ser **excessivamente confiante** quando vários indicadores concordam.

O nó `hypothesis` é a raiz. Os indicadores observáveis são a evidência na inferência. O rótulo nunca é evidência.

## Discretização

Implementada em [`discretizer.py`](../app/agents/bayesian/discretizer.py), com limiares centralizados em [`thresholds.py`](../app/agents/bayesian/thresholds.py).

| Variável | Regra |
|---|---|
| Umidade do solo | `baixa` < 30; `normal` entre 30 e 70 (inclusive); `alta` > 70 |
| Temperatura | `normal` ≤ 35; `elevada` > 35 |
| Intervalo desde a irrigação | `recente` de 0 a 2 dias; `elevado` ≥ 3 dias |
| Indicador nutricional | usado diretamente (`baixo`, `normal`, `alto`, `desconhecido`) |
| Insetos e manchas | `nenhum`, `insetos`, `manchas` ou `ambos` |

Os limiares são artificiais, destinados ao experimento. Coincidem em valor com alguns limiares do agente simbólico, mas são **independentes** deles: cada agente mantém os seus. A mesma função discretiza os casos no treinamento e na inferência.

`desconhecido` é um estado próprio do indicador nutricional; ele não é tratado como `baixo` nem como `normal`.

## Treinamento

Código em [`trainer.py`](../app/agents/bayesian/trainer.py).

1. Recebe os casos rotulados do dataset (`LabeledCase`).
2. Discretiza os atributos e usa `expected_class` como valor do nó `hypothesis`. **Este é o único ponto do agente em que o rótulo é lido.**
3. Estima as CPDs com `DiscreteBayesianEstimator` (pgmpy 1.1.2; sucessor do `BayesianEstimator`, que está descontinuado nessa versão) e prior **BDeu**, com `equivalent_sample_size = 5`.
4. Valida a rede (`check_model`) e a devolve.

O treinamento é determinístico: não há amostragem aleatória, e a mesma entrada produz as mesmas tabelas, independentemente da ordem dos registros.

### Suavização

O prior BDeu (Bayesian Dirichlet equivalent uniform) soma a cada contagem um pseudo-contador de `5 / (nº de estados do nó × combinações dos pais)`. Escolhi esse estimador por ser o padrão do pgmpy para parâmetros Bayesianos, por não depender de parâmetros por tabela e porque a suavização total é pequena frente aos 200 casos: ela quase não altera combinações bem observadas e apenas impede probabilidades zero em combinações não vistas (por exemplo, `nutritional_indicator = alto` com `H1`). Um zero faria uma única observação rara eliminar uma hipótese por completo. O valor 5 é um valor inicial, sem ajuste fino. A sensibilidade a ele pode ser estudada na sprint de avaliação.

## Inferência

Código em [`agent.py`](../app/agents/bayesian/agent.py).

```python
from app.agents.bayesian import BayesianAgent, train_network
from app.data.generator import DEFAULT_OUTPUT_PATH, load_dataset
from app.models.case import AgriculturalCase

dataset = load_dataset(DEFAULT_OUTPUT_PATH)
model = train_network(dataset.cases)        # treinamento (uma vez)
agent = BayesianAgent(model)                # origem do modelo explícita

case = AgriculturalCase(
    case_id="CASE-001", crop="tomateiro", soil_moisture=20, temperature=25,
    days_since_last_irrigation=6, nutritional_indicator="normal",
)
result = agent.analyze(case)
print(result.most_likely_hypothesis)        # H1
```

- O agente não lê arquivos, não treina na chamada de `analyze()` e não depende do FastAPI nem do agente simbólico.
- `analyze()` aceita **somente** `AgriculturalCase`. Um `LabeledCase` é rejeitado com `TypeError`; para casos do dataset use `to_input_case()`.
- O mecanismo de inferência (`VariableElimination`) é criado uma vez por instância.
- A origem do modelo é sempre explícita; nada é treinado ou lido na importação do módulo.

## Resposta (`BayesianResult`)

Definida em [`app/models/agent.py`](../app/models/agent.py).

| Campo | Descrição |
|---|---|
| `agent_name`, `agent_version` | `bayesian` e a versão da implementação |
| `case_id` | Identificador do caso |
| `hypotheses` | As cinco hipóteses com `probability`, em ordem decrescente (empates desfeitos pela ordem H0 a H4) |
| `most_likely_hypothesis` | Primeira hipótese da lista |
| `observed_states` | Estados discretos fornecidos à rede como evidência (rastreabilidade) |

O modelo valida que as cinco hipóteses aparecem uma vez, que cada probabilidade está em [0, 1], que a soma é 1 (tolerância 1e-6), a ordenação e a consistência de `most_likely_hypothesis`. Não há confiança inventada: os valores vêm exclusivamente da inferência.

Exemplo real (caso com umidade 20 e 6 dias sem irrigação; demais atributos normais):

```json
{
  "agent_name": "bayesian",
  "agent_version": "1.0.0",
  "case_id": "J",
  "hypotheses": [
    {"hypothesis": "H1", "probability": 0.9600712883525095},
    {"hypothesis": "H2", "probability": 0.024412872287115302},
    {"hypothesis": "H4", "probability": 0.00847816979160944},
    {"hypothesis": "H0", "probability": 0.006127206014789744},
    {"hypothesis": "H3", "probability": 0.0009104635539757918}
  ],
  "most_likely_hypothesis": "H1",
  "observed_states": {
    "soil_moisture": "baixa",
    "irrigation_interval": "elevado",
    "temperature": "normal",
    "nutritional_indicator": "normal",
    "biotic_indicators": "nenhum"
  }
}
```

## Avaliação exploratória

```powershell
python -m app.evaluation.bayesian_exploratory
```

O script (separado da lógica do agente) treina a rede com o dataset padrão e a executa sobre os mesmos 200 casos.

> [!WARNING]
> Os dados de avaliação são **os mesmos do treinamento**, sem divisão treino/teste. Os números abaixo **não são métricas de generalização**; mostram apenas como a rede se comporta sobre o dataset sintético. Uma avaliação com divisão independente fica para uma sprint específica.

Resultado com o dataset padrão (semente 42):

- Acurácia exploratória: 0,735 (147 de 200).
- Hipótese mais provável: H0 = 62, H1 = 33, H2 = 30, H3 = 40, H4 = 35.

Matriz de confusão exploratória (linhas: classe esperada; colunas: hipótese mais provável):

| esperada \ predita | H0 | H1 | H2 | H3 | H4 |
|---|---|---|---|---|---|
| H0 | 33 | 1 | 0 | 3 | 3 |
| H1 | 6 | 30 | 0 | 1 | 3 |
| H2 | 9 | 1 | 27 | 3 | 0 |
| H3 | 11 | 0 | 1 | 28 | 0 |
| H4 | 3 | 1 | 2 | 5 | 29 |

Probabilidade média por classe esperada:

| esperada \ predita | H0 | H1 | H2 | H3 | H4 |
|---|---|---|---|---|---|
| H0 | 0,50 | 0,06 | 0,14 | 0,17 | 0,12 |
| H1 | 0,08 | 0,76 | 0,03 | 0,05 | 0,09 |
| H2 | 0,15 | 0,04 | 0,63 | 0,12 | 0,06 |
| H3 | 0,23 | 0,01 | 0,10 | 0,55 | 0,11 |
| H4 | 0,11 | 0,08 | 0,09 | 0,14 | 0,58 |

A rede tende a atribuir H0 a casos de outras classes cujo sinal característico não aparece (por exemplo, H3 sem indicador nutricional baixo). Isso reflete o desenho do gerador: em cada classe, o sinal falha em parte dos casos.

## Limitações

- Os parâmetros foram estimados de dados sintéticos; as probabilidades refletem o gerador, não a realidade agronômica.
- A discretização perde informação (por exemplo, 29,9 e 30,0 de umidade caem em estados distintos).
- Com a independência condicional da estrutura Naive Bayes, a rede pode superestimar a confiança quando há indicadores convergentes.
- Há apenas 200 registros; as tabelas com mais pais (`irrigation_interval`) têm poucos exemplos por combinação.
- A avaliação exploratória usa os dados de treinamento.
- O agente trata cada caso isoladamente e não usa dados ausentes: o único valor "desconhecido" é o indicador nutricional, tratado como estado próprio.

## Dependências e testes

`pgmpy==1.1.2` e `pandas==3.1.0` (usado diretamente para montar os dados de treinamento) estão em `requirements.txt`. O pgmpy traz como dependências transitivas, entre outras, `numpy`, `scipy`, `networkx` e `scikit-learn`. A importação do pgmpy emite um `FutureWarning` sobre `StructureScore`, sem efeito neste projeto.

```powershell
python -m pytest -v
python -m pytest tests/test_bayesian_discretizer.py tests/test_bayesian_network_trainer.py tests/test_bayesian_agent.py -v
```
