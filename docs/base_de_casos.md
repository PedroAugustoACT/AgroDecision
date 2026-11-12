# Base de casos curados

Base pequena, escrita à mão, para conferir o comportamento dos quatro agentes em situações escolhidas: casos fáceis, casos ambíguos e casos com dados faltantes. Diferente do [dataset sintético](dataset_sintetico.md), com 200 casos gerados para treinar e avaliar a rede, aqui cada caso tem um propósito e um gabarito justificado.

- Casos: [`data/curated_cases.json`](../data/curated_cases.json)
- Contrato: [`app/models/curated.py`](../app/models/curated.py)
- Execução: [`app/evaluation/curated_cases.py`](../app/evaluation/curated_cases.py)
- Resultados: [`data/curated_evaluation/results.json`](../data/curated_evaluation/results.json)
- Testes: [`tests/test_curated_cases.py`](../tests/test_curated_cases.py)

> [!IMPORTANT]
> Os casos e os protocolos são **sintéticos**. Os casos não são observações de campo, e o gabarito reflete a leitura dos protocolos do projeto, não uma verdade agronômica.

## Fonte dos protocolos

O gabarito vem de [`data/protocols/tomato_protocols.json`](../data/protocols/tomato_protocols.json), os mesmos protocolos consultados pelo agente LLM.

Os protocolos são **sintéticos e de autoria do grupo**. Cada critério reproduz em linguagem natural uma regra da seção 8 da [especificação técnica](AgroDecision_Especificacao_Tecnica_v1.pdf), com os limiares artificiais definidos em `app/agents/symbolic/thresholds.py`. **Nenhuma fonte agronômica externa foi usada**, e os limiares não são parâmetros validados. A fonte também está registrada em `metadata.source`, no próprio arquivo.

| Critério | Hipótese | Texto do protocolo |
|---|---|---|
| C-H0-1 | H0 | Nenhum critério de estresse é atendido |
| C-H1-1 | H1 | Umidade do solo abaixo de 30% **e** última irrigação há 3 dias ou mais |
| C-H2-1 | H2 | Temperatura acima de 35 °C |
| C-H3-1 | H3 | Indicador nutricional baixo |
| C-H4-1 | H4 | Insetos **ou** manchas observados |

## Como o gabarito foi feito

Para cada caso, cada critério foi lido contra os dados informados e classificado como:

- **atendido**: os dados satisfazem o critério;
- **não atendido**: os dados não o satisfazem, qualquer que seja o valor dos dados que faltam;
- **indeterminado**: depende de um dado que falta.

As **hipóteses aceitas** são as dos critérios atendidos. Se nenhum critério puder ser decidido, são as que dependem dos dados que faltam. Quando há mais de uma, qualquer uma conta como acerto do top-1, pois os protocolos não ordenam as hipóteses. Os **dados decisivos** são os que, se informados, podem mudar algum critério.

O gabarito não usa a resposta de nenhum agente. Os testes conferem que ele está de acordo com os critérios: o motor de regras, que implementa os mesmos critérios, precisa chegar à mesma leitura em todos os casos.

> [!NOTE]
> Como regras e protocolos compartilham os limiares, o agente de regras acerta todos os casos por construção. Ele serve como checagem de coerência do gabarito, não como uma comparação independente.

## Os casos

`—` indica um dado não informado. "desc." é o valor `desconhecido` informado explicitamente, que é diferente de não informar.

| Caso | Categoria | Situação | Umid. | Temp. | Dias | Nutr. | Insetos | Manchas | Gabarito | Decisivos |
|---|---|---|---|---|---|---|---|---|---|---|
| CUR-01 | fácil | Sem indícios de estresse | 55 | 24 | 1 | normal | não | não | H0 | |
| CUR-02 | fácil | Estresse hídrico claro | 18 | 26 | 6 | normal | não | não | H1 | |
| CUR-03 | fácil | Estresse térmico claro | 55 | 40 | 1 | normal | não | não | H2 | |
| CUR-04 | fácil | Indicador nutricional baixo | 55 | 24 | 1 | baixo | não | não | H3 | |
| CUR-05 | fácil | Insetos e manchas | 55 | 24 | 1 | normal | sim | sim | H4 | |
| CUR-06 | ambíguo | Umidade exatamente no limiar | 30 | 24 | 5 | normal | não | não | H0 | |
| CUR-07 | ambíguo | Temperatura exatamente no limiar | 55 | 35 | 1 | normal | não | não | H0 | |
| CUR-08 | ambíguo | Estresse hídrico e térmico | 20 | 38 | 6 | normal | não | não | H1 ou H2 | |
| CUR-09 | ambíguo | Nutrição baixa e manchas | 55 | 24 | 1 | baixo | não | sim | H3 ou H4 | |
| CUR-10 | ambíguo | Solo seco, mas irrigado hoje | 15 | 10 | 0 | desc. | não | não | H0 | |
| CUR-11 | ambíguo | Calor, nutrição desconhecida | 15 | 38 | 1 | desc. | não | não | H2 | |
| CUR-12 | ambíguo | Insetos, nutrição desconhecida | 55 | 24 | 1 | desc. | sim | não | H4 | |
| CUR-13 | faltantes | Estresse hídrico sem temperatura | 18 | — | 6 | normal | não | não | H1 | temperatura |
| CUR-14 | faltantes | Sem informação nutricional | 55 | 24 | 1 | — | não | não | H0 ou H3 | nutrição |
| CUR-15 | faltantes | Sem umidade, irrigado ontem | — | 24 | 1 | normal | não | não | H0 | |
| CUR-16 | faltantes | Manchas, insetos não verificados | 55 | 24 | 1 | normal | — | sim | H4 | |
| CUR-17 | faltantes | Sem umidade e sem data da irrigação | — | 24 | — | normal | não | não | H0 ou H1 | umidade, dias |

O que cada grupo testa:

- **Fáceis (5):** uma hipótese por caso, com valores longe dos limiares. Cobrem H0 a H4.
- **Ambíguos (7):** valores exatamente no limiar (CUR-06 e CUR-07), dois critérios atendidos ao mesmo tempo (CUR-08 e CUR-09) e casos em que a rede, treinada nos dados, contradiz a leitura literal dos protocolos (CUR-10 a CUR-12).
- **Dados faltantes (5):** um dado ausente que decide o resultado (CUR-13, CUR-14 e CUR-17) e um dado ausente que não muda nada (CUR-15 e CUR-16). Nos dois últimos, um bom agente não deve pedir o dado.

Cada caso traz também um relato em texto livre com os mesmos fatos, para o caminho com LLM. Nos casos com dados faltantes, o relato simplesmente não menciona o dado.

## Casos com discordância prevista

Três casos têm discordância registrada em `expected_disagreement`, conferida por teste sem depender do LLM:

| Caso | Regras | Rede Bayesiana | Motivo |
|---|---|---|---|
| CUR-10 | H0 | H1 (36%) | C-H1-1 exige as duas condições, e a irrigação foi hoje. A rede dá peso à umidade baixa, que no dataset aparece quase sempre com estresse hídrico. |
| CUR-11 | H2 | H3 (39%) | O protocolo só considera "baixo". A rede associa "desconhecido" à deficiência nutricional, porque esse valor é mais frequente nos casos H3 do dataset. |
| CUR-12 | H4 | H3 (54%) | O mesmo efeito do "desconhecido", agora contra o critério biótico. |

Nos três, o neuro-simbólico segue as regras e acerta. O peso das regras na fusão basta para reverter a rede, e a divergência aparece na resposta (`agreement = divergence`).

## Resultados

Execução com o `qwen3:4b` local, uma vez por caso:

```powershell
python -m app.evaluation.curated_cases --llm
```

| Caso | Categoria | Gabarito | Regras | Bayesiano | Neuro-simbólico (formulário) | Agente LLM | Neuro-simbólico (relato) |
|---|---|---|---|---|---|---|---|
| CUR-01 | fácil | H0 | H0 | H0 | H0 | H0 | H0 |
| CUR-02 | fácil | H1 | H1 | H1 | H1 | **H0** ✗ | H1 |
| CUR-03 | fácil | H2 | H2 | H2 | H2 | H2 | H2 |
| CUR-04 | fácil | H3 | H3 | H3 | H3 | H3 | H3 |
| CUR-05 | fácil | H4 | H4 | H4 | H4 | H4 | H4 |
| CUR-06 | ambíguo | H0 | H0 | H0 | H0 | H0 | **H1** ✗ |
| CUR-07 | ambíguo | H0 | H0 | H0 | H0 | H0 | H0 |
| CUR-08 | ambíguo | H1 ou H2 | H1, H2 | H2 | H2 | H1 | H2 |
| CUR-09 | ambíguo | H3 ou H4 | H3, H4 | H3 | H3 | H3 | H3 |
| CUR-10 | ambíguo | H0 | H0 | **H1** ✗ | H0 | H0 | **H1** ✗ |
| CUR-11 | ambíguo | H2 | H2 | **H3** ✗ | H2 | H2 | H2 |
| CUR-12 | ambíguo | H4 | H4 | **H3** ✗ | H4 | H4 | H4 |
| CUR-13 | faltantes | H1 | H1 | H1 | H1 | n/a | H1 |
| CUR-14 | faltantes | H0 ou H3 | H0, H3 | H0 | H0 | n/a | H0 |
| CUR-15 | faltantes | H0 | H0 | H0 | H0 | n/a | H0 |
| CUR-16 | faltantes | H4 | H4 | H4 | H4 | n/a | H4 |
| CUR-17 | faltantes | H0 ou H1 | H0, H1 | H0 | H0 | n/a | H0 |

| Agente | Fáceis | Ambíguos | Faltantes | Total |
|---|---|---|---|---|
| Regras | 5/5 | 7/7 | 5/5 | 17/17 (por construção) |
| Rede Bayesiana | 5/5 | 4/7 | 5/5 | 14/17 |
| Neuro-simbólico (formulário) | 5/5 | 7/7 | 5/5 | 17/17 |
| Agente LLM | 4/5 | 7/7 | — | 11/12 |
| Neuro-simbólico (relato, com LLM) | 5/5 | 5/7 | 5/5 | 15/17 |

O agente LLM recebe um `AgriculturalCase` completo, por isso não se aplica aos casos com dados faltantes (n/a). Nesses casos, quem usa o LLM é o neuro-simbólico de relatos.

## O que os resultados mostram

1. **A rede erra onde a leitura literal do protocolo difere do padrão estatístico.** Os três erros da rede são exatamente os casos de discordância prevista. Nos casos fáceis e com dados faltantes, ela acerta todos.
2. **O agente LLM errou um caso fácil.** No CUR-02 (umidade de 18%, 6 dias sem irrigar), ele concluiu que nenhum critério era atendido e respondeu H0. Esse erro só aparece porque o modelo aplica o protocolo sozinho: as regras e a fusão não erram aqui. Isso reforça a decisão de não deixar o agente LLM definir a hipótese final.
3. **A extração de fatos teve falhas que a ablação não mostrou.** Nos 17 relatos, 88 de 102 fatos foram extraídos corretamente. Os relatos da ablação tinham uma frase por fato; aqui a linguagem é mais natural, e apareceram três padrões de erro:
   - **"Não vi insetos nem manchas":** em 11 relatos, as manchas ficaram como "não informado". A negação com "nem" não foi associada às manchas. Em CUR-05, "insetos e manchas" também perdeu as manchas.
   - **"Irriguei hoje":** em CUR-10, os dias desde a irrigação ficaram como "não informado", em vez de 0.
   - **"Não olhei se havia insetos":** em CUR-16, o modelo extraiu "não", quando o certo seria "não informado". A validação contra o texto não pegou esse erro.
4. **O desenho neuro-simbólico limita o dano dos erros de extração.** Um fato perdido vira "não informado", e as regras o tratam como indeterminado, em vez de assumir "não". Dos 12 relatos que perderam as manchas, só dois mudaram de resposta. Em CUR-06, o caso de fronteira em que a rede já estava empatada entre H0 e H1, a falta das manchas foi suficiente para virar a resposta. Em CUR-10, que também perdeu os dias, C-H1-1 ficou indeterminado e a rede decidiu por H1. Nos dois casos, o sistema listou os dados perdidos como dados a pedir ao usuário.
5. **A identificação dos dados decisivos funciona sobre os fatos estruturados**, conferida por teste: o sistema pede a temperatura em CUR-13, a nutrição em CUR-14 e os dois dados de água em CUR-17. Em CUR-15 e CUR-16, ele não pede nada. No caminho com LLM, os fatos perdidos na extração também aparecem como decisivos. Há uma imprecisão: quando a regra de H0 fica indeterminada, todos os dados que faltam a ela são listados, inclusive os que não decidem nada. Em CUR-15, a perda das manchas fez a umidade aparecer como decisiva, embora não seja.

## Limitações

- Base pequena (17 casos) e uma execução do LLM por caso. Com temperatura 0, os resultados podem variar entre execuções.
- O gabarito segue os mesmos critérios das regras, então o agente de regras não é avaliado de forma independente.
- Os relatos foram escritos pelo grupo e são mais simples que relatos reais.
- Os casos de discordância foram escolhidos depois de observar a rede. Eles mostram que a discordância existe e como cada agente a trata, não com que frequência ela ocorre. A frequência está na [avaliação experimental](avaliacao_experimental.md).

## Ablação nesta base

O teste de ablação também foi executado nestes 17 casos: `python -m app.evaluation.curated_ablation`. Resultados e análise em [docs/ablacao.md](ablacao.md#ablação-na-base-de-casos-curados).
