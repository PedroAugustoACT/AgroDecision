# Dataset sintético de tomateiro

Este documento descreve **como** os casos de `data/tomato_cases.json` são gerados. Instruções de uso estão no [README](../README.md).

> [!IMPORTANT]
> Os dados são **artificiais**. Os parâmetros de geração e os rótulos `expected_class` **não foram validados agronomicamente**. O rótulo é definido pelo processo de geração e não é uma verdade agronômica independente. Métricas altas sobre este dataset indicam reconhecimento dos padrões do gerador, não desempenho em lavouras reais.

## Estratégia de geração

Implementação: [`app/data/generator.py`](../app/data/generator.py), somente com a biblioteca padrão (`random.Random(seed)`).

1. Para cada caso de classe H1–H4, ativa-se o **sinal característico** da classe (hídrico, térmico, nutricional ou biótico). Cada um dos outros sinais também pode aparecer, com probabilidade `CO_OCCURRENCE_PROBABILITY` (10%), representando múltiplos fatores simultâneos. Casos H0 não têm nenhum sinal ativo.
2. Cada atributo é amostrado conforme os sinais ativos:
   - **Numéricos** (umidade do solo, dias desde a irrigação, temperatura): com sinal ativo, seguem a distribuição "de estresse" com probabilidade `SIGNAL_RELIABILITY` (85%) e a distribuição neutra nos demais casos. São normais truncadas nos limites de `AgriculturalCase`, arredondadas (1 casa decimal; dias, inteiro).
   - **Categórico** (indicador nutricional): amostragem ponderada, diferente para "sinal nutricional ativo" e "neutro".
   - **Booleanos** (insetos, manchas): com sinal biótico, um padrão (insetos, manchas) é sorteado entre as quatro combinações; sem sinal, são independentes e raros.
3. Os casos são **embaralhados** e só depois recebem `CASE-0001`, `CASE-0002`, … Assim, nem a posição nem o ID revelam a classe.

### Parâmetros (v1.0)

| Atributo | Neutro | Com sinal ativo |
|---|---|---|
| `soil_moisture` | N(55; 12) | hídrico: N(22; 9) |
| `days_since_last_irrigation` | N(1,5; 1,5) | hídrico: N(6,5; 2,5) |
| `temperature` | N(25; 4) | térmico: N(37; 3) |
| `nutritional_indicator` (baixo / normal / alto / desconhecido) | 7% / 78% / 8% / 7% | nutricional: 70% / 15% / 3% / 12% |
| `insects_observed`, `spots_observed` | 6% cada, independentes | biótico: só insetos 30%, só manchas 30%, ambos 25%, nenhum 15% |

### Sobreposição entre classes

A sobreposição vem de quatro mecanismos: caudas das distribuições neutras e de estresse, `SIGNAL_RELIABILITY` (exceções dentro da classe), co-ocorrência de sinais e, no caso nutricional, a presença de `desconhecido`. Nenhum atributo separa as classes perfeitamente.

Frequência observada com a semente padrão (limiares usados apenas para ilustrar a sobreposição; não são regras do projeto):

| Indicador | H0 | H1 | H2 | H3 | H4 |
|---|---|---|---|---|---|
| `soil_moisture` < 30 | 3% | 75% | 5% | 3% | 5% |
| `temperature` > 35 | 0% | 0% | 68% | 5% | 5% |
| `nutritional_indicator` = baixo | 7% | 5% | 15% | 68% | 10% |
| insetos ou manchas | 7% | 20% | 15% | 33% | 82% |

Os parâmetros são independentes dos limiares planejados para o agente simbólico (especificação técnica, seção 8), para que o dataset não seja apenas uma cópia dessas regras.

## Separação entre atributos e rótulo

- `AgriculturalCase` (entrada da API) **não** contém `expected_class` e rejeita o campo (HTTP 422).
- `LabeledCase` herda de `AgriculturalCase` e acrescenta `expected_class`, reaproveitando todas as validações.
- `LabeledCase.to_input_case()` devolve apenas os atributos, que é o que os agentes devem receber.
- O rótulo serve para avaliação e nunca deve ser usado como atributo preditor.

## Validação

`TomatoDataset` valida, ao gerar e ao carregar: tipos e faixas de cada caso, consistência de `total_cases` e `cases_per_class`, contagem por classe e unicidade de `case_id`. Erros listam todos os problemas encontrados.

## Reprodutibilidade

A mesma semente, a mesma versão do gerador e a mesma versão do Python produzem exatamente o mesmo arquivo (mesmos registros, ordem e valores). O gerador usa uma instância local de `random.Random` e não altera o estado global. Alterar qualquer parâmetro acima muda o dataset e deve vir com um novo valor de `DATASET_VERSION`.

## Divergências em relação à especificação técnica v1.0

A especificação (seção 6) descreve um esquema aninhado em português (`ambiente`, `historico`, `observacoes`, `rotulo_esperado`, `indicador_nutricional` ∈ {adequado, baixo, desconhecido}, temperatura de −20 a 60 °C). A Sprint 1 adotou um modelo plano em inglês (`AgriculturalCase`, temperatura de −10 a 60 °C, indicador ∈ {baixo, normal, alto, desconhecido}), e este dataset o preserva, com `expected_class` no lugar de `rotulo_esperado`. A especificação também prevê `backend/datasets/`; o projeto usa `app/data/` e `data/`. A reconciliação do esquema fica para uma decisão futura.

