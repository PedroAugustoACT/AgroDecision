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

## Ablação na base de casos curados

A mesma ablação, repetida nos 17 casos de [`data/curated_cases.json`](../data/curated_cases.json) (veja [base de casos curados](base_de_casos.md)). Aqui a referência é o gabarito dos protocolos, e não o rótulo do gerador do dataset. Os relatos foram escritos à mão em linguagem natural, em vez de uma frase por fato.

```powershell
python -m app.evaluation.curated_ablation
```

Código: `app/evaluation/curated_ablation.py`. Resultados: `data/curated_evaluation/ablation.json`.

**Diferenças de método em relação à ablação principal:**

- **Rede:** treinada com os 200 casos do dataset, que não incluem os casos curados.
- **Agente LLM:** recebe um caso completo, por isso não se aplica aos 5 casos com dados faltantes (`n/a`). Nesses casos, o voto de `sem_neurosimbolico` fica entre as regras e a rede, e o empate é decidido pela rede.
- **Gabarito:** quando aceita duas hipóteses, qualquer uma conta como acerto.
- **Comparação com o completo:** o `p` é calculado nos casos em que a configuração se aplica (12 casos para `agente_llm_isolado`).
- **Execução:** cada caso foi executado uma vez, com `qwen3:4b`, sem nenhuma falha do LLM. Levou cerca de 40 s por caso completo e 16 s por caso com dados faltantes, pois nesses o agente LLM não roda.

### Resultados

| Configuração | Acertos | Fáceis | Ambíguos | Faltantes | Respostas alteradas | `p` |
|---|---|---|---|---|---|---|
| `completo` | 15/17 | 5/5 | 5/7 | 5/5 | referência | |
| `sem_llm_extracao` | 17/17 | 5/5 | 7/7 | 5/5 | CUR-06, CUR-10 | 0,50 |
| `sem_simbolico` | 13/17 | 5/5 | 3/7 | 5/5 | CUR-11, CUR-12 | 0,50 |
| `sem_bayesiano` | 17/17 | 5/5 | 7/7 | 5/5 | CUR-06, CUR-08, CUR-10 | 0,50 |
| `sem_neurosimbolico` | 17/17 | 5/5 | 7/7 | 5/5 | CUR-06, CUR-08, CUR-10 | 0,50 |
| `sem_agente_llm` | 15/17 | 5/5 | 5/7 | 5/5 | nenhuma | 1,00 |
| `agente_llm_isolado` | 11/12 | 4/5 | 7/7 | n/a | CUR-02, CUR-06, CUR-08, CUR-10 | 1,00 |

A extração acertou 88 de 102 fatos. Os erros foram os mesmos da [execução da base](base_de_casos.md#o-que-os-resultados-mostram): manchas perdidas em "não vi insetos nem manchas" e dias perdidos em "irriguei hoje".

### Interpretação

1. **Os dois erros do sistema completo vêm da extração, não do raciocínio.** Com os fatos digitados no formulário (`sem_llm_extracao`), o sistema acerta os 17 casos. Em CUR-06 e CUR-10, a extração perdeu um fato. As regras deixaram de decidir, e a rede, sozinha, respondeu H1.
2. **Remover as regras derruba os casos ambíguos.** Os casos ambíguos caem de 5/7 para 3/7. Em CUR-11 e CUR-12, a rede responde H3 por causa do indicador "desconhecido", e são as regras que levam a fusão de volta à leitura do protocolo. Ao contrário da ablação principal, em que remover as regras não mudou nada, aqui a contribuição delas aparece, porque a base foi montada com esses casos.
3. **`sem_bayesiano` acerta tudo, mas em parte por um valor padrão.** Em CUR-06 e CUR-10, nenhuma regra pôde ser decidida, e a ablação assume H0 nesse caso, que coincide com o gabarito. Sem a rede, o sistema perde a distribuição de probabilidades e a capacidade de opinar com fatos incompletos. Ele só acerta por acaso quando o padrão coincide com o gabarito. Em CUR-14 e CUR-17, o gabarito aceita H0 justamente porque o dado decisivo falta.
4. **O voto entre os agentes acertou tudo nesta base.** Em CUR-06 e CUR-10, as regras (pelo padrão H0) e o agente LLM derrotaram a rede. A vantagem depende da mesma suposição do item 3 e de o agente LLM ter recebido os fatos corretos, não o relato.
5. **Remover o agente LLM não muda nada**, pois ele não define a hipótese final. Sozinho, errou o CUR-02, um caso fácil, como na execução anterior. Isso confirma que a opinião dele não deve decidir.
6. **Nenhuma diferença é conclusiva.** Com 17 casos, no máximo 3 respostas mudam por configuração (`p` ≥ 0,50). Os números mostram onde cada agente faz diferença, não qual configuração é melhor.

### Limitações

- 17 casos, uma execução por caso. Os casos ambíguos e de discordância foram escolhidos depois de observar a rede, então a base exagera de propósito os casos em que regras e rede divergem.
- O gabarito segue os mesmos critérios das regras, o que favorece as configurações com regras.
- O padrão H0 de `sem_bayesiano`, sem regra decidida, foi herdado da ablação principal e favorece essa configuração quando o gabarito é H0.
