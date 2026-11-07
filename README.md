# AgroDecision

Protótipo acadêmico de apoio à decisão no monitoramento de culturas agrícolas. A cultura escolhida para o experimento é o **tomateiro**.

O objetivo do projeto é comparar abordagens de análise sobre casos agrícolas sintéticos. O estado atual cobre a fundação do projeto (Sprint 1: API que valida a estrutura e os valores de entrada dos casos), a geração do dataset sintético de avaliação (Sprint 2), o agente simbólico (Sprint 3), o agente Bayesiano (Sprint 4), o agente neuro-simbólico (Sprint 5), a avaliação experimental comparativa dos três agentes (Sprint 6), o coordenador geral, que expõe os agentes pela API (Sprint 7), e a interface web (Sprint 8).

## Escopo experimental e limitações

- Projeto acadêmico e experimental.
- Os dados, rótulos e regras serão **sintéticos**, gerados em Python.
- Nada neste repositório representa recomendação agronômica validada.
- Os intervalos de validação (por exemplo, umidade do solo entre 0 e 100) são limites técnicos do protótipo, não faixas agronômicas.
- Nesta etapa **não há** banco de dados, autenticação nem integração com LLM.

## Tecnologias

- Python 3.12
- [FastAPI](https://fastapi.tiangolo.com/)
- [Pydantic](https://docs.pydantic.dev/) v2
- pytest e httpx (testes)
- [pgmpy](https://pgmpy.org/) e pandas (agente Bayesiano)
- React, TypeScript e [Vite](https://vite.dev/) (interface web, em `frontend/`)
- Vitest, Testing Library e axe-core (testes da interface)

## Pré-requisitos

- Python 3.12 instalado (no Windows, o launcher `py -3.12`).
- Windows PowerShell.
- Node.js 20.19 ou superior (somente para a interface web).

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

O repositório contém dois serviços independentes, cada um em seu terminal.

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

## Interface web

A interface em `frontend/` permite preencher um caso, enviá-lo à API e comparar os resultados dos três agentes, sem nenhuma regra de análise própria. Usa somente `POST /cases/analyze`.

> **Atenção:** a interface apresenta resultados experimentais sobre dados sintéticos. Ela não fornece diagnóstico nem recomendação agronômica e não substitui a avaliação técnica.

| Rota | Tela |
|---|---|
| `/` | Apresentação do sistema e dos agentes |
| `/analise` | Formulário do caso, com validação antes do envio |
| `/resultados` | Resultado neuro-simbólico, evidências simbólicas, probabilidades Bayesianas, comparação entre agentes, rastreabilidade e aviso experimental |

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

Os testes do backend cobrem a API (`tests/test_api.py`, `tests/test_api_analysis.py` e `tests/test_cors.py`), o coordenador (`tests/test_coordinator.py`), o dataset (`tests/test_dataset.py`), o agente simbólico (`tests/test_symbolic_agent.py` e `tests/test_symbolic_agent_dataset.py`), o agente Bayesiano (`tests/test_bayesian_discretizer.py`, `tests/test_bayesian_network_trainer.py` e `tests/test_bayesian_agent.py`), o agente neuro-simbólico (`tests/test_neurosymbolic_agent.py`) e a avaliação experimental (`tests/test_evaluation_cross_validation.py`, `tests/test_evaluation_metrics.py`, `tests/test_evaluation_symbolic_top1.py` e `tests/test_evaluation_runner.py`).

## Histórico e próximas sprints

Já implementados: fundação da API e validação de casos (Sprint 1), geração do dataset sintético (Sprint 2), agente simbólico (Sprint 3), agente Bayesiano (Sprint 4), agente neuro-simbólico como integração híbrida dos dois anteriores (Sprint 5), avaliação experimental comparativa dos agentes (Sprint 6), coordenador geral com exposição na API (Sprint 7) e interface web (Sprint 8).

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

### Sprint 9: integração com LLM (planejada)

Última etapa de desenvolvimento prevista. Depende da interface e da API integradas e estáveis, e **ainda não foi implementada**. O LLM atuará exclusivamente como camada de extração de dados e de explicação de resultados; a lógica de decisão continua pertencendo aos agentes.

**Extração de informações de relatos textuais.** O usuário descreve as observações do cultivo em linguagem natural, e o LLM transforma o relato em uma estrutura compatível com `AgriculturalCase`. A extração deverá:

- identificar as informações presentes no relato;
- não inventar valores ausentes;
- indicar os campos que precisam de confirmação;
- diferenciar valores informados de valores inferidos;
- solicitar a confirmação do usuário antes de enviar o caso para análise.

**Explicação dos resultados.** O LLM gera explicações em linguagem natural a partir dos resultados dos agentes, abordando as hipóteses identificadas, as evidências simbólicas, a distribuição Bayesiana, as concordâncias e divergências e as limitações da análise.

**Restrições fundamentais.** O LLM não deverá:

- alterar regras simbólicas;
- alterar probabilidades Bayesianas;
- modificar pontuações neuro-simbólicas;
- escolher ou substituir a hipótese final;
- executar inferências agronômicas independentes;
- criar evidências que não existam nos resultados;
- apresentar resultados experimentais como diagnósticos validados.
