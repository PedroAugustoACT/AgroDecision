# Interface web (frontend)

Aplicação React que permite preencher um caso agrícola, enviá-lo à API e comparar os resultados dos três agentes. Fica em `frontend/`, no mesmo repositório do backend, e não contém nenhuma regra de análise: os resultados exibidos vêm de `POST /cases/analyze`. Desde a Sprint 9, o preenchimento pode começar por um relato textual e os resultados podem receber uma explicação em linguagem natural. Desde a Sprint 10, os resultados incluem o agente LLM, e o relato pode receber uma análise neuro-simbólica preliminar. Tudo isso usa um LLM local ([docs/llm.md](llm.md)).

> [!IMPORTANT]
> Os resultados são **experimentais** e baseados em dados **sintéticos**. A interface não apresenta diagnóstico nem recomendação agronômica e não substitui a avaliação técnica. O agente LLM dá uma opinião ao lado das demais e não define a hipótese final.

## Tecnologias

| Uso | Tecnologia |
|---|---|
| Interface | React 19 e TypeScript |
| Build e servidor de desenvolvimento | Vite |
| Navegação | React Router (`react-router-dom`) |
| HTTP | `fetch` nativo |
| Estilos | CSS Modules e tokens em `src/styles/tokens.css` |
| Testes | Vitest, Testing Library e jsdom |
| Acessibilidade automatizada | `axe-core` |
| Linter | oxlint (padrão do modelo do Vite) |

Requer Node.js 20.19 ou superior.

## Executar localmente

Os dois serviços rodam de forma independente, em terminais separados.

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

A interface fica em `http://localhost:5173`. Outros comandos, executados em `frontend/`:

| Comando | Finalidade |
|---|---|
| `npm test` | Testes, sem depender do backend |
| `npm run typecheck` | Verificação de tipos |
| `npm run lint` | Linter |
| `npm run build` | Build de produção, em `frontend/dist` |

### Configuração

A URL da API vem da variável `VITE_API_BASE_URL`, documentada em `frontend/.env.example`. Para alterá-la, copie esse arquivo para `frontend/.env`. Sem a variável, a interface usa `http://localhost:8000`.

A porta do Vite é fixa (`strictPort`), porque o CORS do backend libera somente `http://localhost:5173` e `http://127.0.0.1:5173`. Se a porta estiver ocupada, o Vite encerra com erro em vez de subir em outra, que seria bloqueada pelo navegador.

## Estrutura

```text
frontend/
├── .env.example
├── index.html
├── package.json
├── vite.config.ts
├── public/
└── src/
    ├── App.tsx               # Rotas
    ├── main.tsx
    ├── components/
    │   ├── form/             # CaseForm, ErrorSummary, ReportPanel
    │   ├── layout/           # Layout, PageHeading, RequestFailure
    │   └── results/          # Um componente por bloco de resultado
    ├── context/              # Caso, relato, origens, resultado e explicação, em memória
    ├── hooks/                # useSingleRequest, useAnalysisRequest, useAnalysisSession
    ├── pages/                # Início, análise, resultados, não encontrada
    ├── services/             # Cliente HTTP e conferência da resposta
    ├── styles/               # Tokens e estilos globais
    ├── test/                 # Utilitários, testes de acessibilidade e fixtures
    ├── types/                # Contratos da API
    └── utils/                # Validação, formatação, rótulos e aplicação da extração
```

## Telas

| Rota | Tela | Conteúdo |
|---|---|---|
| `/` | Início | Propósito, os quatro agentes, os recursos de linguagem natural, caráter experimental |
| `/analise` | Formulário | Escolha do modo de preenchimento, relato opcional, campos de `AgriculturalCase`, envio e limpeza |
| `/resultados` | Resultados | Blocos abaixo; sem análise, orienta a preencher o formulário |

O bloco de resultados é composto por:

- **Aviso experimental:** texto literal de `disclaimer`.
- **Resultado neuro-simbólico:** hipótese final, pontuação, concordância, peso aplicado, explicação do agente e composição das pontuações (expansível).
- **Resultado simbólico:** hipóteses ativadas, com regras, descrições e valores observados.
- **Resultado Bayesiano:** as cinco probabilidades e os estados observados pela rede.
- **Resultado do agente LLM:** executado por ação do usuário, com a hipótese apontada, a justificativa e o critério citado de cada protocolo.
- **Comparação entre agentes:** resultado de cada agente, incluindo o LLM depois de executado, e tabela por hipótese.
- **Rastreabilidade (expansível):** versões, dataset, seed e casos de treinamento.
- **Explicação em linguagem natural:** gerada somente quando o usuário pede, depois dos blocos estruturados, que não são alterados.

## Preenchimento assistido por relato

A tela `/analise` começa em **Preenchimento manual**, com o formulário idêntico ao da Sprint 8. A opção **Preenchimento assistido por relato textual** mostra o painel do relato acima do formulário, que continua visível.

1. O usuário escreve o relato (até 2000 caracteres) e aciona **Extrair dados do relato**.
2. `POST /cases/extract` responde em até um minuto. O carregamento é anunciado e a análise fica bloqueada enquanto isso.
3. Os campos identificados preenchem o formulário. Nada é enviado à análise.
4. O usuário revisa, corrige e completa os dados, e aciona **Analisar caso**, que usa o fluxo de sempre.

Cada campo passa a exibir sua origem, em texto, associada ao controle por `aria-describedby`:

| Estado | Texto exibido | Marcador visual adicional |
|---|---|---|
| Identificado pelo LLM | `Origem: identificado no relato.` e o trecho citado | `✓` e borda verde |
| Não mencionado | `Pendente: não mencionado no relato. Informe este dado.` | Borda e fundo de aviso |
| Requer confirmação | `Pendente: requer confirmação.`, o motivo e o trecho, se houver | Borda e fundo de aviso |
| Informado ou corrigido | `Origem: informado ou corrigido por você.` | `✎` e borda neutra |

Regras do fluxo:

- **Observações pendentes.** Uma caixa de seleção desmarcada não distingue "não" de "não informado". Depois de uma extração, insetos e manchas deixam de ser opcionais, e a tela deixa de dizer isso: viram um grupo Sim/Não sem opção inicial marcada. Se o relato não trouxe a informação, a análise fica bloqueada até o usuário responder, com erro no resumo e no campo.
- **Indicador nutricional.** Quando o relato não trata do assunto, o campo fica vazio, e não em `desconhecido`: esse valor influencia a análise, então a escolha é do usuário.
- **O que o usuário digitou prevalece.** Um valor informado antes ou durante a extração, ou corrigido depois dela, não é substituído por uma nova extração.
- **`case_id` e `crop` não vêm do modelo.** Com o identificador vazio, a aplicação gera `RELATO-<base36 do horário>`, que o usuário pode editar. `crop` continua fixo em `tomateiro`.
- **Voltar ao manual.** O relato, os valores e as origens são mantidos; só o painel é ocultado. **Limpar dados** remove tudo, inclusive o relato e as origens, e devolve as caixas de seleção.

## Análise neuro-simbólica preliminar

No modo de relato, **Analisar o relato agora** chama `POST /cases/analyze/report`. A tela mostra a hipótese mais pontuada (ou informa que nenhuma se destaca, quando o relato não traz fatos utilizáveis), a situação de cada regra (ativada, não ativada ou indeterminada), a relação entre regras e rede, marcada como provisória enquanto faltarem fatos, e os dados que decidiriam as regras em aberto.

Essa análise não preenche o formulário, não leva a `/resultados` e não substitui a análise do caso confirmado. O formulário fica bloqueado para envio enquanto ela está em andamento.

## Agente LLM

Depende do Ollama e leva dezenas de segundos, por isso não faz parte de `POST /cases/analyze`: a seção **Resultado do agente LLM**, entre o Bayesiano e a comparação, oferece **Executar agente LLM**, que envia o caso confirmado a `POST /cases/analyze/llm`. Nenhuma chamada ocorre ao abrir a página. Uma falha é informada na própria seção, sem afetar os demais blocos, e um novo resultado descarta a opinião anterior.

## Explicação dos resultados

A seção **Explicação em linguagem natural** oferece a ação **Gerar explicação**. Nenhuma chamada é feita ao abrir a página, e novos cliques são ignorados durante a geração, que leva até dois minutos.

A resposta de `POST /cases/analyze` é enviada sem alterações a `POST /cases/explain`. Ao concluir, o botão sai de cena, o foco vai para o texto e a explicação fica guardada na sessão: voltar ao formulário e retornar não gera outra chamada. Um novo resultado descarta a explicação anterior.

## Integração com a API

Os resultados vêm somente de `POST /cases/analyze`, que já traz os três resultados e a rastreabilidade. Não há requisições separadas por agente nem verificação prévia em `/health/ready`: um `503` na própria análise já informa que o serviço não está pronto.

O corpo enviado contém exatamente os campos de `AgriculturalCase`. `crop` é fixado em `tomateiro`, e não existe campo para `expected_class`.

Os tipos de `src/types/api.ts` espelham `app/models/`. Como tipos não existem em tempo de execução, `src/services/responseValidation.ts` confere cada resposta: campos, valores permitidos, as cinco hipóteses, somas iguais a 1 e coerência entre `final_hypothesis`, `agreement` e o resultado neuro-simbólico. As fixtures dos testes são respostas reais do backend.

| Situação | Comportamento |
|---|---|
| Carregamento | Status anunciado, botão indica "Analisando…" e novos envios são ignorados |
| Sucesso | Vai para `/resultados`, com foco no título |
| HTTP `422` | Mensagem geral e, quando possível, erro no campo recusado |
| HTTP `503` | Informa que os agentes não estão prontos |
| HTTP `500` | Informa erro interno, sem resultado |
| HTTP `502` ou `504`, ou 30 s sem resposta | Informa que a API está indisponível |
| Falha de conexão | Pede para verificar a conexão e o backend |
| Resposta fora do contrato, ou outro código HTTP | Informa a incompatibilidade e não exibe nada |

As mensagens são fixas no frontend. O `detail` do backend não é exibido, inclusive o texto em inglês do Pydantic no `422`.

Nas rotas do LLM, a mensagem é escolhida pelo campo `code` da resposta. O limite de espera é de 150 s, maior que o pior caso do backend com a configuração padrão (duas chamadas de 60 s). Se `OLLAMA_TIMEOUT_SECONDS` for aumentado, ajuste `LLM_REQUEST_TIMEOUT_MS` em `src/services/api.ts`.

| Situação | Mensagem | Efeito |
|---|---|---|
| `llm_unavailable` | Ollama indisponível; verificar se está em execução | Formulário e resultados continuam disponíveis |
| `llm_model_not_found` | Modelo não instalado | Idem |
| `llm_disabled` | Integração desativada | Idem |
| `llm_timeout`, ou 150 s sem resposta | O modelo não respondeu a tempo | Idem; o usuário pode repetir |
| `llm_invalid_response`, ou resposta fora do contrato | Resposta inválida, descartada | Nada é aplicado ao formulário nem exibido como explicação |
| HTTP `422` | Conteúdo recusado pela API | Idem |
| Falha de conexão | Verificar a conexão e o backend | Idem |

## Decisões

- **Sem Recharts.** As distribuições têm cinco valores. Uma tabela semântica com barras em CSS é ao mesmo tempo o gráfico e sua alternativa textual, sem dependência adicional.
- **Pontuação em decimal, probabilidade em %.** `0,709` e `79,86%` têm aparências diferentes de propósito, para que a pontuação não seja lida como probabilidade calibrada. Valores muito baixos aparecem como `< 0,01%`, e não como zero.
- **Sem top-1 simbólico.** A saída do agente simbólico é multirrótulo. A interface mostra as hipóteses ativadas e declara "sem hipótese principal"; a conversão top-1 existe apenas na avaliação experimental.
- **Concordância com escopo explícito.** `agreement` compara somente o simbólico e o Bayesiano, e a interface diz isso. Se a hipótese final difere da mais provável da rede, um aviso à parte indica a diferença.
- **Peso aplicado, não configurado.** Exibe `symbolic_weight_applied`, que é 0,15 quando somente a baseline H0 foi ativada.
- **Campos numéricos como texto.** Evita os problemas de `type="number"` com vírgula decimal e leitores de tela. A conversão ocorre na validação, que aceita vírgula ou ponto.
- **Sem valores iniciais.** Os campos numéricos e o indicador nutricional começam vazios, para não sugerir um caso típico. As observações começam desmarcadas, como o padrão `false` da API.
- **Estado em memória.** O caso e o resultado ficam em um contexto React. Sair do formulário e voltar preserva os dados. Um novo envio apaga o resultado anterior antes de começar, para que uma falha não deixe na tela um resultado que não corresponde ao caso atual.
- **Requisição única compartilhada.** `useSingleRequest` concentra a prevenção de envios duplicados e o cancelamento ao sair da tela, para análise, extração e explicação.
- **Modo guardado na sessão.** O modo, o relato e as origens ficam no contexto, junto com o caso: sair do formulário e voltar não perde a revisão em andamento.
- **CORS no backend, sem proxy.** Única mudança no backend: `CORSMiddleware` em `app/main.py`, restrito às origens de desenvolvimento, aos métodos `GET` e `POST` e ao cabeçalho `Content-Type`.

## Acessibilidade

A meta é a **WCAG 2.2 nível AA**. A conformidade **não está declarada**: as verificações automatizadas cobrem parte dos critérios, e a verificação com leitor de tela ainda está pendente (veja abaixo).

Recursos implementados:

- **Estrutura:** `lang="pt-BR"`, *landmarks*, hierarquia de títulos, atalho para o conteúdo principal, botões para ações e links para navegação.
- **Navegação entre páginas:** o título da aba muda e o foco vai para o `h1`, sem roubar o foco na carga inicial. A página atual usa `aria-current` e é marcada também por peso e sublinhado.
- **Formulário:** rótulos associados, limites apresentados antes do preenchimento e ligados por `aria-describedby`, erros em texto com o prefixo "Erro:" e ícone, `aria-invalid`, e resumo de erros que recebe o foco e leva a cada campo.
- **Mensagens:** carregamento e limpeza em `role="status"`, e falhas da API em `role="alert"`.
- **Envio:** o botão usa `aria-disabled`, e não `disabled`, para que o foco não se perca durante a requisição.
- **Resultados:** tabelas com `caption` e cabeçalhos de linha e coluna, barras decorativas (`aria-hidden`) que repetem valores presentes em texto, e seções expansíveis com `<details>` nativo.
- **Sem depender de cor:** hipóteses têm código e nome; estados têm texto e símbolo. As barras usam um único tom.
- **Reflow:** o conteúdo se reorganiza até 320 px. Só tabelas de duas dimensões rolam, dentro de uma região própria que recebe foco pelo teclado.
- **Preferências:** suporte a `forced-colors` nas barras, e rolagem suave somente sem `prefers-reduced-motion`. Não há animações além disso.
- **Áreas de toque:** campos e botões com 44 px de altura e caixas de seleção com 24 px, acima do mínimo da WCAG 2.5.8.

### Verificações

| Verificação | Como | Situação |
|---|---|---|
| Regras automatizadas nos estados principais | `axe-core` no jsdom, em `src/test/accessibility.test.tsx` | Sem violações |
| Contraste dos pares de cores | Cálculo sobre os tokens, em `src/styles/contrast.test.ts` (4,5:1 e 3:1) | Aprovado |
| `axe-core` com contraste renderizado | Chrome real, 1280 px e 320 px, início, formulário com erros e resultados | Sem violações |
| Navegação por teclado | Chrome real: ordem de foco no formulário, `<details>` com Enter, volta ao início sem armadilha | Aprovado |
| Visibilidade do foco | Chrome real: contorno de 3 px em todos os elementos percorridos | Aprovado |
| Refluxo em viewport estreita | Chrome real, 320 px, sem rolagem horizontal da página | Aprovado |
| Zoom de 200% | Simulado com viewport de 640 px, sem rolagem horizontal | Aprovado por simulação |
| Espaçamento de texto (1.4.12) | Chrome real, formulário com os valores da WCAG | Sem perda de conteúdo detectada pelo axe |
| Erros do formulário | Chrome real: foco no resumo, mensagens e correção | Aprovado |
| Regras automatizadas nos estados da Sprint 9 | `axe-core` no jsdom: relato, erro do relato, extração em andamento, campos extraídos e pendentes, falha da extração, explicação em andamento, concluída e com falha | Sem violações |
| Teclado no relato | Testing Library: modo, relato, extração e opções Sim/Não somente pelo teclado | Aprovado |
| Fluxos da Sprint 10 de ponta a ponta | Chrome real (headless), API e `qwen3:4b` reais: análise preliminar do relato e agente LLM | Aprovado |
| `axe-core` com contraste renderizado (Sprint 10) | Chrome real, em 1280 px e 320 px: início, análise preliminar e agente LLM | Sem violações |
| Fluxo da Sprint 9 de ponta a ponta | Chrome real (headless), API e `qwen3:4b` reais: relato, extração, pendências, análise e explicação, com foco no texto ao final | Aprovado |
| `axe-core` com contraste renderizado (Sprint 9) | Chrome real: relato, campos extraídos, pendências, resultados e explicação em 1280 px; campos extraídos e explicação em 320 px | Sem violações |
| Refluxo dos novos estados | Chrome real, 320 px, sem rolagem horizontal da página | Aprovado |

### Pendente de verificação manual

Estes itens exigem uma pessoa e **não foram executados**:

- [ ] **Leitor de tela (NVDA ou Narrador):** percorrer o fluxo completo e confirmar o anúncio do título de cada página, das dicas e erros dos campos, do status de carregamento, do alerta de falha e das tabelas. Incluir os itens da Sprint 9: origem de cada campo, grupos Sim/Não, conclusão da extração e chegada da explicação.
- [ ] **Zoom real de 200% e 400%** pelo navegador, em todas as telas.
- [ ] **Alto contraste do Windows:** conferir barras, foco e botões.
- [ ] **Teclado do início ao fim** em Firefox e Edge, além do Chrome.
- [ ] **Dispositivo móvel:** teclado virtual dos campos numéricos e toque nos controles.

## Testes

```powershell
cd frontend
npm test
```

São 223 testes em 13 arquivos, todos com `fetch` simulado: nenhum depende do backend nem do Ollama. Cobrem as páginas, a validação e seus limites, o corpo enviado, os tratamentos de `422`, `503`, `500`, rede, tempo limite e resposta incompatível, a prevenção de envios duplicados, os cinco blocos de resultado, a navegação por teclado e a análise com `axe-core`.

Os testes da Sprint 9 estão em `src/pages/ReportExtraction.test.tsx` (modos, extração, pendências, origens, confirmação e falhas), `src/components/results/ExplanationSection.test.tsx`, `src/utils/extraction.test.ts`, `src/services/api.test.ts` e `src/test/accessibility.test.tsx`. Os da Sprint 10 estão em `src/components/results/LLMAgentSection.test.tsx` e `src/components/form/ReportAnalysis.test.tsx`.

O CORS é coberto no backend, em `tests/test_cors.py`.

Para testes manuais, [docs/massas_de_teste.md](massas_de_teste.md) reúne casos prontos, com os resultados esperados.

## Limitações

- **`500` inesperado aparece como erro de rede.** O Starlette trata `Exception` fora do `CORSMiddleware`, então a resposta `Erro interno inesperado.` chega sem cabeçalho CORS e o navegador a bloqueia. Falhas de agente (`AgentExecutionError`), `422` e `503` não são afetadas. Nenhuma análise incorreta é exibida; apenas a mensagem é menos precisa.
- **Sem persistência.** Recarregar a página apaga o caso e o resultado. Não há histórico.
- **Somente desenvolvimento local.** O CORS libera apenas o servidor do Vite; `npm run preview` (porta 4173) é bloqueado. Publicar o `dist` exige incluir a origem no backend, definir `VITE_API_BASE_URL` e configurar o servidor para devolver `index.html` nas rotas.
- **Texto do backend em formato próprio.** `explanation` e `summary` são exibidos sem alteração, com ponto decimal e em ordem própria, enquanto a interface usa vírgula.
- **Qualidade da extração.** O modelo pode deixar de identificar dados presentes no relato, por isso a revisão de todos os campos faz parte do fluxo. Medições em [docs/llm.md](llm.md).
- **Agente LLM sob demanda.** Não roda sozinho com a análise, para não fazer o usuário esperar nem depender do Ollama. Em computadores mais rápidos, poderia iniciar automaticamente.
- **Tempo de resposta.** As funções com LLM levam dezenas de segundos em CPU. A espera é anunciada, mas não há barra de progresso nem cancelamento manual.
- **Sem modo escuro.** A interface usa somente o tema claro.
- **Conformidade WCAG não declarada,** pelas pendências acima.
