# AgroDecision

Protótipo acadêmico de apoio à decisão no monitoramento de culturas agrícolas. A cultura escolhida para o experimento é o **tomateiro**.

O objetivo do projeto é comparar abordagens de análise sobre casos agrícolas sintéticos. O estado atual cobre a fundação do projeto (Sprint 1: API que valida a estrutura e os valores de entrada dos casos), a geração do dataset sintético de avaliação (Sprint 2), o agente simbólico (Sprint 3), o agente Bayesiano (Sprint 4), o agente neuro-simbólico (Sprint 5), a avaliação experimental comparativa dos três agentes (Sprint 6), o coordenador geral, que expõe os agentes pela API (Sprint 7), a interface web (Sprint 8), a integração com um LLM local (Sprint 9) e o quarto agente, baseado em LLM, com o neuro-simbólico de relatos e o teste de ablação (Sprint 10).

## Escopo experimental e limitações

- Projeto acadêmico e experimental.
- Os dados, rótulos e regras serão **sintéticos**, gerados em Python.
- Nada neste repositório representa recomendação agronômica validada.
- Os intervalos de validação (por exemplo, umidade do solo entre 0 e 100) são limites técnicos do protótipo, não faixas agronômicas.
- **Não há** banco de dados nem autenticação.
- O agente LLM dá uma opinião ao lado dos demais, mas não define a hipótese final, e a análise pelo formulário não depende dele.

## Tecnologias

- Python 3.12
- [FastAPI](https://fastapi.tiangolo.com/)
- [Pydantic](https://docs.pydantic.dev/) v2
- pytest e httpx (testes)
- [pgmpy](https://pgmpy.org/) e pandas (agente Bayesiano)
- React, TypeScript e [Vite](https://vite.dev/) (interface web, em `frontend/`)
- [Ollama](https://ollama.com/) com `qwen3:4b` (LLM local, opcional)
- Vitest, Testing Library e axe-core (testes da interface)

## Pré-requisitos

- Git.
- Python 3.12 instalado (no Windows, o launcher `py -3.12`).
- Windows PowerShell.
- Node.js 20.19 ou superior (somente para a interface web).
- Ollama (opcional, somente para o relato textual e a explicação).

## Obter o código

```powershell
git clone https://github.com/PedroAugustoACT/AgroDecision.git
cd AgroDecision
```

Os comandos das seções seguintes são executados na pasta `AgroDecision`.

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

A API ficará disponível em `http://127.0.0.1:8000`. Na inicialização, a aplicação carrega o dataset sintético e treina a Rede Bayesiana uma única vez; se isso falhar, o erro vai para o log do servidor e as análises respondem HTTP `503`.

## Executar o sistema completo

O repositório contém dois serviços independentes, cada um em seu terminal. O Ollama é um terceiro serviço, opcional: sem ele, a análise funciona normalmente e apenas o relato textual e a explicação informam a indisponibilidade.

Preparação do LLM (apenas na primeira vez; o download exige internet e o modelo fica armazenado localmente):

```powershell
ollama --version
ollama pull qwen3:4b
ollama list
```

Inicie o Ollama, se ele ainda não estiver em execução como aplicativo ou serviço:

```powershell
ollama serve
```

Terminal 1, backend (na raiz do repositório):

```powershell
.\.venv\Scripts\Activate.ps1
fastapi dev app/main.py
```

Terminal 2, frontend:

```powershell
cd frontend
npm install
npm run dev
```

Abra `http://localhost:5173`. A URL da API é configurada por `VITE_API_BASE_URL` (veja `frontend/.env.example`). Com a API desligada, a interface abre normalmente e informa o erro ao enviar um caso.

A integração é configurada por `OLLAMA_BASE_URL`, `OLLAMA_MODEL`, `OLLAMA_TIMEOUT_SECONDS` e `OLLAMA_ENABLED` (veja `.env.example`). O executável pode ficar fora do `PATH` no Windows; a solução e os detalhes estão em [docs/llm.md](docs/llm.md).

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

### `GET /health/ready`

Verifica se os agentes foram inicializados. Retorna HTTP `200` com `{ "status": "ready" }`, ou HTTP `503` se as análises estiverem indisponíveis.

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

### Análise de casos

Todas as rotas recebem o mesmo `AgriculturalCase` de `POST /cases/validate`, com as mesmas validações; `expected_class` é rejeitado com HTTP `422`.

| Rota | Executa | Retorna |
|---|---|---|
| `POST /cases/analyze` | Os três agentes | `AgriculturalAnalysisResponse`: os três resultados, a hipótese final do agente neuro-simbólico, a concordância e a rastreabilidade |
| `POST /cases/analyze/symbolic` | Agente simbólico | Hipóteses e evidências |
| `POST /cases/analyze/bayesian` | Agente Bayesiano | Distribuição das cinco hipóteses |
| `POST /cases/analyze/neurosymbolic` | Análise híbrida | Pontuações, com os resultados dos agentes que a compõem |

> **Atenção:** os resultados são experimentais, baseados em um dataset sintético, e não constituem diagnóstico nem recomendação agronômica.

```powershell
$case = @{
    case_id = "CASE-001"; crop = "tomateiro"; soil_moisture = 20; temperature = 38
    days_since_last_irrigation = 6; nutritional_indicator = "normal"
    insects_observed = $false; spots_observed = $false
} | ConvertTo-Json

Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/cases/analyze `
  -ContentType "application/json" -Body $case
```

Trecho da resposta (HTTP `200`):

```json
{
  "case_id": "CASE-001",
  "crop": "tomateiro",
  "final_hypothesis": "H2",
  "agreement": "partial_agreement"
}
```

| Código | Significado |
|---|---|
| `200` | Análise executada |
| `422` | Dados de entrada inválidos |
| `500` | Falha de um agente ou erro interno inesperado |
| `503` | Agentes não inicializados |

Respostas `500` e `503` trazem apenas `{ "detail": "..." }`; os detalhes técnicos ficam no log do servidor. Arquitetura, ciclo de inicialização, exemplos completos e limitações em [docs/coordenador_api.md](docs/coordenador_api.md).

### LLM local

| Rota | Finalidade |
|---|---|
| `POST /cases/extract` | Recebe `{"text": "..."}` (até 2000 caracteres) e devolve os campos sustentados pelo relato, com a origem de cada um. Não executa agentes |
| `POST /cases/explain` | Recebe a resposta de `POST /cases/analyze` e devolve uma explicação em texto. Não executa agentes |
| `POST /cases/analyze/llm` | Executa o agente LLM: avalia o caso contra protocolos sintéticos e justifica citando os critérios |
| `POST /cases/analyze/report` | Análise neuro-simbólica preliminar: o LLM extrai fatos de um relato, e as regras e a rede raciocinam sobre eles, mesmo com dados ausentes |
| `GET /health/llm` | Diagnóstico do Ollama e do modelo, separado de `/health/ready` |

Falhas são respondidas com `{"detail": "...", "code": "..."}`: `503` para Ollama indisponível, modelo ausente ou integração desativada, `504` para tempo limite e `502` para resposta inválida. Contratos completos em [docs/llm.md](docs/llm.md).

## Coordenador geral

O coordenador (`app/coordinator`) orquestra os agentes e consolida os resultados, sem implementar regras, inferência ou fusão, e não depende do FastAPI. Na análise completa ele executa somente o agente neuro-simbólico e reutiliza os resultados originais que esse agente preserva, de modo que cada agente roda uma única vez.

```python
from app.coordinator import build_coordinator

coordinator = build_coordinator()    # carrega o dataset e treina a rede
result = coordinator.analyze(case)   # case: AgriculturalCase
result.final_hypothesis              # hipótese do agente neuro-simbólico
result.agreement                     # concordância entre simbólico e Bayesiano
```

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

O agente simbólico aplica **regras explícitas e determinísticas** a um caso agrícola (`AgriculturalCase`) e retorna as evidências de cada regra ativada, associadas às hipóteses H0 a H4 (mesmo significado das classes do dataset). Ele não calcula probabilidades, não usa aprendizado de máquina nem LLM, e está exposto em `POST /cases/analyze/symbolic`.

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

## Agente Bayesiano

O agente Bayesiano estima a **probabilidade de cada hipótese (H0 a H4)** para um caso agrícola (`AgriculturalCase`) usando uma Rede Bayesiana construída com [pgmpy](https://pgmpy.org/). Ele funciona de forma independente do agente simbólico e está exposto em `POST /cases/analyze/bayesian`.

> **Atenção:** as probabilidades **não são estimativas agronômicas reais**. A rede é treinada com o dataset sintético, cujos rótulos foram definidos pelo gerador. Elas indicam apenas o quanto um caso se parece com os padrões do gerador.

- **Estrutura:** `hypothesis` (nó latente) → `soil_moisture`, `irrigation_interval`, `temperature`, `nutritional_indicator` e `biotic_indicators`, mais a aresta `soil_moisture → irrigation_interval`.
- **Discretização:** umidade (`baixa` < 30, `normal` 30 a 70, `alta` > 70), temperatura (`normal` ≤ 35, `elevada` > 35), intervalo de irrigação (`recente` 0 a 2 dias, `elevado` ≥ 3), indicador nutricional (estados originais) e indicadores bióticos (`nenhum`, `insetos`, `manchas`, `ambos`). Os limiares são artificiais e ficam em `app/agents/bayesian/thresholds.py`.
- **Treinamento:** `BayesianEstimator` com prior BDeu (`equivalent_sample_size = 5`), que suaviza as tabelas e evita probabilidade zero. O rótulo `expected_class` só é lido no treinamento, nunca na inferência.

```python
from app.agents.bayesian import BayesianAgent, train_network
from app.data.generator import DEFAULT_OUTPUT_PATH, load_dataset
from app.models.case import AgriculturalCase

dataset = load_dataset(DEFAULT_OUTPUT_PATH)
agent = BayesianAgent(train_network(dataset.cases))  # treina uma vez; origem explícita

case = AgriculturalCase(
    case_id="CASE-001", crop="tomateiro", soil_moisture=20, temperature=25,
    days_since_last_irrigation=6, nutritional_indicator="normal",
)
result = agent.analyze(case)

result.most_likely_hypothesis  # 'H1'
result.hypotheses              # as cinco hipóteses, da mais para a menos provável
result.observed_states         # estados discretos usados como evidência
```

A resposta (`BayesianResult`) traz as cinco hipóteses em ordem decrescente de probabilidade (soma igual a 1), a hipótese mais provável e os estados observados. O agente só aceita `AgriculturalCase`; casos do dataset devem passar por `to_input_case()`.

Avaliação exploratória (usa **os mesmos dados do treinamento**, não mede generalização):

```powershell
python -m app.evaluation.bayesian_exploratory
```

Detalhes do modelo, suavização, formato da resposta, resultados e limitações em [docs/agente_bayesiano.md](docs/agente_bayesiano.md).

## Agente neuro-simbólico

O agente neuro-simbólico **integra** os agentes simbólico e Bayesiano: executa os dois sobre o mesmo `AgriculturalCase` e combina as regras ativadas com as probabilidades da rede em uma única distribuição de pontuações. É uma integração híbrida explícita e determinística, **sem redes neurais e sem LLM**, e está exposta em `POST /cases/analyze/neurosymbolic`.

> **Atenção:** dados, limiares e pesos são sintéticos e não foram validados agronomicamente. As pontuações não são diagnóstico. H0 indica apenas ausência de evidências detectadas pelas regras, não que a planta esteja saudável.

Combinação linear de opiniões: `score(h) = (1 - w) · p(h) + w · q(h)`, em que `p` é a probabilidade Bayesiana, `q` é o suporte das regras simbólicas (dividido entre as hipóteses de estresse ativadas) e `w` é o peso simbólico (padrão 0,3). Uma média, e não um produto, evita contar duas vezes a mesma informação, já que regras e rede leem os mesmos atributos. Hipóteses sem regra ativada mantêm a massa Bayesiana, e divergências entre os agentes são preservadas e sinalizadas.

```python
from app.agents.bayesian import BayesianAgent, train_network
from app.agents.neurosymbolic import FusionConfig, NeuroSymbolicAgent
from app.agents.symbolic import SymbolicAgent
from app.data.generator import DEFAULT_OUTPUT_PATH, load_dataset

dataset = load_dataset(DEFAULT_OUTPUT_PATH)
bayesian = BayesianAgent(train_network(dataset.cases))
agent = NeuroSymbolicAgent(SymbolicAgent(), bayesian)   # ou config=FusionConfig(symbolic_weight=0.3)

result = agent.analyze(case)    # case: AgriculturalCase
result.most_likely_hypothesis   # hipótese final
result.hypotheses               # cinco pontuações (soma 1), com as parcelas Bayesiana e simbólica
result.agreement                # 'agreement', 'partial_agreement' ou 'divergence'
result.symbolic_result          # resultado original do agente simbólico
result.bayesian_result          # resultado original do agente Bayesiano
result.explanation              # explicação da decisão
```

Avaliação exploratória e análise de sensibilidade ao peso (mesmos dados do treinamento da rede; não mede generalização):

```powershell
python -m app.evaluation.neurosymbolic_exploratory
```

Fórmula, pesos, tratamento de concordância e divergência, diferença em relação a abordagens com redes neurais ou LLM e limitações em [docs/agente_neurosimbolico.md](docs/agente_neurosimbolico.md).

## Avaliação experimental e comparação dos agentes

O módulo `app/evaluation` executa a **avaliação experimental e comparativa** dos três agentes sobre os 200 casos sintéticos usando **validação cruzada estratificada com 5 folds** (semente fixa `42`), sem vazamento de `expected_class` durante o treinamento ou a inferência:

- Em cada fold, a rede Bayesiana é treinada exclusivamente com os 160 casos de treinamento (32 por classe) e os três agentes são avaliados sobre os mesmos 40 casos de avaliação (8 por classe) convertidos em `AgriculturalCase`.
- O agente simbólico é avaliado tanto em seu formato nativo **multirrótulo** (VP/FP/FN/VN binários por hipótese, micro/macro F1, *hit rate* e *subset accuracy*) quanto por **conversão determinística top-1** (`rule_order`, com análise de sensibilidade para `reverse_rule_order` e desempate uniforme).
- São gerados métricas gerais (Macro F1 como métrica principal, acurácia, precisão macro, revocação macro e acurácia balanceada), métricas por classe (`H0` a `H4`), matrizes de confusão, análise de erros e divergências, testes estatísticos exploratórios (McNemar exato e bootstrap pareado) e gráficos SVG reproduzíveis.

Para executar a avaliação completa a partir da raiz do projeto:

```powershell
python -m app.evaluation.runner
```

Os artefatos tabulares (`.csv`), estruturados (`.json`), relatório (`.md`) e gráficos (`.svg`) são salvos em `data/evaluation/`. A metodologia detalhada, os resultados e as limitações estão em [docs/avaliacao_experimental.md](docs/avaliacao_experimental.md).

## Teste de ablação

Mede o que muda quando cada agente é removido, sem vazamento: cada caso é avaliado com uma rede treinada sem ele. Exige o Ollama e leva cerca de 40 minutos.

```powershell
python -m app.evaluation.ablation
```

Resultados em `data/ablation/` e análise em [docs/ablacao.md](docs/ablacao.md).

## Base de casos curados

`data/curated_cases.json` traz 17 casos escritos à mão, separados em fáceis, ambíguos e com dados faltantes. Cada caso vem com o gabarito tirado dos protocolos e com um relato em texto livre. Três casos têm discordância prevista entre os agentes. Os protocolos usados são **sintéticos**: foram escritos pelo autor a partir das regras do agente simbólico e não têm fonte agronômica externa.

```powershell
python -m app.evaluation.curated_cases          # regras, rede e neuro-simbólico
python -m app.evaluation.curated_cases --llm    # inclui os agentes com LLM (Ollama)
python -m app.evaluation.curated_ablation       # ablação nos 17 casos (Ollama)
```

Resultados em `data/curated_evaluation/`, com a análise da base em [docs/base_de_casos.md](docs/base_de_casos.md) e a da ablação em [docs/ablacao.md](docs/ablacao.md#ablação-na-base-de-casos-curados).

## Interface web

A interface em `frontend/` permite preencher um caso, enviá-lo à API e comparar os resultados dos três agentes, sem nenhuma regra de análise própria. Os resultados vêm de `POST /cases/analyze`; o preenchimento por relato e a explicação usam as rotas do LLM local.

> **Atenção:** a interface apresenta resultados experimentais sobre dados sintéticos. Ela não fornece diagnóstico nem recomendação agronômica e não substitui a avaliação técnica.

| Rota | Tela |
|---|---|
| `/` | Apresentação do sistema, dos quatro agentes e dos recursos de linguagem natural |
| `/analise` | Formulário do caso, com validação antes do envio preenchimento manual ou assistido por relato textual e análise neuro-simbólica preliminar do relato |
| `/resultados` | Resultado neuro-simbólico, evidências simbólicas, probabilidades Bayesianas, agente LLM sob demanda, comparação entre agentes, rastreabilidade, aviso experimental e explicação sob demanda |

A acessibilidade segue a meta da WCAG 2.2 AA, com verificações automatizadas e em navegador. A conformidade não está declarada, pois a verificação com leitor de tela ainda está pendente. Estrutura, decisões, tratamento de erros, recursos de acessibilidade, verificações e limitações em [docs/frontend.md](docs/frontend.md).

## Testes

Backend:

```powershell
python -m pytest -v
```

Frontend (não depende do backend em execução):

```powershell
cd frontend
npm test
npm run typecheck
npm run lint
npm run build
```

Os testes do backend cobrem a API (`tests/test_api.py`, `tests/test_api_analysis.py` e `tests/test_cors.py`), o coordenador (`tests/test_coordinator.py`), o dataset (`tests/test_dataset.py`), o agente simbólico (`tests/test_symbolic_agent.py` e `tests/test_symbolic_agent_dataset.py`), o agente Bayesiano (`tests/test_bayesian_discretizer.py`, `tests/test_bayesian_network_trainer.py` e `tests/test_bayesian_agent.py`), o agente neuro-simbólico (`tests/test_neurosymbolic_agent.py`), a avaliação experimental (`tests/test_evaluation_cross_validation.py`, `tests/test_evaluation_metrics.py`, `tests/test_evaluation_symbolic_top1.py` e `tests/test_evaluation_runner.py`) a integração com o LLM (`tests/test_llm_*.py`), os agentes que usam LLM (`tests/test_agents_with_llm.py`), a ablação (`tests/test_ablation.py`), a base de casos curados (`tests/test_curated_cases.py`) e a ablação nessa base (`tests/test_curated_ablation.py`).

Os testes comuns não dependem do Ollama: a comunicação HTTP é simulada. Os testes com o modelo real são opcionais e não baixam nada:

```powershell
$env:RUN_OLLAMA_TESTS = "1"; python -m pytest tests/test_llm_ollama_integration.py -v
```

## Histórico e próximas sprints

Já implementados: fundação da API e validação de casos (Sprint 1), geração do dataset sintético (Sprint 2), agente simbólico (Sprint 3), agente Bayesiano (Sprint 4), agente neuro-simbólico como integração híbrida dos dois anteriores (Sprint 5), avaliação experimental comparativa dos agentes (Sprint 6), coordenador geral com exposição na API (Sprint 7), interface web (Sprint 8), integração com LLM local (Sprint 9) e agente LLM, neuro-simbólico de relatos e ablação (Sprint 10).

### Sprint 8: interface web

A ordem original foi invertida: a interface veio antes da integração com LLM, que passou a ser a Sprint 9.

- **Objetivo:** permitir o uso do sistema por uma interface gráfica que consome a API existente.
- **Tecnologias:** React, TypeScript, Vite, React Router, CSS Modules, Vitest, Testing Library, axe-core e oxlint.
- **Monorepo:** o frontend foi criado em `frontend/`. Backend, testes, dados e documentação permaneceram em seus diretórios.
- **Telas:** início, formulário de análise e resultados, com os blocos neuro-simbólico, simbólico, Bayesiano, comparação, rastreabilidade e aviso experimental.
- **Integração:** somente `POST /cases/analyze`, com conferência do contrato em tempo de execução e tratamento de `422`, `500`, `503`, indisponibilidade, falha de rede e resposta incompatível.
- **Mudança no backend:** apenas `CORSMiddleware` em `app/main.py`, restrito às origens de desenvolvimento do Vite, com testes em `tests/test_cors.py`. Regras, rede Bayesiana, fusão, dataset e resultados experimentais não foram alterados.
- **Decisões:** sem Recharts (tabelas com barras em CSS), pontuação em decimal para não sugerir probabilidade calibrada, nenhum top-1 atribuído ao agente simbólico e estado somente em memória.
- **Acessibilidade:** meta WCAG 2.2 AA, com HTML semântico, foco gerenciado entre páginas, resumo de erros, regiões `aria-live`, alternativas textuais e reflow até 320 px. A conformidade não está declarada.
- **Testes executados:** 123 testes no frontend e 479 no backend, todos aprovados, além de verificação de tipos, linter e build de produção sem erros. No Chrome, com o backend real, o `axe-core` não encontrou violações em 1280 px e 320 px, e foram verificados o fluxo completo, o teclado e a falha de conexão.
- **Limitações:** verificação com leitor de tela pendente; um `500` inesperado (fora das falhas de agente) chega ao navegador sem CORS e aparece como erro de rede; sem persistência entre recargas; CORS somente para desenvolvimento local.

Detalhes em [docs/frontend.md](docs/frontend.md).

### Sprint 9: integração com LLM local (Ollama)

Última sprint de implementação funcional prevista.

- **Objetivo:** extrair dados de relatos textuais e explicar em linguagem natural os resultados dos agentes, sem que o LLM participe da decisão.
- **Modelo:** `qwen3:4b` (Q4_K_M) no Ollama 0.40.15, executado localmente pela API HTTP nativa, com `httpx`. Sem API comercial, chave, LangChain ou frameworks de agentes.
- **Arquitetura:** nova camada `app/llm/`, independente dos agentes e do coordenador. Criar o serviço não contata o Ollama, e `/health/ready` não depende dele.
- **Configuração:** `OLLAMA_BASE_URL`, `OLLAMA_MODEL`, `OLLAMA_TIMEOUT_SECONDS` e `OLLAMA_ENABLED`, em `.env.example`. Endereços fora do loopback e modelos `*-cloud` são recusados, para que os relatos não saiam da máquina.
- **Endpoints:** `POST /cases/extract`, `POST /cases/explain` e `GET /health/llm`, com falhas identificadas por `code`.
- **Extração:** todo valor precisa de um trecho literal do relato que o sustente. O backend descarta o que não for sustentado e sinaliza o campo como pendente; ausência continua `null`, nunca `false` nem zero.
- **Explicação:** recebe a análise pronta, sem executar agentes. O backend confere números, regras, hipóteses, relação entre agentes e termos de certeza contra os resultados, e acrescenta as limitações e a diferença entre hipótese final e Bayesiana sem depender do modelo.
- **Fluxo de confirmação:** relato, extração, revisão e correção dos campos, confirmação dos pendentes e envio pelo fluxo de sempre, a `POST /cases/analyze`. A extração nunca executa a análise. O formulário manual não mudou.
- **Interface:** origem de cada campo em texto, grupos Sim/Não para observações não informadas, seção de explicação sob demanda e mensagens próprias para cada falha.
- **Mudanças no backend existente:** rotas e tratamento de erros, criação opcional do serviço no `lifespan` e aliases de tipo em `app/models/case.py`, sem mudança de validação. Regras, rede Bayesiana, fusão, pesos, dataset e resultados experimentais não foram alterados, e nenhum arquivo de `app/agents/` ou `app/coordinator/` foi modificado.
- **Testes executados:** 675 aprovados no backend (479 anteriores e 196 novos, com Ollama simulado) e 201 no frontend (123 anteriores, 1 ampliado no contraste e 77 novos, com `fetch` simulado), além de verificação de tipos, linter e build de produção sem erros. Os 3 testes opcionais foram aprovados com o `qwen3:4b` real. No Chrome, com API e modelo reais, o fluxo completo funcionou e o `axe-core` não encontrou violações em 1280 px e 320 px.
- **Avaliação exploratória (dados sintéticos):** em 24 relatos, 31 de 34 valores corretos, 110 de 110 ausências preservadas, nenhum valor inventado na execução final e 3 valores perdidos, todos sinalizados como pendentes. A primeira execução revelou 2 campos inventados por instrução embutida no relato, o que levou a uma nova verificação. Nove explicações de análises reais foram aceitas na primeira tentativa. Os números são otimistas e não medem eficácia real.
- **Limitações:** verificações heurísticas, observações combinadas em uma frase são frequentemente perdidas, explicações fiéis, mas pouco didáticas, e respostas que levam dezenas de segundos em CPU. Verificações manuais com leitor de tela, zoom real, alto contraste e outros navegadores continuam pendentes, e a conformidade WCAG não está declarada.

**Restrições preservadas.** O LLM não altera regras, probabilidades ou pontuações, não escolhe nem substitui a hipótese final, não executa inferências agronômicas, não cria evidências e não apresenta resultados experimentais como diagnósticos validados.

Detalhes em [docs/llm.md](docs/llm.md) e [docs/frontend.md](docs/frontend.md).

### Sprint 10: agente LLM, neuro-simbólico de relatos e ablação

A comparação com o enunciado do projeto mostrou que a Sprint 9 não bastava: o enunciado exige quatro agentes, um neuro-simbólico que combine de fato os dois mundos e um teste de ablação. Esta sprint revê a decisão da Sprint 9 de que o LLM não seria um agente.

- **Agente LLM:** `app/agents/llm/`, com protocolos fictícios em `data/protocols/`. Avalia cada critério, e a hipótese é derivada do critério atendido, com a citação conferida pelo backend. É uma opinião ao lado das demais e não define a hipótese final.
- **Neuro-simbólico de relatos:** o LLM extrai fatos, `grounding.py` valida, as regras existentes operam em três valores (ativada, não ativada ou indeterminada) e a rede marginaliza o que falta. A fusão é a mesma. Com todos os fatos conhecidos, o resultado é idêntico ao da fusão atual nos 200 casos.
- **Coordenação:** `POST /cases/analyze/llm` e `POST /cases/analyze/report` passam pelo coordenador. `POST /cases/analyze` não chama o LLM e continua funcionando sem o Ollama.
- **Ablação:** em 50 casos com LLM real, o sistema completo teve acurácia 0,64; sem o Bayesiano, 0,70; sem a integração, 0,68; o agente LLM sozinho, 0,46. Sem as regras, a resposta não mudou, pois a fusão só altera a hipótese da rede em 4 dos 200 casos. As diferenças são exploratórias e, exceto a do agente LLM isolado, não conclusivas.
- **Alterações em código existente:** `analyze_partial` no agente Bayesiano, agentes opcionais no coordenador e na fábrica. Regras, fusão, pesos, topologia e parâmetros da rede, dataset e resultados experimentais não mudaram.
- **Interface:** tela inicial com os quatro agentes, bloco do agente LLM, linha na comparação e análise preliminar do relato.
- **Testes executados:** 742 aprovados no backend e 223 no frontend, com LLM simulado, além de verificação de tipos, linter e build sem erros. 5 testes opcionais aprovados com o `qwen3:4b` real. No Chrome, com API e modelo reais, os novos fluxos funcionaram e o `axe-core` não encontrou violações em 1280 px e 320 px.
- **Limitações:** o agente LLM errou mais da metade dos casos da ablação, os protocolos repetem os critérios das regras, os relatos da ablação são simples, e a análise pelo formulário continua sem etapa neural. O enunciado cita recomendações educacionais no exemplo de Saúde; o projeto segue sem nenhuma recomendação, ponto ainda a confirmar com o professor.

Detalhes em [docs/llm.md](docs/llm.md), [docs/agente_neurosimbolico.md](docs/agente_neurosimbolico.md) e [docs/ablacao.md](docs/ablacao.md).
