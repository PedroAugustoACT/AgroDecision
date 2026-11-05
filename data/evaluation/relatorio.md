# Relatório da avaliação experimental (gerado automaticamente)

> AVALIAÇÃO EXPERIMENTAL E EXPLORATÓRIA sobre dataset sintético. Os resultados descrevem o reconhecimento dos padrões do gerador e não demonstram desempenho em lavouras reais nem constituem diagnóstico agronômico.

- Casos: 200; folds: 5; semente: 42
- Dataset: `tomato_cases.json` (sha256 `90269fcbbb07a77d…`)
- Neuro-simbólico: peso simbólico 0.3, fator da baseline 0.5 (valores padrão da Sprint 5; não ajustados com dados de avaliação)
- Simbólico top-1: estratégia `rule_order`
- Confiança = probabilidade (Bayesiano) ou pontuação final (neuro-simbólico) atribuída à hipótese mais provável; margem = diferença entre a primeira e a segunda hipótese. Não são probabilidades calibradas.

## Métricas gerais

Valor agregado (200 predições fora da amostra) e média ± desvio-padrão entre os 5 folds.

| Métrica | Simbólico (top-1) | Bayesiano | Neuro-simbólico |
|---|---|---|---|
| accuracy | 0.720 (0.720 ± 0.104) | 0.655 (0.655 ± 0.062) | 0.665 (0.665 ± 0.065) |
| macro_precision | 0.764 (0.778 ± 0.067) | 0.684 (0.731 ± 0.054) | 0.703 (0.745 ± 0.050) |
| macro_recall | 0.720 (0.720 ± 0.104) | 0.655 (0.655 ± 0.062) | 0.665 (0.665 ± 0.065) |
| macro_f1 | 0.728 (0.722 ± 0.102) | 0.661 (0.656 ± 0.055) | 0.672 (0.668 ± 0.059) |
| balanced_accuracy | 0.720 (0.720 ± 0.104) | 0.655 (0.655 ± 0.062) | 0.665 (0.665 ± 0.065) |

## Métricas por classe

### Simbólico (top-1)

| Classe | Precisão | Revocação | F1 | Casos | F1 por fold |
|---|---|---|---|---|---|
| H0 | 0.515 | 0.850 | 0.642 | 40 | 0.647 ± 0.074 |
| H1 | 0.906 | 0.725 | 0.806 | 40 | 0.795 ± 0.163 |
| H2 | 0.867 | 0.650 | 0.743 | 40 | 0.728 ± 0.185 |
| H3 | 0.703 | 0.650 | 0.675 | 40 | 0.675 ± 0.164 |
| H4 | 0.829 | 0.725 | 0.773 | 40 | 0.763 ± 0.098 |

### Bayesiano

| Classe | Precisão | Revocação | F1 | Casos | F1 por fold |
|---|---|---|---|---|---|
| H0 | 0.483 | 0.700 | 0.571 | 40 | 0.560 ± 0.086 |
| H1 | 0.788 | 0.650 | 0.712 | 40 | 0.708 ± 0.068 |
| H2 | 0.833 | 0.625 | 0.714 | 40 | 0.699 ± 0.161 |
| H3 | 0.632 | 0.600 | 0.615 | 40 | 0.624 ± 0.050 |
| H4 | 0.683 | 0.700 | 0.691 | 40 | 0.690 ± 0.130 |

### Neuro-simbólico

| Classe | Precisão | Revocação | F1 | Casos | F1 por fold |
|---|---|---|---|---|---|
| H0 | 0.484 | 0.750 | 0.588 | 40 | 0.584 ± 0.079 |
| H1 | 0.867 | 0.650 | 0.743 | 40 | 0.739 ± 0.111 |
| H2 | 0.833 | 0.625 | 0.714 | 40 | 0.699 ± 0.161 |
| H3 | 0.649 | 0.600 | 0.623 | 40 | 0.629 ± 0.040 |
| H4 | 0.683 | 0.700 | 0.691 | 40 | 0.690 ± 0.130 |

## Matrizes de confusão (linhas = real, colunas = predita)

### Simbólico (top-1)

| real \ predita | H0 | H1 | H2 | H3 | H4 |
|---|---|---|---|---|---|
| **H0** | 34 | 0 | 0 | 3 | 3 |
| **H1** | 7 | 29 | 0 | 1 | 3 |
| **H2** | 9 | 2 | 26 | 3 | 0 |
| **H3** | 12 | 0 | 2 | 26 | 0 |
| **H4** | 4 | 1 | 2 | 4 | 29 |

### Bayesiano

| real \ predita | H0 | H1 | H2 | H3 | H4 |
|---|---|---|---|---|---|
| **H0** | 28 | 4 | 2 | 3 | 3 |
| **H1** | 6 | 26 | 0 | 2 | 6 |
| **H2** | 9 | 1 | 25 | 4 | 1 |
| **H3** | 12 | 0 | 1 | 24 | 3 |
| **H4** | 3 | 2 | 2 | 5 | 28 |

### Neuro-simbólico

| real \ predita | H0 | H1 | H2 | H3 | H4 |
|---|---|---|---|---|---|
| **H0** | 30 | 2 | 2 | 3 | 3 |
| **H1** | 7 | 26 | 0 | 1 | 6 |
| **H2** | 9 | 1 | 25 | 4 | 1 |
| **H3** | 12 | 0 | 1 | 24 | 3 |
| **H4** | 4 | 1 | 2 | 5 | 28 |

## Agente simbólico: avaliação multirrótulo

Cada hipótese é uma classe binária independente: VP = esperada identificada; FP = não esperada identificada; FN = esperada não identificada; VN = não esperada não identificada.

| Hipótese | VP | FP | FN | VN | Precisão | Revocação | F1 |
|---|---|---|---|---|---|---|---|
| H0 | 34 | 32 | 6 | 128 | 0.515 | 0.850 | 0.642 |
| H1 | 29 | 3 | 11 | 157 | 0.906 | 0.725 | 0.806 |
| H2 | 27 | 4 | 13 | 156 | 0.871 | 0.675 | 0.761 |
| H3 | 27 | 15 | 13 | 145 | 0.643 | 0.675 | 0.659 |
| H4 | 33 | 30 | 7 | 130 | 0.524 | 0.825 | 0.641 |

| Métrica agregada | Agregado | Média ± desvio entre folds |
|---|---|---|
| micro_precision | 0.641 | 0.639 ± 0.048 |
| micro_recall | 0.750 | 0.750 ± 0.102 |
| micro_f1 | 0.691 | 0.689 ± 0.070 |
| macro_precision | 0.692 | 0.705 ± 0.046 |
| macro_recall | 0.750 | 0.750 ± 0.102 |
| macro_f1 | 0.701 | 0.699 ± 0.080 |
| subset_accuracy | 0.605 | 0.605 ± 0.045 |
| hit_rate | 0.750 | 0.750 ± 0.102 |
| hamming_loss | 0.134 | 0.134 ± 0.026 |
| mean_set_size | 1.170 | 1.170 ± 0.087 |
| multiple_hypotheses_rate | 0.150 | 0.150 ± 0.079 |
| expected_accuracy_uniform_tie | 0.674 | 0.674 ± 0.066 |

### Sensibilidade da conversão top-1

| Conversão | Acurácia | Macro F1 |
|---|---|---|
| rule_order (principal) | 0.720 | 0.728 |
| reverse_rule_order | 0.625 | 0.621 |
| desempate uniforme (acurácia esperada) | 0.674 | — |

A diferença entre as estratégias mostra quanto o top-1 simbólico depende da convenção de desempate adotada.

## Análise de erros

| Agente | Casos errados |
|---|---|
| Simbólico (top-1) | 56 |
| Bayesiano | 69 |
| Neuro-simbólico | 67 |

Pares de classes com maior confusão (real → predita, contagem):

- Simbólico (top-1): H3→H0 (12), H2→H0 (9), H1→H0 (7), H4→H0 (4), H4→H3 (4)
- Bayesiano: H3→H0 (12), H2→H0 (9), H1→H0 (6), H1→H4 (6), H4→H3 (5)
- Neuro-simbólico: H3→H0 (12), H2→H0 (9), H1→H0 (7), H1→H4 (6), H4→H3 (5)

Divergência entre os três top-1: 19 casos (os três concordam em 181).

| Efeito do neuro-simbólico | Casos |
|---|---|
| all_correct | 129 |
| ns_corrected_error | 4 |
| ns_introduced_error | 0 |
| ns_wrong_one_individual_correct | 13 |
| all_wrong | 54 |

## Comparação estatística exploratória

Testes exploratórios. McNemar exato compara apenas a taxa de acerto (acurácia) em predições pareadas dos mesmos 200 casos; o bootstrap pareado descreve a incerteza da diferença de Macro F1 por reamostragem dos casos. Nenhum dos dois considera a variabilidade do treinamento por fold nem a dependência entre folds (treinos sobrepostos), e três comparações foram feitas (p ajustado por Bonferroni). Um p-valor pequeno ou um intervalo que exclui 0 seriam apenas indícios dentro do dataset sintético, nunca prova de superioridade geral.

| A | B | Só A acerta | Só B acerta | p (McNemar) | p (Bonferroni) | Δ Macro F1 (A−B) | IC95% bootstrap |
|---|---|---|---|---|---|---|---|
| Neuro-simbólico | Bayesiano | 2 | 0 | 0.500 | 1.000 | +0.011 | [+0.000; +0.025] |
| Neuro-simbólico | Simbólico (top-1) | 2 | 13 | 0.007 | 0.022 | -0.056 | [-0.096; -0.018] |
| Bayesiano | Simbólico (top-1) | 2 | 15 | 0.002 | 0.007 | -0.067 | [-0.109; -0.027] |

## Limitações

- O dataset é sintético: rótulos e atributos foram gerados em Python, sem validação agronômica.
- Os padrões de geração dos dados (distribuições, sobreposição entre classes, co-ocorrência) determinam os resultados.
- O agente Bayesiano é treinado com dados gerados pelo mesmo processo que produz os casos de avaliação; a validação cruzada não separa processos geradores diferentes.
- A avaliação não demonstra generalização para condições reais de cultivo.
- As regras simbólicas refletem hipóteses e limiares definidos previamente (artificiais), e leem os mesmos atributos que a rede Bayesiana.
- Com 200 casos (40 por classe, 8 por classe em cada fold), as estimativas têm grande incerteza; diferenças pequenas entre agentes não são conclusivas.
- As predições dos cinco folds não são avaliações independentes: os conjuntos de treino se sobrepõem em 75% dos casos, e média e desvio-padrão entre folds são apenas descritivos.
- A conversão do resultado simbólico para top-1 é uma convenção de desempate (a especificação não define prioridade entre regras) e descarta hipóteses.
- Os pesos do agente neuro-simbólico são os valores padrão da Sprint 5 (julgamento documentado, não ajustados nesta avaliação); outros pesos poderiam produzir resultados diferentes.
