# Agente neuro-simbólico

O agente neuro-simbólico combina uma parte **neural**, um LLM que lê o relato do produtor e extrai fatos estruturados, com uma parte **simbólica e probabilística**: um motor de regras valida os fatos e raciocina sobre eles, e a Rede Bayesiana cobre o que não foi informado. O LLM não escolhe a hipótese: ele só fornece fatos, e a conclusão vem das regras e da rede.

> [!IMPORTANT]
> Os dados e os protocolos são **sintéticos**, e os limiares, as regras e os pesos **não foram validados agronomicamente**. As pontuações não são estimativas agronômicas nem diagnóstico. H0 significa apenas **ausência de evidências detectadas pelas regras**, e não que a planta esteja saudável.

## Visão geral

O agente tem duas entradas, que compartilham as mesmas regras, a mesma rede e a mesma fusão:

| Entrada | Classe | Etapas | Usa LLM |
|---|---|---|---|
| **Relato em texto livre** | `ReportNeuroSymbolicAgent` (`report_agent.py`) | LLM extrai os fatos → validação simbólica contra o texto (`app/llm/grounding.py`) → regras em lógica de três valores (`partial.py`) → rede com dados ausentes → fusão | Sim |
| **Formulário** (fatos já estruturados) | `NeuroSymbolicAgent` (`agent.py`) | Regras → rede → fusão | Não |

O caminho do relato é o que integra de fato os dois mundos: a saída do LLM não passa por um simples `if`. Ela é validada contra o texto, e cada regra é avaliada como ativada, não ativada ou **indeterminada** quando depende de um fato ausente. Os fatos que podem mudar uma regra são devolvidos como dados a pedir ao usuário. A seção [Análise de relatos](#análise-de-relatos) detalha esse fluxo.

As seções a seguir descrevem a fusão entre regras e rede, comum aos dois caminhos. Com todos os fatos conhecidos, os dois caminhos dão exatamente o mesmo resultado.

## Fusão entre regras e rede

A fusão é uma **combinação explícita e determinística** do agente simbólico com o agente Bayesiano. Ela não aprende parâmetros (os pesos são definidos e documentados), é totalmente explicável (cada parcela da pontuação é rastreável) e não usa nenhum dado além do próprio caso. O LLM não participa do cálculo da fusão: ele só entrega os fatos.

| Abordagem | Como combina | Neste projeto |
|---|---|---|
| **LLM + regras + rede (implementada)** | O LLM extrai fatos; as regras e a rede raciocinam sobre eles | Sim, em `ReportNeuroSymbolicAgent` |
| **Regras + rede (implementada)** | Média ponderada entre a distribuição Bayesiana e o suporte das regras | Sim, nos dois caminhos |
| Rede neural + regras | Um classificador neural aprendido do dataset, com validação simbólica | Não implementada |

> [!NOTE]
> A especificação técnica v1.0 prevê um `MLPClassifier` (scikit-learn) seguido de validação simbólica. O projeto usou o LLM como componente neural, para extrair fatos de texto livre, em vez de um classificador aprendido do dataset sintético.

## Fluxo pelo formulário (`NeuroSymbolicAgent`)

1. Recebe um `AgriculturalCase` (um `LabeledCase` é rejeitado; use `to_input_case()`).
2. Executa `SymbolicAgent.analyze(case)` → `AgentResult`.
3. Executa `BayesianAgent.analyze(case)` → `BayesianResult`.
4. Converte as regras ativadas em um **suporte simbólico** `q`.
5. Combina `p` (Bayesiano) e `q` (simbólico) em uma distribuição híbrida normalizada.
6. Avalia concordância, ambiguidade e gera a explicação.

O agente não treina nem lê arquivos: recebe os dois agentes já construídos (o Bayesiano, com a rede treinada). O `expected_class` não é conhecido nem usado.

```python
from app.agents.bayesian import BayesianAgent, train_network
from app.agents.neurosymbolic import FusionConfig, NeuroSymbolicAgent
from app.agents.symbolic import SymbolicAgent
from app.data.generator import DEFAULT_OUTPUT_PATH, load_dataset

dataset = load_dataset(DEFAULT_OUTPUT_PATH)
bayesian = BayesianAgent(train_network(dataset.cases))   # treino uma única vez
agent = NeuroSymbolicAgent(SymbolicAgent(), bayesian)    # FusionConfig() padrão

result = agent.analyze(case)   # case: AgriculturalCase
result.most_likely_hypothesis
result.hypotheses              # pontuações híbridas, ordem decrescente
result.agreement               # agreement | partial_agreement | divergence
result.explanation
```

## Estratégia matemática

Combinação linear de opiniões (*linear opinion pool*). Para cada hipótese $h \in \{H0, \dots, H4\}$:

$$\text{score}(h) = (1 - w)\, p(h) + w\, q(h)$$

- $p(h)$: probabilidade posterior do agente Bayesiano.
- $q(h)$: suporte simbólico (soma 1 sobre as hipóteses):
  - Se alguma regra de **estresse** (H1 a H4) foi ativada: $q(h) = r_h / \sum_k r_k$, em que $r_h$ é a soma das relevâncias das regras ativadas para $h$ (relevância padrão 1 por regra). Mais hipóteses ativadas **diluem** o suporte de cada uma.
  - Se só a baseline foi ativada: $q(\text{H0}) = 1$ e o peso efetivo cai para $w \cdot f_{\text{baseline}}$.
  - Se o agente simbólico não retornou nenhuma evidência: o componente simbólico não contribui ($w = 0$).
- Como $p$ e $q$ são distribuições e os pesos são convexos, a soma das pontuações é 1 e cada valor está em [0, 1]. O código normaliza ainda assim, para absorver erro de ponto flutuante.

### Por que combinação linear e não produto

As regras e a rede leem os **mesmos atributos**; não são observações independentes. Multiplicar as distribuições (ou somar log-verossimilhanças) contaria a mesma informação duas vezes. Por exemplo, a rede já usa umidade e intervalo de irrigação, e a regra hídrica usa os mesmos dois valores. O produto também permitiria que um agente eliminasse uma hipótese (probabilidade zero). A média ponderada trata cada agente como uma **opinião** sobre o mesmo caso: o reforço simbólico de H1 é a combinação de uma opinião explícita com a opinião probabilística, e não uma nova observação.

Consequências úteis: hipóteses sem suporte simbólico mantêm a massa Bayesiana $(1-w)\,p(h)$, a divergência é preservada e nenhuma abordagem decide sozinha (salvo nos extremos de configuração $w = 0$ ou $w = 1$).

## Pesos e parâmetros

Definidos em [`fusion.py`](../app/agents/neurosymbolic/fusion.py) (`FusionConfig`) e validados na construção.

| Parâmetro | Padrão | Faixa | Significado |
|---|---|---|---|
| `symbolic_weight` ($w$) | 0,3 | [0, 1] | Peso do componente simbólico; o Bayesiano recebe $1 - w = 0{,}7$ |
| `baseline_factor` ($f$) | 0,5 | [0, 1] | Redutor de $w$ quando só H0 (baseline) foi ativada |
| `tie_margin` | 0,10 | [0, 1] | Margem para sinalizar hipóteses com pontuação próxima (só relatório) |
| `rule_relevance` | 1,0 por regra | > 0 | Relevância relativa de cada regra no suporte simbólico |

**Justificativa (julgamento, não ajuste empírico):**

- $w = 0{,}3$: a rede combina todos os atributos e foi estimada do dataset, enquanto cada regra é binária, usa um limiar único e olha poucos atributos; por isso o simbólico pesa menos. Ainda assim 0,3 permite que uma evidência explícita eleve de forma relevante uma hipótese que a rede considerou pouco provável, sem anulá-la.
- $f = 0{,}5$: a baseline expressa **ausência** de evidências, informação mais fraca que a presença de uma regra. Por isso reforça H0 com metade do peso. Com $f = 0$ a baseline seria ignorada.
- Relevância igual: nada no dataset ou na especificação ordena a importância das regras. A configuração existe para experimentos.
- `tie_margin = 0,10`: limiar de relatório; não altera nenhuma pontuação.

Esses valores **não foram otimizados nem validados** com dados independentes. A tabela de sensibilidade abaixo ilustra o efeito de $w$, sem selecionar um "melhor" valor.

## Concordância e divergência

`agreement` compara a hipótese mais provável da **rede** com as hipóteses do **simbólico** (H0 conta como a hipótese simbólica quando só a baseline foi ativada):

| Valor | Condição |
|---|---|
| `agreement` | A rede e o simbólico apontam exatamente a mesma hipótese |
| `partial_agreement` | A mais provável da rede está entre as simbólicas, que indicam também outras |
| `divergence` | A mais provável da rede não está entre as simbólicas |

Em divergência, nenhuma abordagem é descartada: as duas entram na média. A hipótese final pode ser uma terceira, a da rede ou a simbólica, conforme os números, e a `explanation` mostra a composição da hipótese final (parcela Bayesiana + parcela simbólica).

Cenários tratados:

- **Concordância:** o reforço simbólico aumenta a pontuação da hipótese comum.
- **Só H0 (baseline):** reforço reduzido a H0; a explicação informa que isso não confirma que a planta esteja saudável.
- **Probabilidades Bayesianas próximas:** `bayesian_close_hypotheses` lista as hipóteses dentro da margem. O reforço simbólico pode desempatar, sem esconder a proximidade.
- **Várias hipóteses simbólicas:** o suporte é dividido entre elas.
- **Divergência:** veja acima. Todas as hipóteses mantêm massa Bayesiana.
- **Ambiguidade final:** `final_close_hypotheses` lista as hipóteses próximas da maior após a fusão; empates exatos são desfeitos pela ordem H0 a H4.

## Resultado (`NeuroSymbolicResult`)

Definido em [`app/models/neurosymbolic.py`](../app/models/neurosymbolic.py).

| Campo | Descrição |
|---|---|
| `case_id`, `agent_name`, `agent_version` | Identificação |
| `most_likely_hypothesis` | Hipótese final |
| `hypotheses` | Cinco `HypothesisScore` em ordem decrescente: `score`, `bayesian_probability`, `symbolic_support`, `supporting_rules` |
| `agreement` | `agreement`, `partial_agreement` ou `divergence` |
| `symbolic_weight_applied` | Peso $w$ efetivamente usado no caso |
| `bayesian_close_hypotheses`, `final_close_hypotheses` | Hipóteses com pontuação próxima |
| `symbolic_result`, `bayesian_result` | Resultados **originais**, com evidências e probabilidades |
| `explanation` | Explicação objetiva da decisão |

As evidências simbólicas utilizadas estão em `symbolic_result.evidences`, e `supporting_rules` indica, por hipótese, quais regras geraram o suporte. O modelo valida as cinco hipóteses, a soma 1, a ordenação, o `most_likely_hypothesis` e a coerência do `case_id`.

### Exemplo real

Caso com umidade 20, 6 dias sem irrigação e temperatura 38 (indicador nutricional normal, sem insetos nem manchas):

- Simbólico: `RULE_WATER_001` e `RULE_THERMAL_001` → H1 e H2.
- Bayesiano: H2 = 0,799, H1 = 0,190, H4 = 0,009, H0 = 0,001, H3 = 0,001.
- Híbrido: H2 = 0,709, H1 = 0,283, H4 = 0,006, H0 = 0,001, H3 = 0,001 → **H2**, `partial_agreement`, $w = 0{,}3$.

> Hipótese final: H2 (pontuação 0.709). Agente Bayesiano: H2 é a mais provável (0.799). Agente simbólico: evidências para H1, H2 (regras RULE_WATER_001, RULE_THERMAL_001). Concordância parcial: H2 está entre as hipóteses simbólicas, que indicam também outras. Composição de H2: 0.70 × 0.799 (probabilidade Bayesiana) + 0.30 × 0.500 (suporte simbólico) = 0.709.

Exemplo de divergência no dataset (CASE-0011): nenhuma regra de estresse ativada (H0), enquanto a rede aponta H4 (0,371) com H0 (0,268) logo atrás. A pontuação final fica H0 = 0,378 e H4 próxima, e o resultado é marcado como `divergence` e como ambíguo.

## Avaliação exploratória

```powershell
python -m app.evaluation.neurosymbolic_exploratory
```

> [!WARNING]
> A rede é treinada e avaliada sobre os **mesmos 200 registros** sintéticos, sem divisão treino/teste. Os números **não são métricas de generalização**. A tabela é uma análise de sensibilidade ao peso, não uma seleção de pesos.

| Peso simbólico $w$ | Acurácia exploratória | Casos em que mudou em relação ao Bayesiano | Casos ambíguos | H0/H1/H2/H3/H4 (mais provável) |
|---|---|---|---|---|
| 0,0 (só Bayesiano) | 0,735 | 0 | 19 | 62/33/30/40/35 |
| 0,15 | 0,730 | 3 | 19 | 65/31/30/39/35 |
| **0,3 (padrão)** | 0,730 | 5 | 4 | 66/31/30/38/35 |
| 0,5 | 0,730 | 5 | 4 | 66/31/30/38/35 |
| 1,0 (só simbólico, baseline reduzida) | 0,720 | 7 | 30 | 66/32/30/37/35 |

Concordância entre os agentes nos 200 casos: 165 `agreement`, 30 `partial_agreement` e 5 `divergence` (independe de $w$).

Leitura: a integração **não melhora a acurácia exploratória**. É esperado, porque regras e rede usam os mesmos atributos, de modo que o simbólico traz pouca informação nova. O efeito observado é reduzir os casos ambíguos (de 19 para 4 com $w \ge 0{,}3$) e dar rastreabilidade às decisões.

## Limitações

- Regras e rede **não são independentes**: leem os mesmos atributos. A fusão linear evita contar a informação duas vezes, mas também limita o ganho de informação.
- Os pesos são julgamentos documentados, sem ajuste nem validação com dados independentes.
- A concordância é medida sobre a hipótese mais provável da rede; ela não mede acerto agronômico.
- A baseline simbólica (H0) reforça H0 de forma moderada. Isso transforma ausência de regra em evidência fraca a favor de H0, escolha discutível que o parâmetro `baseline_factor` permite desligar.
- O desempenho exploratório usa os dados de treinamento da rede e dados sintéticos.
- Não há calibração: as pontuações são médias ponderadas de uma distribuição estimada e de um indicador de regras, e não probabilidades calibradas.
- O agente não trata dados ausentes além do que cada agente já faz (por exemplo, `desconhecido` no indicador nutricional).

## Testes

```powershell
python -m pytest tests/test_neurosymbolic_agent.py -v
python -m pytest -v
```

Os testes usam agentes falsos (*stubs*) para cenários específicos de concordância, divergência, H0 e probabilidades próximas, sem depender do dataset. Há também testes de integração com os agentes reais e os 200 casos.


## Análise de relatos

Na Sprint 10, foi acrescentado `ReportNeuroSymbolicAgent` (`app/agents/neurosymbolic/report_agent.py`), a parte neural do agente. A fusão descrita acima, que combina regras e rede, não foi alterada e é reutilizada aqui.

| Etapa | Paradigma | Onde |
|---|---|---|
| 1. Extrair fatos do relato | Neural (LLM) | `app/llm/service.py` |
| 2. Validar os fatos contra o texto | Simbólico | `app/llm/grounding.py` |
| 3. Inferir com as regras, em três valores | Simbólico | `partial.py` |
| 4. Inferir com fatos ausentes | Probabilístico | `BayesianAgent.analyze_partial` |
| 5. Integrar | Fusão atual | `fusion.py` |

O LLM não vê as regras nem escolhe hipóteses. Um valor sem sustentação no relato é descartado antes de chegar às regras.

**Regras em três valores.** As regras foram escritas para casos completos e não mudaram. Para um fato desconhecido, a condição original é avaliada com os valores possíveis do campo:

| Situação | Significado | Exemplo com umidade de 20% e dias desconhecidos |
|---|---|---|
| `fired` | Verdadeira em todas as possibilidades | |
| `not_fired` | Falsa em todas, logo o dado que falta não importa | Com umidade de 50%, `RULE_WATER_001` nem precisa dos dias |
| `undetermined` | Depende do dado que falta | `RULE_WATER_001` |

Os fatos que podem decidir uma regra formam `decisive_fields`, que a interface apresenta como dados a informar. Assim o sistema indica o que falta coletar, de forma semelhante a uma anamnese.

**Rede com dados ausentes.** As variáveis sem evidência são marginalizadas pela própria rede, sem alterar parâmetros nem topologia. Se só parte dos indicadores bióticos é conhecida (insetos sim, manchas sem informação), a evidência é "um destes estados", somando a distribuição conjunta sobre eles.

**Empate.** Sem fatos utilizáveis, a distribuição é a inicial e as hipóteses empatam. `tied_top` sinaliza isso, e a interface não apresenta o desempate pela ordem H0 a H4 como conclusão.

**Garantia.** Com todos os fatos conhecidos, o resultado é idêntico ao de `NeuroSymbolicAgent`, o que é testado nos 200 casos. `agreement` é `null` quando nenhuma regra pôde ser decidida.

A análise do formulário, que usa fatos já estruturados, não tem etapa neural: nesse caminho, o agente continua combinando regras e rede.
