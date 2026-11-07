# Coordenador geral e API de análise

O coordenador recebe um `AgriculturalCase` validado, executa os agentes de análise e consolida os resultados. A API FastAPI expõe esse fluxo por HTTP.

> [!IMPORTANT]
> Os resultados são **experimentais**. A Rede Bayesiana é treinada com um dataset **sintético**, e regras, limiares e pesos **não foram validados agronomicamente**. Nenhuma resposta da API é diagnóstico ou recomendação agronômica. H0 indica apenas ausência de evidências detectadas, não que a planta esteja saudável.

## Arquitetura

```mermaid
flowchart TD
    cliente[Cliente HTTP] --> rotas["API (app/api)"]
    rotas --> coordenador["AnalysisCoordinator (app/coordinator)"]
    coordenador --> simbolico[SymbolicAgent]
    coordenador --> bayesiano[BayesianAgent]
    coordenador --> hibrido[NeuroSymbolicAgent]
    hibrido --> simbolico
    hibrido --> bayesiano
```

| Camada | Responsabilidade | Não faz |
|---|---|---|
| `app/api/routes.py` | Recebe e valida o `AgriculturalCase`, obtém o coordenador, define os contratos HTTP | Regra de negócio |
| `app/api/errors.py` | Converte erros em respostas controladas | Decidir o resultado de uma análise |
| `app/main.py` | Ciclo de vida (`lifespan`) | Lógica de análise |
| `app/coordinator/coordinator.py` | Executa os agentes, consolida os resultados e padroniza as falhas | Regras, inferência ou fusão; não importa o FastAPI |
| `app/coordinator/factory.py` | Carrega o dataset, treina a rede e monta os agentes em um único lugar | Atender requisições |
| `SymbolicAgent` | Aplica regras explícitas e devolve as evidências | Calcular probabilidades |
| `BayesianAgent` | Calcula a distribuição das cinco hipóteses na rede treinada | Treinar ou ler arquivos |
| `NeuroSymbolicAgent` | Executa os dois agentes acima e os combina (*linear opinion pool*) | Treinar ou ler arquivos |

Fora da API, o coordenador é usado diretamente:

```python
from app.coordinator import build_coordinator

coordinator = build_coordinator()    # carrega o dataset e treina a rede (uma vez)
result = coordinator.analyze(case)   # case: AgriculturalCase
result.final_hypothesis
```

### Como o coordenador evita execução duplicada

O `NeuroSymbolicAgent` já executa os agentes simbólico e Bayesiano e preserva os resultados originais em `symbolic_result` e `bayesian_result`. Por isso, `analyze()` chama somente o agente híbrido e reutiliza esses dois resultados: em uma análise completa, cada agente roda **uma vez**.

`AgriculturalAnalysisResponse` valida essa coerência na construção: os resultados individuais precisam ser os usados na fusão, e `final_hypothesis` e `agreement` precisam ser os do agente híbrido.

Consequência no contrato: `symbolic_result` e `bayesian_result` aparecem no primeiro nível da resposta e novamente dentro de `neurosymbolic_result`. A repetição é intencional, porque mantém intacto o contrato original do agente híbrido.

### O coordenador não elege um vencedor

`final_hypothesis` é a hipótese do agente neuro-simbólico, e `agreement` é o valor calculado por esse agente. O coordenador apenas os repete em destaque e preserva os três resultados, inclusive quando divergem. Isso não significa que o agente híbrido seja o melhor: na [avaliação experimental](avaliacao_experimental.md), o Macro F1 foi 0,728 no simbólico (conversão top-1), 0,661 no Bayesiano e 0,672 no neuro-simbólico, sobre dados sintéticos.

## Inicialização e treinamento

A inicialização acontece uma vez por ciclo da aplicação, no `lifespan` do FastAPI:

1. `build_coordinator()` carrega e valida `data/tomato_cases.json`.
2. A rede é treinada com os **200 casos** (cerca de 60 ms). `expected_class` só é lido nesse treinamento.
3. Os agentes são criados uma única vez, e o agente híbrido recebe as mesmas instâncias usadas pelo coordenador.
4. O coordenador fica em `app.state.coordinator` e é compartilhado por todas as requisições.
5. No encerramento, a referência é removida.

Nada é treinado, instanciado ou lido do disco durante uma requisição.

**Compartilhamento entre requisições.** As rotas são funções síncronas, que o FastAPI executa em um *threadpool*, então análises podem ocorrer ao mesmo tempo sobre a mesma instância. Isso é seguro porque os agentes não guardam estado entre análises e `VariableElimination.query` do pgmpy 1.1.2 não altera o modelo: cada consulta trabalha sobre um subgrafo próprio. Foi verificado com 6.000 análises em 32 threads, sem erro e com resultados idênticos aos sequenciais; uma versão menor dessa verificação está nos testes. A conclusão vale para essa versão do pgmpy e precisa ser refeita em uma atualização.

**Vários processos.** O ciclo é por processo. Cada *worker* do servidor treina sua própria rede, e `fastapi dev` treina de novo a cada recarga. O resultado é o mesmo, pois o treinamento é determinístico.

**Falha na inicialização.** Se o dataset estiver ausente ou inválido, ou se o treinamento falhar:

- a causa é registrada no log do servidor;
- nenhum coordenador é criado, parcial ou fictício;
- `GET /health` e `POST /cases/validate` seguem funcionando, pois não dependem dos agentes;
- `GET /health/ready` e **todas** as rotas de análise respondem `503`, inclusive a simbólica. Reiniciar a aplicação é o caminho para tentar de novo.

**Diferença em relação à avaliação.** A rede da API usa os 200 casos, enquanto a validação cruzada da Sprint 6 treina em cada fold com 160. As métricas da avaliação não medem a rede em execução, e casos do próprio dataset enviados à API já foram vistos no treinamento.

## Executar localmente

Com o ambiente virtual ativado:

```powershell
fastapi dev app/main.py
```

A API fica em `http://127.0.0.1:8000`, e a documentação OpenAPI, em `http://127.0.0.1:8000/docs`.

## Endpoints

| Método e rota | Finalidade | Resposta `200` |
|---|---|---|
| `GET /health` | A API está no ar (independe dos agentes) | `{"status": "ok"}` |
| `GET /health/ready` | Os agentes foram inicializados | `{"status": "ready"}` |
| `POST /cases/validate` | Valida o caso sem executar agentes | `CaseValidationResponse` |
| `POST /cases/analyze` | Executa os três agentes | `AgriculturalAnalysisResponse` |
| `POST /cases/analyze/symbolic` | Executa somente o agente simbólico | `AgentResult` |
| `POST /cases/analyze/bayesian` | Executa somente o agente Bayesiano | `BayesianResult` |
| `POST /cases/analyze/neurosymbolic` | Executa a análise híbrida | `NeuroSymbolicResult` |

| `POST /cases/analyze/llm` | Executa o agente LLM (exige o Ollama) | `LLMAgentResult` |
| `POST /cases/analyze/report` | Análise neuro-simbólica de um relato (exige o Ollama) | `ReportAnalysisResult` |

`POST /cases/analyze` nunca executa os agentes que usam LLM: a análise consolidada não depende do Ollama e `final_hypothesis` continua sendo a do agente neuro-simbólico. Nas rotas com LLM, uma falha prevista mantém o `code` específico, e qualquer outra vira `500`.

`POST /cases/extract`, `POST /cases/explain` e `GET /health/llm` não passam pelo coordenador: veja [docs/llm.md](llm.md).

`/health` mantém o contrato da Sprint 1; a prontidão ficou em uma rota separada para não alterá-lo.

### Entrada

As rotas de análise recebem somente `AgriculturalCase`, com as mesmas regras de `POST /cases/validate`, descritas no [README](../README.md#post-casesvalidate). `LabeledCase` não é aceito: `expected_class` é um campo desconhecido e resulta em `422`, sem que nenhum agente seja executado.

### Exemplos de chamada

PowerShell:

```powershell
$case = @{
    case_id = "CASE-001"; crop = "tomateiro"; soil_moisture = 20; temperature = 38
    days_since_last_irrigation = 6; nutritional_indicator = "normal"
    insects_observed = $false; spots_observed = $false
} | ConvertTo-Json

Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/cases/analyze `
  -ContentType "application/json" -Body $case
```

`curl.exe` no PowerShell (troque a rota para os demais agentes):

```powershell
curl.exe -X POST http://127.0.0.1:8000/cases/analyze/symbolic `
  -H "Content-Type: application/json" `
  -d '{\"case_id\":\"CASE-001\",\"crop\":\"tomateiro\",\"soil_moisture\":20,\"temperature\":38,\"days_since_last_irrigation\":6,\"nutritional_indicator\":\"normal\",\"insects_observed\":false,\"spots_observed\":false}'
```

### Exemplos de resposta

Respostas reais para o caso acima.

`POST /cases/analyze/symbolic`:

```json
{
  "agent_name": "symbolic",
  "agent_version": "1.0.0",
  "case_id": "CASE-001",
  "triggered_rules": ["RULE_WATER_001", "RULE_THERMAL_001"],
  "hypotheses": ["H1", "H2"],
  "evidences": [
    {
      "rule_id": "RULE_WATER_001",
      "hypothesis": "H1",
      "description": "Indicadores de baixa umidade do solo associados a um intervalo elevado desde a última irrigação.",
      "observed_values": {"soil_moisture": 20.0, "days_since_last_irrigation": 6}
    },
    {
      "rule_id": "RULE_THERMAL_001",
      "hypothesis": "H2",
      "description": "Temperatura acima do limiar definido para o experimento.",
      "observed_values": {"temperature": 38.0}
    }
  ],
  "summary": "Regras ativadas: RULE_WATER_001, RULE_THERMAL_001. Hipóteses com evidências: H1, H2. Resultado experimental sobre dados sintéticos; não constitui diagnóstico agronômico."
}
```

`POST /cases/analyze/bayesian`:

```json
{
  "agent_name": "bayesian",
  "agent_version": "1.0.0",
  "case_id": "CASE-001",
  "hypotheses": [
    {"hypothesis": "H2", "probability": 0.7986439672136563},
    {"hypothesis": "H1", "probability": 0.190350435180784},
    {"hypothesis": "H4", "probability": 0.008841313697614737},
    {"hypothesis": "H0", "probability": 0.0012148226340139325},
    {"hypothesis": "H3", "probability": 0.0009494612739310406}
  ],
  "most_likely_hypothesis": "H2",
  "observed_states": {
    "soil_moisture": "baixa",
    "irrigation_interval": "elevado",
    "temperature": "elevada",
    "nutritional_indicator": "normal",
    "biotic_indicators": "nenhum"
  }
}
```

`POST /cases/analyze/neurosymbolic` (trecho; `symbolic_result` e `bayesian_result` são as respostas acima, e as hipóteses seguem até H3):

```json
{
  "agent_name": "neurosymbolic",
  "agent_version": "1.0.0",
  "case_id": "CASE-001",
  "most_likely_hypothesis": "H2",
  "hypotheses": [
    {
      "hypothesis": "H2",
      "score": 0.7090507770495594,
      "bayesian_probability": 0.7986439672136563,
      "symbolic_support": 0.5,
      "supporting_rules": ["RULE_THERMAL_001"]
    }
  ],
  "agreement": "partial_agreement",
  "symbolic_weight_applied": 0.3,
  "bayesian_close_hypotheses": ["H2"],
  "final_close_hypotheses": ["H2"],
  "symbolic_result": {},
  "bayesian_result": {},
  "explanation": "Hipótese final: H2 (pontuação 0.709). Agente Bayesiano: H2 é a mais provável (0.799). [...]"
}
```

`POST /cases/analyze` (os três resultados omitidos são as respostas acima):

```json
{
  "case_id": "CASE-001",
  "crop": "tomateiro",
  "symbolic_result": {},
  "bayesian_result": {},
  "neurosymbolic_result": {},
  "final_hypothesis": "H2",
  "agreement": "partial_agreement",
  "traceability": {
    "coordinator_version": "1.0.0",
    "bayesian_training": {
      "dataset_name": "tomato_cases",
      "dataset_version": "1.0",
      "dataset_seed": 42,
      "training_cases": 200,
      "synthetic": true
    }
  },
  "disclaimer": "Resultado experimental baseado em dataset sintético; não constitui diagnóstico nem recomendação agronômica."
}
```

| Campo | Descrição |
|---|---|
| `case_id`, `crop` | Identificador do caso e cultura analisada |
| `symbolic_result`, `bayesian_result`, `neurosymbolic_result` | Resultados originais, nos contratos de cada agente |
| `final_hypothesis` | Hipótese de maior pontuação do agente neuro-simbólico |
| `agreement` | `agreement`, `partial_agreement` ou `divergence` entre simbólico e Bayesiano ([definição](agente_neurosimbolico.md#concordância-e-divergência)) |
| `traceability` | Versão do coordenador e origem dos dados de treinamento. Nome e versão de cada agente, regras ativadas e estados observados já estão nos resultados |
| `disclaimer` | Aviso sobre o caráter experimental |

## Códigos HTTP

| Código | Quando | Corpo |
|---|---|---|
| `200` | Análise executada | Contrato da rota |
| `422` | Payload inválido, inclusive `expected_class` e JSON malformado | Formato padrão do FastAPI |
| `500` | Falha de um agente ou erro inesperado | `{"detail": "..."}` |
| `503` | Agentes não inicializados | `{"detail": "..."}` |

Mensagens devolvidas ao cliente:

```json
{"detail": "Serviço de análise indisponível: agentes não inicializados."}
{"detail": "Falha na execução do agente bayesian."}
{"detail": "Erro interno inesperado."}
```

- Exceções, caminhos e *stack traces* ficam apenas no log do servidor.
- O agente citado na mensagem é o que o coordenador chamou. Na análise completa ele é sempre `neurosymbolic`, mesmo que a causa esteja no simbólico ou no Bayesiano; a causa real fica no log.
- Com a aplicação não inicializada, o `503` tem prioridade sobre a validação dos campos: um payload com JSON válido, mas campos inválidos, também recebe `503`.

## Decisões e limitações

- **Sem resultado parcial.** A especificação técnica v1.0 prevê preservar os resultados dos agentes que funcionaram e marcar a análise como parcial. Esta sprint seguiu a definição da tarefa, em que a resposta consolidada contém os três resultados e a falha de um agente é um erro HTTP. Assim, uma falha na análise completa retorna `500` sem resultados, e a análise parcial continua uma decisão em aberto.
- **Rotas.** A especificação cita `POST /analyze` e `GET /dataset/summary`. Esta sprint definiu `POST /cases/analyze` e não incluiu o resumo do dataset.
- **Reinicialização.** Não há nova tentativa automática após uma falha de inicialização.
- **Treinamento em memória.** A rede não é persistida; é refeita a cada início da aplicação.
- **Sem autenticação nem limite de requisições.** A API é um protótipo para execução local.
- **CORS (Sprint 8).** Liberado somente para o servidor de desenvolvimento do [frontend](frontend.md). Um `500` de erro inesperado é respondido fora do `CORSMiddleware` e chega sem cabeçalho CORS; falhas de agente, `422` e `503` não são afetadas.
- A resposta completa repete os resultados simbólico e Bayesiano (veja acima).

## Testes

```powershell
python -m pytest tests/test_coordinator.py tests/test_api_analysis.py -v
python -m pytest -v
```

`tests/test_coordinator.py` cobre a orquestração sem a camada HTTP, com espiões que contam as execuções dos agentes reais. `tests/test_api_analysis.py` cobre os endpoints com o ciclo de vida real e usa coordenadores falsos para simular falhas e aplicação não inicializada.
