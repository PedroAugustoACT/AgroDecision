# Teste de ablação

Mede o que muda quando cada agente é removido do sistema.

```powershell
python -m app.evaluation.ablation
```

Código: `app/evaluation/ablation.py`. Resultados completos: `data/ablation/results.json`. Os resultados de `data/evaluation/` não foram alterados.

> [!WARNING]
> Experimento **exploratório**, sobre dados e rótulos sintéticos. Na etapa com LLM, a amostra tem 50 casos e cada um foi executado uma vez, então pequenas diferenças não são conclusivas. Nada aqui mede eficácia em lavouras reais.

## Metodologia

- **Sem vazamento.** Usa os mesmos 5 folds da avaliação experimental (semente 42): cada caso é avaliado com uma rede treinada sem ele. O rótulo só é usado depois da inferência.
- **Etapa 1, sem LLM, 200 casos.** Reproduz as métricas publicadas, o que é conferido por teste, e mede o efeito de remover um fato de cada vez.
- **Etapa 2, com `qwen3:4b` real, 50 casos.** Dois casos de cada classe em cada fold, 10 por classe. Cada caso virou um relato gerado por um modelo de texto fixo, com uma frase por fato.
- **Falha do LLM conta como erro.** Nenhuma ocorreu nesta execução.
- **Critério do voto.** Sem o neuro-simbólico, os agentes votam; sem maioria, vale o Bayesiano. Definido antes da execução.
- **`p`.** Teste exato de McNemar contra o sistema completo, apenas descritivo.

| Configuração | O que foi removido | Como responde |
|---|---|---|
| `completo` | Nada | Relato, fatos do LLM, regras e rede, fusão |
| `sem_llm_extracao` | Extração pelo LLM | Caso estruturado, fusão. Exige que o usuário preencha o formulário |
| `sem_simbolico` | Agente simbólico | Relato, fatos do LLM, somente a rede |
| `sem_bayesiano` | Agente Bayesiano | Relato, fatos do LLM, somente as regras (top-1) |
| `sem_neurosimbolico` | A integração | Voto entre regras, rede e agente LLM |
| `sem_agente_llm` | Agente LLM de protocolos | Igual ao completo, pois ele não define a hipótese final |
| `agente_llm_isolado` | Todos os outros | Somente o agente LLM |

## Resultados

### Remoção de cada agente (50 casos, com LLM real)

| Configuração | Acurácia | F1 macro | Respostas alteradas | Só o completo acertou | Só esta acertou | `p` |
|---|---|---|---|---|---|---|
| `completo` | 0,64 | 0,640 | referência | | | |
| `sem_llm_extracao` | 0,64 | 0,640 | 0 | 0 | 0 | 1,00 |
| `sem_simbolico` | 0,64 | 0,640 | 0 | 0 | 0 | 1,00 |
| `sem_bayesiano` | 0,70 | 0,698 | 5 | 1 | 4 | 0,38 |
| `sem_neurosimbolico` | 0,68 | 0,675 | 4 | 1 | 3 | 0,63 |
| `sem_agente_llm` | 0,64 | 0,640 | 0 | 0 | 0 | 1,00 |
| `agente_llm_isolado` | 0,46 | 0,401 | 17 | 12 | 3 | 0,04 |

Tempo: cerca de 40 s por caso (extração e agente LLM), 39 minutos no total.

### O que cada agente deixa de oferecer

A acurácia não mostra tudo. Remover um agente pode manter a resposta e tirar a explicação ou a capacidade:

| Sem o agente | O que se perde |
|---|---|
| LLM (extração) | A entrada por relato; o usuário preenche tudo |
| LLM (protocolos) | A justificativa em texto, com citação de critérios |
| Simbólico | O rastro de regras e a identificação de dados que faltam |
| Bayesiano | A distribuição de probabilidades e a resposta com fatos ausentes, além da ordem entre hipóteses |
| Neuro-simbólico | A pontuação integrada e a análise de concordância e divergência |

### Remoção de um fato (200 casos, sem LLM)

Com todos os fatos, o resultado reproduz a avaliação experimental: acurácia 0,665 no neuro-simbólico, 0,655 no Bayesiano e 0,720 no simbólico top-1.

| Fato removido | Neuro-simbólico | Somente regras |
|---|---|---|
| Nenhum | 0,665 | 0,720 |
| Temperatura | 0,510 | 0,600 |
| Indicador nutricional | 0,590 | 0,620 |
| Manchas | 0,645 | 0,675 |
| Insetos | 0,650 | 0,690 |
| Dias sem irrigar | 0,670 | 0,580 |
| Umidade do solo | 0,685 | 0,580 |

## Interpretação

1. **A fusão quase não muda a resposta da rede.** Nos 200 casos, a hipótese da fusão difere da mais provável da rede em apenas 4. Por isso `sem_simbolico` não mudou nada nesta amostra. As regras contribuem mais para a explicação do que para a hipótese final, com o peso atual de 0,3.
2. **Remover o Bayesiano não piorou a acurácia.** As regras sozinhas acertaram mais (0,70 contra 0,64), o que repete a avaliação experimental (0,72 contra 0,665). A diferença não é conclusiva nesta amostra (`p` = 0,38). Uma explicação provável, não testada aqui, é a proximidade entre as regras e a forma como o dataset sintético foi gerado.
3. **A extração não prejudicou a decisão, mas o teste foi fácil.** Os 300 fatos dos 50 relatos foram extraídos corretamente, porque os relatos têm uma frase por fato. A avaliação com relatos mais difíceis, em [docs/llm.md](llm.md), perdeu 3 de 34 valores. Isso não garante o mesmo resultado para texto real.
4. **O agente LLM é o mais fraco como classificador.** Com 0,46 de acurácia, ficou abaixo do sistema completo (`p` = 0,04), com tendência a responder H0. Em 41 de 50 casos sua hipótese principal estava entre as apontadas pelas regras, que usam os mesmos critérios dos protocolos; nos outros 9, o modelo não aplicou o protocolo corretamente. Isso apoia a decisão de não deixá-lo definir a hipótese final.
5. **O voto entre os agentes foi ligeiramente melhor que a fusão** (0,68 contra 0,64), também sem diferença conclusiva (`p` = 0,63).
6. **A inferência com dados ausentes funciona, com limites.** Sem temperatura ou nutrição, o resultado piora, como esperado. Sem umidade ou dias de irrigação, a acurácia do neuro-simbólico fica igual ou um pouco maior (0,685 contra 0,665): nesta rede, esses fatos não ajudam a separar as classes como se poderia supor. As regras dependem deles para H1 e caem para 0,58.

## Limitações

- Amostra de 50 casos e uma execução por caso. Temperatura 0 não garante resultados idênticos.
- Relatos gerados por modelo de texto, mais simples do que relatos reais.
- Os protocolos usam os mesmos critérios das regras, então o agente LLM não traz conhecimento independente.
- Sem as regras, a fusão com peso 0 equivale à rede sozinha. Não foram testadas outras combinações de pesos nem outros modelos de linguagem.
- Os rótulos sintéticos são a referência da acurácia. Um acerto significa concordar com o gerador do dataset, não com uma realidade agronômica.
