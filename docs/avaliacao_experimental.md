# Avaliação Experimental e Comparação dos Agentes (Sprint 6)

Este documento descreve a metodologia, o protocolo experimental, as métricas, a análise de erros e as limitações da avaliação comparativa entre os três agentes implementados no **AgroDecision** (simbólico, Bayesiano e neuro-simbólico) sobre o dataset sintético de monitoramento do tomateiro (`data/tomato_cases.json`, 200 registros, 40 por classe de `H0` a `H4`).

> [!IMPORTANT]
> Esta avaliação é **exploratória e experimental**. O dataset, os limiares simbólicos, a discretização Bayesiana e os pesos de fusão são **sintéticos** e **não foram validados agronomicamente**. Os resultados medem o grau de alinhamento de cada abordagem com os padrões probabilísticos do gerador sintético, **não** eficácia em lavouras reais nem capacidade de diagnóstico agronômico.

---

## 1. Perguntas de investigação da Sprint 6

1. **Qual agente apresenta melhor desempenho na identificação das cinco hipóteses?**
2. **Quais classes são mais facilmente identificadas?**
3. **Quais classes apresentam maior confusão entre si?**
4. **O agente neuro-simbólico apresenta alguma vantagem em relação aos agentes individuais?**
5. **Em quais situações os agentes apresentam resultados divergentes?**
6. **Quais são as limitações dos resultados considerando que o dataset é sintético?**

As respostas detalhadas, fundamentadas nas métricas obtidas, estão consolidadas na [Seção 9](#9-respostas-às-perguntas-de-investigação).

---

## 2. Estratégia experimental e prevenção de vazamento de dados

### 2.1 Validação cruzada estratificada (5 folds)

Para evitar avaliar o agente Bayesiano sobre os mesmos registros usados na estimação de suas tabelas de probabilidade condicional (CPDs), adotou-se a **validação cruzada estratificada com 5 folds** ([`app/evaluation/cross_validation.py`](../app/evaluation/cross_validation.py)):

- Os 200 registros (40 de cada classe `H0`–`H4`) são particionados em 5 folds de 40 casos cada.
- Em cada fold:
  - **Conjunto de treinamento:** 4 folds = **160 registros** (exatamente **32 por classe**).
  - **Conjunto de avaliação:** 1 fold = **40 registros** (exatamente **8 por classe**).
- Os casos de cada classe são ordenados por `case_id`, embaralhados com uma instância local de `random.Random(seed=42)` (sem tocar no estado aleatório global do Python) e distribuídos em rodízio entre os folds.
- Cada registro do dataset é avaliado **exatamente uma vez** fora da amostra ao longo dos 5 folds, totalizando 200 predições fora da amostra para cada agente.

### 2.2 Prevenção rigorosa de vazamento de dados (*data leakage*)

1. **Treinamento isolado por fold:** em cada iteração, `train_network(fold.train)` constrói uma nova instância de `DiscreteBayesianNetwork` a partir **exclusivamente** dos 160 casos de treinamento daquele fold. A rede nunca é treinada com o dataset completo.
2. **Remoção física do rótulo antes da inferência:** os casos do fold de avaliação são convertidos para `AgriculturalCase` por meio de `case.to_input_case()` **antes** de serem passados para `predict_fold`. O modelo `AgriculturalCase` usa `extra="forbid"`, garantindo que `expected_class` não exista no objeto recebido pelos agentes.
3. **Rejeição em tempo de execução:** os três agentes (`SymbolicAgent.analyze`, `BayesianAgent.analyze` e `NeuroSymbolicAgent.analyze`) verificam explicitamente `type(case) is AgriculturalCase` e lançam `TypeError` se receberem um `LabeledCase`.
4. **Separação estrutural entre predição e avaliação:** `predict_fold` retorna objetos `CasePrediction` que **não possuem campo para o rótulo esperado**. A associação com `expected_class` ocorre somente na etapa posterior (`evaluate_predictions`), após todas as inferências terem terminado.
5. **Agente neuro-simbólico sem recalibração nos folds de teste:** o `NeuroSymbolicAgent` recebe o `BayesianAgent` treinado apenas no fold corrente e utiliza os parâmetros padrão de `FusionConfig(symbolic_weight=0.3, baseline_factor=0.5, tie_margin=0.10)`, definidos a priori na Sprint 5 por julgamento de domínio documentado, sem ajuste sobre os resultados de avaliação.

---

## 3. Tratamento específico do agente simbólico

O `SymbolicAgent` avalia quatro regras de estresse (`RULE_WATER_001` → `H1`, `RULE_THERMAL_001` → `H2`, `RULE_NUTRITION_001` → `H3`, `RULE_BIOTIC_001` → `H4`) e uma regra de baseline (`RULE_BASELINE_001` → `H0`, ativada somente quando nenhuma regra de estresse dispara). Como um caso pode ativar múltiplas regras de estresse simultaneamente, o agente simbólico é naturalmente **multirrótulo**, enquanto o dataset possui um único `expected_class` por caso.

Para não mascarar essa característica, a avaliação implementa duas visões complementares:

### 3.1 Avaliação A — Multirrótulo (comportamento nativo)

Cada hipótese $h \in \{\text{H0}, \text{H1}, \text{H2}, \text{H3}, \text{H4}\}$ é tratada como uma decisão binária independente em cada um dos 200 casos (`multilabel_counts` em [`app/evaluation/metrics.py`](../app/evaluation/metrics.py)):

- **Verdadeiro Positivo (VP):** $h$ é a classe esperada do caso **e** $h$ está em `symbolic.hypotheses`.
- **Falso Positivo (FP):** $h$ **não** é a classe esperada do caso, mas foi identificada em `symbolic.hypotheses`.
- **Falso Negativo (FN):** $h$ é a classe esperada do caso, mas **não** foi identificada em `symbolic.hypotheses`.
- **Verdadeiro Negativo (VN):** $h$ não é a classe esperada e não foi identificada.

Além de precisão, revocação, F1 e especificidade por hipótese, são calculadas:
- **Micro-Precision / Micro-Recall / Micro-F1:** agregam VP, FP e FN de todas as cinco hipóteses.
- **Macro-Precision / Macro-Recall / Macro-F1 (multirrótulo):** média simples das métricas binárias das cinco hipóteses.
- **Taxa de cobertura (*hit rate*):** fração dos casos em que `expected_class` pertence ao conjunto de hipóteses simbólicas (coincide com a revocação micro, pois cada caso tem exatamente um rótulo esperado).
- **Acurácia exata de conjunto (*subset accuracy*):** fração dos casos em que o conjunto simbólico é unitário e igual a `{expected_class}`.
- **Perda de Hamming (*Hamming loss*):** fração de decisões binárias incorretas sobre as $200 \times 5 = 1000$ decisões.
- **Tamanho médio do conjunto (`mean_set_size`)** e **taxa de múltiplas hipóteses (`multiple_hypotheses_rate`)**.

### 3.2 Avaliação B — Top-1 determinística (para comparação multiclasse)

Para comparar os três agentes sob a mesma estrutura multiclasse $5 \times 5$, [`app/evaluation/symbolic_top1.py`](../app/evaluation/symbolic_top1.py) converte `AgentResult` em uma única hipótese predita:

- **Estratégia principal (`rule_order`):** seleciona a hipótese da primeira regra de estresse ativada na ordem canônica de `ALL_RULES` (`RULE_WATER_001` / `H1` $\succ$ `RULE_THERMAL_001` / `H2` $\succ$ `RULE_NUTRITION_001` / `H3` $\succ$ `RULE_BIOTIC_001` / `H4`), ou `H0` se apenas a baseline foi ativada.
- **Fundamentação e transparência:** a Especificação Técnica v1.0 **não define hierarquia agronômica entre regras**. Portanto, `rule_order` é documentada explicitamente como uma **convenção determinística de desempate** baseada na ordem de declaração das regras no código e na especificação.
- **Análise de sensibilidade (`reverse_rule_order` e desempate uniforme):** para quantificar o impacto dessa convenção nos 30 casos (15%) em que mais de uma regra é ativada, o relatório também calcula o desempenho sob a ordem inversa (`H4` $\succ$ `H3` $\succ$ `H2` $\succ$ `H1`) e a acurácia analítica esperada sob escolha uniforme entre as hipóteses ativadas ($\sum \frac{1}{|S_i|} \mathbb{I}(y_i \in S_i) / N$).

---

## 4. Métricas implementadas

Implementadas em Python puro em [`app/evaluation/metrics.py`](../app/evaluation/metrics.py), sem dependências externas:

- **Métricas gerais multiclasse:**
  - **Macro F1 (métrica principal de comparação):** média aritmética do F1-score das cinco classes, atribuindo peso igual a `H0`–`H4`.
  - **Acurácia (`accuracy`):** proporção total de acertos sobre os 200 casos.
  - **Precisão Macro (`macro_precision`):** média aritmética das precisões por classe.
  - **Revocação Macro (`macro_recall`):** média aritmética das revocações por classe.
  - **Acurácia Balanceada (`balanced_accuracy`):** média das revocações das classes presentes (como o dataset e cada fold são perfeitamente balanceados, coincide numericamente com a revocação macro e com a acurácia global).
- **Apresentação dupla (agregado vs. por fold):** cada métrica é reportada tanto sobre as **200 predições fora da amostra agregadas (*pooled*)** quanto pela **média $\pm$ desvio-padrão amostral ($n - 1$) entre os 5 folds**.

---

## 5. Resultados experimentais

### 5.1 Comparação geral dos três agentes (predições fora da amostra, 5 folds, `seed=42`)

| Métrica | Simbólico (`top-1: rule_order`) | Bayesiano | Neuro-simbólico ($w=0{,}3$) |
|---|---|---|---|
| **Macro F1 (principal)** | **0,728** (0,722 $\pm$ 0,102) | 0,661 (0,656 $\pm$ 0,055) | 0,672 (0,668 $\pm$ 0,059) |
| **Acurácia** | **0,720** (0,720 $\pm$ 0,104) | 0,655 (0,655 $\pm$ 0,062) | 0,665 (0,665 $\pm$ 0,065) |
| **Precisão Macro** | **0,764** (0,778 $\pm$ 0,067) | 0,684 (0,731 $\pm$ 0,054) | 0,703 (0,745 $\pm$ 0,050) |
| **Revocação Macro** | **0,720** (0,720 $\pm$ 0,104) | 0,655 (0,655 $\pm$ 0,062) | 0,665 (0,665 $\pm$ 0,065) |
| **Acurácia Balanceada** | **0,720** (0,720 $\pm$ 0,104) | 0,655 (0,655 $\pm$ 0,062) | 0,665 (0,665 $\pm$ 0,065) |
| **Acertos / Erros (em 200)** | 144 / 56 | 131 / 69 | 133 / 67 |

**Desempenho de Macro F1 por fold:**

| Fold | Casos (treino / avaliação) | Simbólico (`top-1`) | Bayesiano | Neuro-simbólico |
|---|---|---|---|---|
| Fold 1 | 160 / 40 | 0,664 | 0,614 | 0,614 |
| Fold 2 | 160 / 40 | 0,605 | 0,605 | 0,605 |
| Fold 3 | 160 / 40 | 0,806 | 0,651 | 0,676 |
| Fold 4 | 160 / 40 | 0,849 | 0,664 | 0,700 |
| Fold 5 | 160 / 40 | 0,683 | 0,745 | 0,745 |

### 5.2 Métricas por classe

#### Agente Simbólico (`top-1: rule_order`)

| Classe | Precisão | Revocação | F1-score | Casos avaliados | F1 por fold (média $\pm$ dp) |
|---|---|---|---|---|---|
| `H0` | 0,515 | 0,850 | 0,642 | 40 | 0,650 $\pm$ 0,115 |
| `H1` | 0,906 | 0,725 | 0,806 | 40 | 0,791 $\pm$ 0,162 |
| `H2` | 0,867 | 0,650 | 0,743 | 40 | 0,733 $\pm$ 0,145 |
| `H3` | 0,703 | 0,650 | 0,675 | 40 | 0,668 $\pm$ 0,152 |
| `H4` | 0,829 | 0,725 | 0,773 | 40 | 0,768 $\pm$ 0,136 |

#### Agente Bayesiano

| Classe | Precisão | Revocação | F1-score | Casos avaliados | F1 por fold (média $\pm$ dp) |
|---|---|---|---|---|---|
| `H0` | 0,483 | 0,700 | 0,571 | 40 | 0,575 $\pm$ 0,119 |
| `H1` | 0,788 | 0,650 | 0,712 | 40 | 0,697 $\pm$ 0,156 |
| `H2` | 0,833 | 0,625 | 0,714 | 40 | 0,705 $\pm$ 0,140 |
| `H3` | 0,632 | 0,600 | 0,615 | 40 | 0,608 $\pm$ 0,158 |
| `H4` | 0,683 | 0,700 | 0,691 | 40 | 0,694 $\pm$ 0,078 |

#### Agente Neuro-simbólico ($w=0{,}3$)

| Classe | Precisão | Revocação | F1-score | Casos avaliados | F1 por fold (média $\pm$ dp) |
|---|---|---|---|---|---|
| `H0` | 0,484 | 0,750 | 0,588 | 40 | 0,593 $\pm$ 0,116 |
| `H1` | 0,867 | 0,650 | 0,743 | 40 | 0,733 $\pm$ 0,156 |
| `H2` | 0,833 | 0,625 | 0,714 | 40 | 0,705 $\pm$ 0,140 |
| `H3` | 0,649 | 0,600 | 0,623 | 40 | 0,615 $\pm$ 0,156 |
| `H4` | 0,683 | 0,700 | 0,691 | 40 | 0,694 $\pm$ 0,078 |

### 5.3 Matrizes de confusão (linhas = classe real, colunas = classe predita)

#### Simbólico (`top-1: rule_order`)

| Real \ Predita | H0 | H1 | H2 | H3 | H4 |
|---|---|---|---|---|---|
| **H0** | **34** | 0 | 0 | 3 | 3 |
| **H1** | 7 | **29** | 0 | 1 | 3 |
| **H2** | 9 | 2 | **26** | 3 | 0 |
| **H3** | 12 | 0 | 2 | **26** | 0 |
| **H4** | 4 | 1 | 2 | 4 | **29** |

#### Bayesiano

| Real \ Predita | H0 | H1 | H2 | H3 | H4 |
|---|---|---|---|---|---|
| **H0** | **28** | 4 | 2 | 3 | 3 |
| **H1** | 6 | **26** | 0 | 2 | 6 |
| **H2** | 9 | 1 | **25** | 4 | 1 |
| **H3** | 12 | 0 | 1 | **24** | 3 |
| **H4** | 3 | 2 | 2 | 5 | **28** |

#### Neuro-simbólico

| Real \ Predita | H0 | H1 | H2 | H3 | H4 |
|---|---|---|---|---|---|
| **H0** | **30** | 2 | 2 | 3 | 3 |
| **H1** | 7 | **26** | 0 | 1 | 6 |
| **H2** | 9 | 1 | **25** | 4 | 1 |
| **H3** | 12 | 0 | 1 | **24** | 3 |
| **H4** | 4 | 1 | 2 | 5 | **28** |

---

## 6. Avaliação multirrótulo e sensibilidade top-1 do agente simbólico

### 6.1 Desempenho binário por hipótese (avaliação multirrótulo nativa)

| Hipótese | VP | FP | FN | VN | Precisão | Revocação | F1-score | Especificidade |
|---|---|---|---|---|---|---|---|---|
| `H0` | 34 | 32 | 6 | 128 | 0,515 | 0,850 | 0,642 | 0,800 |
| `H1` | 29 | 3 | 11 | 157 | 0,906 | 0,725 | 0,806 | 0,981 |
| `H2` | 27 | 4 | 13 | 156 | 0,871 | 0,675 | 0,761 | 0,975 |
| `H3` | 27 | 15 | 13 | 145 | 0,643 | 0,675 | 0,659 | 0,906 |
| `H4` | 33 | 30 | 7 | 130 | 0,524 | 0,825 | 0,641 | 0,812 |

**Métricas agregadas multirrótulo:**
- **Taxa de cobertura (*hit rate* / revocação micro):** **0,750** (150 de 200 casos contêm a classe esperada entre as hipóteses ativadas).
- **Acurácia exata de conjunto (*subset accuracy*):** **0,605** (121 de 200 casos ativam exclusivamente a hipótese esperada).
- **Precisão micro:** **0,641** | **F1 micro:** **0,691** | **F1 macro (multirrótulo):** **0,701**.
- **Perda de Hamming:** **0,134** | **Tamanho médio do conjunto:** **1,170 hipóteses/caso** | **Casos com múltiplas hipóteses:** **30 (15,0%)**.

### 6.2 Sensibilidade à convenção de desempate top-1

Nos 30 casos com múltiplas regras ativadas, a escolha top-1 depende da convenção adotada:

| Estratégia de conversão para top-1 | Acurácia | Macro F1 | Observação |
|---|---|---|---|
| `rule_order` (`H1 > H2 > H3 > H4`, principal) | **0,720** | **0,728** | Favorece `H1`/`H2`, cujas regras têm poucos falsos positivos (3 e 4 FP) |
| Desempate uniforme (esperança matemática exata) | **0,674** | — | Sem preferência de ordem entre regras ativadas |
| `reverse_rule_order` (`H4 > H3 > H2 > H1`) | **0,625** | **0,621** | Prioriza `H4` e `H3`, que possuem maior taxa de co-ocorrência/ruído no gerador (30 e 15 FP) |

> [!WARNING]
> Essa variação (Macro F1 de **0,728** para **0,621**) demonstra que parte da vantagem aparente do agente simbólico no cenário top-1 vem do fato de `rule_order` colocar regras de alta especificidade (`H1` e `H2`) antes de regras com mais ativações secundárias (`H3` e `H4`). Quando nenhuma ordem é privilegiada (desempate uniforme), a acurácia do simbólico é **0,674**, próxima da do agente neuro-simbólico (**0,665**).

---

## 7. Probabilidades, confiança e concordância (Bayesiano e Neuro-simbólico)

Em `data/evaluation/predictions.csv` são registrados, caso a caso, a distribuição completa de probabilidades/pontuações, o valor atribuído à classe esperada, a confiança (probabilidade/pontuação da hipótese vencedora) e a margem para a segunda colocada:

| Indicador (média nos 200 casos fora da amostra) | Agente Bayesiano | Agente Neuro-simbólico |
|---|---|---|
| Confiança média geral | 0,703 | 0,741 |
| Confiança média quando **acerta** | 0,755 | 0,789 |
| Confiança média quando **erra** | 0,605 | 0,645 |
| Margem média ($1^\text{a} - 2^\text{a}$ hipótese) | 0,536 | 0,588 |
| Probabilidade/pontuação média atribuída à `expected_class` | 0,551 | 0,580 |

**Distribuição do status de concordância (`agreement`) nos 200 casos de avaliação:**
- `agreement` (rede e simbólico apontam exatamente a mesma hipótese única): **161 casos (80,5%)** — acurácia de **0,708** nos três agentes.
- `partial_agreement` (a mais provável da rede está entre as múltiplas hipóteses simbólicas): **30 casos (15,0%)** — acurácia de **0,567** no Bayesiano/Neuro-simbólico e **0,767** no Simbólico (`rule_order`).
- `divergence` (a mais provável da rede não pertence ao conjunto simbólico): **9 casos (4,5%)** — acurácia de **0,000** no Bayesiano (0/9), **0,222** no Neuro-simbólico (2/9) e **0,778** no Simbólico (7/9).

---

## 8. Análise de erros e divergências

Gerada por [`app/evaluation/error_analysis.py`](../app/evaluation/error_analysis.py) e salva em `data/evaluation/error_analysis.json`, `data/evaluation/errors.csv` e `data/evaluation/disagreements.csv`.

### 8.1 Principais pares de confusão (`real → predita`)

- **Falsos negativos para `H0` (principal fonte de erro nos três agentes):**
  - `H3 → H0`: **12 casos** (nos três agentes) — no gerador sintético, mesmo com o sinal nutricional ativo, há 30% de probabilidade de o indicador nutricional não ser `"baixo"` (`normal`, `alto` ou `desconhecido`). Sem outro sinal ativo, o caso é indistinguível de `H0`.
  - `H2 → H0`: **9 casos** (nos três agentes) — temperatura sorteada $\le 35\,^\circ\text{C}$ por causa da confiabilidade de sinal de 85% (`SIGNAL_RELIABILITY = 0.85`) ou da cauda inferior da normal truncada $\mathcal{N}(37, 3)$.
  - `H1 → H0`: **7 casos** no Simbólico/Neuro-simbólico e **6 casos** no Bayesiano — quando umidade $\ge 30\%$ ou dias desde irrigação $< 3$.
- **Confusões por co-ocorrência de sinais (`CO_OCCURRENCE_PROBABILITY = 0.10`) e ruído basal:**
  - `H1 → H4`: **6 casos** no Bayesiano/Neuro-simbólico e **3 casos** no Simbólico.
  - `H4 → H3`: **5 casos** no Bayesiano/Neuro-simbólico e **4 casos** no Simbólico.
  - `H0 → H3` (3 casos) e `H0 → H4` (3 casos): ruído basal de `H0` no gerador (7% de chance de `nutritional_indicator == "baixo"` e 6% para cada indicador biótico).

### 8.2 Divergências entre os agentes e efeito da fusão neuro-simbólica

- Os três agentes concordam na predição top-1 em **181 dos 200 casos (90,5%)** e divergem em **19 casos (9,5%)**:
  - `symbolic_top1` vs. `bayesian`: **19 divergências**.
  - `symbolic_top1` vs. `neurosymbolic`: **15 divergências**.
  - `bayesian` vs. `neurosymbolic`: **4 divergências** (`CASE-0009`, `CASE-0041`, `CASE-0043`, `CASE-0184`).
- **Classificação do efeito do agente neuro-simbólico nos 200 casos:**
  - `all_correct` (os três agentes acertaram): **129 casos (64,5%)**.
  - `ns_corrected_error` (o neuro-simbólico acertou onde pelo menos um agente individual errou): **4 casos (2,0%)**:
    - Corrigiu erro do **Bayesiano** com apoio do simbólico (2 casos): `CASE-0009` e `CASE-0041` (ambos de classe real `H0`, em que o Bayesiano apontou `H1` por ter apenas um dos dois indicadores hídricos alterados, mas a ausência da regra conjunta `RULE_WATER_001` ativou a baseline `H0` e reverteu a decisão híbrida para `H0`).
    - Manteve o acerto do **Bayesiano** onde o `symbolic_top1` errou por desempate (2 casos): `CASE-0014` (real `H4`, simbólico ativou `H1|H4` e `rule_order` escolheu `H1`) e `CASE-0095` (real `H4`, simbólico ativou `H3|H4` e `rule_order` escolheu `H3`).
  - `ns_introduced_error` (os dois agentes individuais acertaram e o híbrido errou): **0 casos (0,0%)**.
  - `ns_wrong_one_individual_correct` (o híbrido acompanhou o erro do Bayesiano enquanto o `symbolic_top1` acertou): **13 casos (6,5%)** — ocorrem principalmente quando o simbólico ativa `H1` (conjuntiva) junto com `H4` ou `H3`, ou quando o Bayesiano superestima uma hipótese secundária devido à discretização.
  - `all_wrong` (os três erraram): **54 casos (27,0%)** — casos intrinsecamente ambíguos gerados na sobreposição das distribuições sintéticas.

---

## 9. Respostas às perguntas de investigação

1. **Qual agente apresenta melhor desempenho na identificação das cinco hipóteses?**
   - Na comparação multiclasse com a estratégia padrão `rule_order`, o **agente simbólico (`top-1`)** obteve o maior Macro F1 (**0,728**, acurácia **0,720**), seguido pelo **agente neuro-simbólico** (Macro F1 **0,672**, acurácia **0,665**) e pelo **agente Bayesiano** (Macro F1 **0,661**, acurácia **0,655**).
   - Contudo, essa diferença deve ser interpretada com cautela: (a) a regra hídrica simbólica é conjuntiva (`soil_moisture < 30` **e** `days_since_last_irrigation >= 3`), enquanto a rede Bayesiana fatora as variáveis discretizadas em CPDs estimadas com apenas 160 casos por fold e suavização BDeu; e (b) o desempenho top-1 do simbólico cai para **0,674** (desempate uniforme) ou **0,625** (`reverse_rule_order`) quando se muda a convenção de desempate entre múltiplas regras ativadas.

2. **Quais classes são mais facilmente identificadas?**
   - **`H1` (estresse hídrico)** e **`H2` (estresse térmico)** têm as maiores precisões nos três agentes (precisão de 0,906 e 0,867 no simbólico; 0,867 e 0,833 no neuro-simbólico) e os maiores F1-scores no simbólico (0,806 e 0,743) e no neuro-simbólico (0,743 e 0,714). Isso decorre de seus sinais numéricos terem baixa taxa de ativação acidental no regime neutro do gerador.
   - **`H4` (problema biótico)** também apresenta F1 consistente (0,773 no simbólico top-1; 0,691 no Bayesiano e no neuro-simbólico) e alta revocação multirrótulo (0,825).

3. **Quais classes apresentam maior confusão entre si?**
   - A maior confusão ocorre entre as classes de estresse e a baseline **`H0`**, especialmente **`H3 → H0` (12 casos)**, **`H2 → H0` (9 casos)** e **`H1 → H0` (6 a 7 casos)**, porque o gerador sintético omite o sinal principal da classe em cerca de 15% a 30% dos casos daquela classe. Como consequência, `H0` tem alta revocação (0,700 a 0,850), mas a **menor precisão** entre todas as classes (0,483 a 0,515), levando aos menores F1-scores (`H0`: 0,571 a 0,642; `H3`: 0,615 a 0,675).
   - Entre classes de estresse, destacam-se **`H1 → H4` (6 casos no Bayesiano/híbrido)** e **`H4 → H3` (5 casos)**, provocados pela co-ocorrência de 10% entre sinais no gerador.

4. **O agente neuro-simbólico apresenta alguma vantagem em relação aos agentes individuais?**
   - **Em relação ao agente Bayesiano isolado:** o neuro-simbólico melhora de forma consistente, porém modesta, todas as métricas agregadas (Macro F1 sobe de **0,661** para **0,672**, acurácia de **0,655** para **0,665**, precisão de `H1` sobe de **0,788** para **0,867**), corrige 2 erros do Bayesiano sem regredir em nenhum caso ($p = 0{,}500$ no teste de McNemar exato; diferença não significativa estatisticamente) e aumenta a pontuação média atribuída à classe correta (de 0,551 para 0,580).
   - **Em relação a ambos os agentes individuais:** o neuro-simbólico **não introduziu nenhum erro novo** (`ns_introduced_error = 0`), resolveu a seleção de hipótese única nos casos com múltiplas regras simbólicas ativadas sem depender de uma ordem arbitrária de regras, e forneceu diagnóstico explícito de concordância/divergência (`agreement`, `partial_agreement`, `divergence`).
   - Ele não supera o `symbolic_top1 (rule_order)` em Macro F1 bruto porque `w = 0.3` preserva 70% do peso na distribuição Bayesiana.

5. **Em quais situações os agentes apresentam resultados divergentes?**
   - Em **30 casos (15,0%)** de `partial_agreement`, nos quais a co-ocorrência de sinais ativa duas ou três regras simbólicas simultaneamente e o agente Bayesiano desempata pelas probabilidades condicionais aprendidas.
   - Em **9 casos (4,5%)** de `divergence` estrita, principalmente quando apenas **um** dos dois indicadores hídricos está em faixa de estresse (por exemplo, `soil_moisture < 30` mas `days_since_last_irrigation < 3`, como em `CASE-0009` e `CASE-0041`): a regra simbólica conjuntiva `RULE_WATER_001` não dispara (resultando em `H0`), enquanto a rede Bayesiana ainda atribui probabilidade relevante a `H1`.

6. **Quais são as limitações dos resultados considerando que o dataset é sintético?**
   - Veja a [Seção 10](#10-análise-estatística-e-limitações-metodológicas) a seguir.

---

## 10. Análise estatística e limitações metodológicas

### 10.1 Comparações estatísticas exploratórias

| Comparação ($A$ vs. $B$) | Só $A$ acerta | Só $B$ acerta | $p$-valor (McNemar exato) | $p$-valor (Bonferroni, $m=3$) | $\Delta$ Macro F1 ($A - B$) | IC 95% Bootstrap Pareado (2000 reamostragens) |
|---|---|---|---|---|---|---|
| Neuro-simbólico vs. Bayesiano | 2 | 0 | 0,500 | 1,000 | $+0{,}011$ | $[+0{,}000;\; +0{,}025]$ |
| Neuro-simbólico vs. Simbólico (`top-1`) | 2 | 13 | 0,007 | 0,022 | $-0{,}056$ | $[-0{,}096;\; -0{,}018]$ |
| Bayesiano vs. Simbólico (`top-1`) | 2 | 15 | 0,002 | 0,007 | $-0{,}067$ | $[-0{,}109;\; -0{,}027]$ |

> [!NOTE]
> As predições dos cinco folds **não são independentes entre si**, pois os conjuntos de treinamento de dois folds quaisquer compartilham 75% dos registros (120 de 160 casos). O teste de McNemar exato e o bootstrap pareado sobre as 200 predições fora da amostra avaliam apenas a variação nos casos de teste dado o procedimento fixo, sem capturar a variância do treinamento nem a sensibilidade à convenção de desempate do agente simbólico. Portanto, esses números têm caráter estritamente descritivo e exploratório.

### 10.2 Limitações obrigatórias

1. **Dataset sintético:** os 200 casos e seus rótulos (`expected_class`) foram gerados em Python (`app/data/generator.py`), sem coletas de campo nem validação agronômica.
2. **Influência direta do gerador:** as taxas de acerto e de erro refletem diretamente parâmetros artificiais do gerador (`SIGNAL_RELIABILITY = 0.85`, `CO_OCCURRENCE_PROBABILITY = 0.10`, pesos nutricionais e bióticos).
3. **Mesmo processo gerador no treino e no teste:** na validação cruzada, a rede Bayesiana é treinada e avaliada em subconjuntos gerados exatamente pelas mesmas distribuições paramétricas. Isso não mede generalização para distribuições diferentes.
4. **Ausência de validade para lavouras reais:** nenhum resultado deste experimento autoriza uso em manejo agrícola ou diagnóstico fitossanitário real.
5. **Alinhamento prévio das regras e discretizações:** tanto os limiares das regras simbólicas (`app/agents/symbolic/thresholds.py`) quanto os da discretização Bayesiana (`app/agents/bayesian/thresholds.py`) foram projetados para o mesmo espaço de variáveis sintéticas e inspecionam os mesmos atributos.
6. **Tamanho reduzido da amostra:** com 200 registros no total (40 por fold e apenas 8 por classe em cada fold), cada caso representa 2,5% da revocação de uma classe no dataset completo e 12,5% dentro de um fold.

---

## 11. Como reproduzir a avaliação e os artefatos

Com o ambiente virtual ativado, a partir da raiz do repositório:

```powershell
python -m app.evaluation.runner
```

Opções disponíveis na linha de comando:

```powershell
python -m app.evaluation.runner --seed 42 --folds 5 --output-dir data/evaluation
```

### Artefatos gerados em `data/evaluation/`

| Arquivo | Conteúdo |
|---|---|
| `report.json` | Relatório completo estruturado (metadados, folds, métricas agregadas e por fold, matrizes, multirrótulo, sensibilidade top-1, testes estatísticos, análise de erros e limitações) |
| `relatorio.md` | Relatório em Markdown gerado automaticamente a partir de `report.json` |
| `predictions.csv` | Tabela com os 200 casos avaliados, rastreáveis por `case_id` e `fold`, contendo hipóteses simbólicas, top-1, probabilidades Bayesianas, pontuações híbridas, confiança, margem, status de concordância e efeito da fusão |
| `errors.csv` | Subconjunto dos casos em que pelo menos um agente errou (`ns_effect != "all_correct"`) |
| `disagreements.csv` | Os 19 casos em que houve divergência entre as predições top-1 dos três agentes |
| `folds.csv` | Mapeamento determinístico `fold`, `case_id`, `expected_class` |
| `metrics_overall.csv` | Métricas gerais dos três agentes (agregado, média e desvio-padrão por fold) |
| `metrics_per_class.csv` | Precisão, revocação, F1, suporte e F1 por fold para `H0`–`H4` nos três agentes |
| `metrics_by_fold.csv` | Métricas gerais discriminadas para cada um dos 5 folds |
| `confusion_matrix_symbolic_top1.csv` | Matriz de confusão $5 \times 5$ do agente simbólico (`rule_order`) |
| `confusion_matrix_bayesian.csv` | Matriz de confusão $5 \times 5$ do agente Bayesiano |
| `confusion_matrix_neurosymbolic.csv` | Matriz de confusão $5 \times 5$ do agente neuro-simbólico |
| `confusion_pairs.csv` | Pares `(classe_real, classe_predita)` ordenados por frequência de erro |
| `symbolic_multilabel_per_hypothesis.csv` | Contagens binárias (VP, FP, FN, VN) e métricas multirrótulo por hipótese |
| `symbolic_multilabel_overall.csv` | Métricas agregadas da avaliação multirrótulo do agente simbólico |
| `statistical_tests.csv` | Resultados do teste de McNemar exato e do bootstrap pareado de Macro F1 |
| `error_analysis.json` | Estrutura detalhada de erros, divergências e padrões de acerto |
| `macro_f1_comparison.svg` | Gráfico de barras do Macro F1 dos três agentes com barras de desvio-padrão entre folds |
| `general_metrics_comparison.svg` | Gráfico comparativo das cinco métricas gerais dos três agentes |
| `confusion_matrices.svg` | Mapas de calor lado a lado das matrizes de confusão dos três agentes |
