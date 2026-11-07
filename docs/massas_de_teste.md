# Massas de teste da interface web

Roteiro para testar manualmente a [interface web](frontend.md). Cada caso traz os dados a preencher no formulário e o resultado esperado na tela.

> [!IMPORTANT]
> Os casos abaixo servem para conferir o funcionamento do sistema. Foram escritos para este roteiro, não são observações de campo, e os resultados são **experimentais**: não constituem diagnóstico nem recomendação agronômica.

## Como usar

1. Inicie o backend e o frontend, conforme [Executar localmente](frontend.md#executar-localmente).
2. Abra `http://localhost:5173/analise`.
3. Preencha os campos com os valores do caso e clique em **Analisar caso**.
4. Compare a tela com as colunas de resultado esperado.

Nos casos válidos, deixe as observações visuais desmarcadas, exceto quando a coluna **Marcar** indicar o contrário. Use vírgula ou ponto nos decimais.

Os resultados esperados foram obtidos com os agentes reais, usando a rede treinada com os 200 casos de `data/tomato_cases.json` (versão 1.0, seed 42) e o peso simbólico padrão. Se o dataset, as regras ou a fusão mudarem, os valores precisam ser conferidos de novo.

## Como ler as tabelas

| Coluna | Onde conferir na tela |
|---|---|
| Simbólico | Hipóteses ativadas, em **Resultado simbólico** |
| Bayesiano | Maior probabilidade, em **Resultado Bayesiano** |
| Final (pontuação) | Destaque de **Resultado neuro-simbólico** |
| Peso | "Peso simbólico aplicado", no mesmo destaque |
| Concordância | "Simbólico × Bayesiano", no mesmo destaque |

## 1. Uma hipótese por caso

| Identificador | Umidade (%) | Temp. (°C) | Dias | Nutricional | Marcar | Simbólico | Bayesiano | Final (pontuação) | Peso |
|---|---|---|---|---|---|---|---|---|---|
| `TESTE-H0` | 55 | 24 | 1 | normal | – | H0 | H0 64,00% | H0 (0,694) | 0,15 |
| `TESTE-H1` | 18 | 26 | 6 | normal | – | H1 | H1 96,01% | H1 (0,972) | 0,30 |
| `TESTE-H2` | 55 | 40 | 1 | normal | – | H2 | H2 95,06% | H2 (0,965) | 0,30 |
| `TESTE-H3` | 55 | 24 | 1 | baixo | – | H3 | H3 75,94% | H3 (0,832) | 0,30 |
| `TESTE-H4-INSETOS` | 55 | 24 | 1 | normal | Insetos | H4 | H4 58,53% | H4 (0,710) | 0,30 |
| `TESTE-H4-MANCHAS` | 55 | 24 | 1 | normal | Manchas | H4 | H4 77,98% | H4 (0,846) | 0,30 |
| `TESTE-H4-AMBOS` | 55 | 24 | 1 | normal | Insetos e manchas | H4 | H4 84,38% | H4 (0,891) | 0,30 |

Todos devem mostrar **Concordância**.

Em `TESTE-H0`, confira também:

- o peso reduzido de 0,15, aplicado quando só a baseline H0 é ativada;
- o aviso de que H0 não afirma que a planta esteja saudável.

## 2. Concordância parcial, divergência e ambiguidade

| Identificador | Umidade (%) | Temp. (°C) | Dias | Nutricional | Marcar | Simbólico | Bayesiano | Final (pontuação) | Peso | Concordância |
|---|---|---|---|---|---|---|---|---|---|---|
| `TESTE-H1H2` | 20 | 38 | 6 | normal | – | H1, H2 | H2 79,86% | H2 (0,709) | 0,30 | Concordância parcial |
| `TESTE-TODAS` | 15 | 40 | 7 | baixo | Insetos e manchas | H1, H2, H3, H4 | H2 78,47% | H2 (0,624) | 0,30 | Concordância parcial |
| `TESTE-DIVERGENCIA` | 15 | 10 | 0 | desconhecido | – | H0 | H1 36,05% | H0 (0,447) | 0,15 | Divergência |
| `TESTE-AMBIGUO` | 15 | 10 | 0 | baixo | Manchas | H3, H4 | H3 48,64% | H3 (0,491) | 0,30 | Concordância parcial |

O que observar em cada caso:

- **`TESTE-H1H2`:** dois cartões em **Resultado simbólico**. A comparação indica "H1, H2 (sem hipótese principal)".
- **`TESTE-TODAS`:** quatro cartões, cada um com sua regra e seus valores observados.
- **`TESTE-DIVERGENCIA`:** aviso em **Comparação entre agentes** de que a hipótese final (H0) difere da mais provável da rede (H1).
- **`TESTE-AMBIGUO`:** aviso de **pontuações próximas** entre H3 e H4.

Uma varredura de 2.800 combinações de valores não encontrou caso em que a hipótese final fosse uma terceira, diferente da rede e das hipóteses simbólicas. Esse cenário não tem massa neste roteiro.

## 3. Limiares das regras

Cada par mostra a regra mudando com uma pequena alteração no valor.

| Identificador | Umidade (%) | Temp. (°C) | Dias | Nutricional | Simbólico | Final (pontuação) | Peso |
|---|---|---|---|---|---|---|---|
| `LIM-UMID-30` | 30 | 24 | 5 | normal | H0 | H0 (0,455) | 0,15 |
| `LIM-UMID-29` | 29,9 | 24 | 5 | normal | H1 | H1 (0,972) | 0,30 |
| `LIM-DIAS-2` | 20 | 24 | 2 | normal | H0 | H0 (0,522) | 0,15 |
| `LIM-DIAS-3` | 20 | 24 | 3 | normal | H1 | H1 (0,972) | 0,30 |
| `LIM-TEMP-35` | 55 | 35 | 1 | normal | H0 | H0 (0,694) | 0,15 |
| `LIM-TEMP-35-1` | 55 | 35,1 | 1 | normal | H2 | H2 (0,965) | 0,30 |

Todos devem mostrar **Concordância**.

## 4. Valores extremos válidos

| Identificador | Umidade (%) | Temp. (°C) | Dias | Nutricional | Simbólico | Bayesiano | Final (pontuação) | Peso | Concordância |
|---|---|---|---|---|---|---|---|---|---|
| `EXT-MIN` | 0 | -10 | 0 | desconhecido | H0 | H1 36,05% | H0 (0,447) | 0,15 | Divergência |
| `EXT-MAX` | 100 | 60 | 365 | alto | H2 | H2 85,11% | H2 (0,896) | 0,30 | Concordância |

Os limites são técnicos do protótipo. Passar na validação não torna o caso agronomicamente plausível.

## 5. Entradas inválidas

Preencha um caso válido, como `TESTE-H1`, e altere somente o campo indicado. Nenhum destes envios deve chegar à API.

| Campo | Valor digitado | Mensagem esperada |
|---|---|---|
| Identificador do caso | Vazio ou só espaços | Informe um identificador para o caso. |
| Umidade do solo | Vazio | Informe a umidade do solo. |
| Umidade do solo | `100,1`, `-1` ou `abc` | A umidade do solo deve ser um número entre 0 e 100%. |
| Temperatura | Vazio | Informe a temperatura. |
| Temperatura | `60,1`, `-10,5` ou `quente` | A temperatura deve ser um número entre -10 e 60 °C. |
| Dias desde a última irrigação | Vazio | Informe os dias desde a última irrigação. |
| Dias desde a última irrigação | `-1`, `2,5` ou `dois` | Os dias desde a última irrigação devem ser um número inteiro igual ou maior que 0. |
| Indicador nutricional | Opção "Selecione" | Selecione o indicador nutricional. |

Cada mensagem deve aparecer no resumo de erros e junto ao campo, com o prefixo "Erro:".

## 6. Comportamentos da interface

| Cenário | Como testar | Resultado esperado |
|---|---|---|
| Formulário vazio | Clique em **Analisar caso** sem preencher nada | Resumo "Corrija 5 campos antes de enviar", com o foco nele |
| Link do resumo de erros | Clique em uma mensagem do resumo | O foco vai para o campo correspondente |
| Correção de erro | Corrija um campo com erro | A mensagem do campo some, e o resumo passa a contar um campo a menos |
| Limpar dados | Preencha o formulário e clique em **Limpar dados** | Campos vazios e a mensagem "Formulário limpo." |
| API desligada | Pare o backend e envie um caso válido | "Não foi possível conectar à API", sem resultado na tela |
| Clique duplo | Clique duas vezes em **Analisar caso** e olhe a aba Network do navegador | Um único `POST /cases/analyze` |
| Voltar ao formulário | Em um resultado, clique em **Voltar ao formulário** | Dados do caso preservados |
| Nova análise | Em um resultado, clique em **Iniciar nova análise** | Formulário vazio, e **Resultados** informa que não há análise |
| Recarregar a página | Recarregue em `/resultados` | "Nenhum resultado disponível" (comportamento esperado: não há persistência) |
| Rastreabilidade | Em um resultado, abra **Mostrar dados para reproduzir a análise** | Coordenador 1.0.0, `tomato_cases` 1.0, seed 42, 200 casos, dataset sintético "Sim" |
| Endereço inexistente | Acesse `/qualquer-coisa` | "Página não encontrada" |

Os erros `422`, `500` e `503` são difíceis de provocar pela tela e estão cobertos pelos testes automatizados (`npm test`).
