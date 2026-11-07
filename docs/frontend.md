# Interface web (frontend)

Aplicação React que permite preencher um caso agrícola, enviá-lo à API e comparar os resultados dos três agentes. Fica em `frontend/`, no mesmo repositório do backend, e não contém nenhuma regra de análise: tudo o que exibe vem de `POST /cases/analyze`.

> [!IMPORTANT]
> Os resultados são **experimentais** e baseados em dados **sintéticos**. A interface não apresenta diagnóstico nem recomendação agronômica e não substitui a avaliação técnica. Esta sprint não usa LLM nem IA generativa.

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
    │   ├── form/             # CaseForm, ErrorSummary
    │   ├── layout/           # Layout, PageHeading
    │   └── results/          # Um componente por bloco de resultado
    ├── context/              # Caso e resultado atuais, em memória
    ├── hooks/                # useAnalysisRequest, useAnalysisSession
    ├── pages/                # Início, análise, resultados, não encontrada
    ├── services/             # Cliente HTTP e conferência da resposta
    ├── styles/               # Tokens e estilos globais
    ├── test/                 # Utilitários, testes de acessibilidade e fixtures
    ├── types/                # Contratos da API
    └── utils/                # Validação, formatação e rótulos
```

## Telas

| Rota | Tela | Conteúdo |
|---|---|---|
| `/` | Início | Propósito, os três agentes, caráter experimental |
| `/analise` | Formulário | Campos de `AgriculturalCase`, envio e limpeza |
| `/resultados` | Resultados | Blocos abaixo; sem análise, orienta a preencher o formulário |

O bloco de resultados é composto por:

- **Aviso experimental:** texto literal de `disclaimer`.
- **Resultado neuro-simbólico:** hipótese final, pontuação, concordância, peso aplicado, explicação do agente e composição das pontuações (expansível).
- **Resultado simbólico:** hipóteses ativadas, com regras, descrições e valores observados.
- **Resultado Bayesiano:** as cinco probabilidades e os estados observados pela rede.
- **Comparação entre agentes:** resultado de cada agente e tabela por hipótese.
- **Rastreabilidade (expansível):** versões, dataset, seed e casos de treinamento.

## Integração com a API

A interface usa somente `POST /cases/analyze`, que já traz os três resultados e a rastreabilidade. Não há requisições separadas por agente nem verificação prévia em `/health/ready`: um `503` na própria análise já informa que o serviço não está pronto.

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

## Decisões

- **Sem Recharts.** As distribuições têm cinco valores. Uma tabela semântica com barras em CSS é ao mesmo tempo o gráfico e sua alternativa textual, sem dependência adicional.
- **Pontuação em decimal, probabilidade em %.** `0,709` e `79,86%` têm aparências diferentes de propósito, para que a pontuação não seja lida como probabilidade calibrada. Valores muito baixos aparecem como `< 0,01%`, e não como zero.
- **Sem top-1 simbólico.** A saída do agente simbólico é multirrótulo. A interface mostra as hipóteses ativadas e declara "sem hipótese principal"; a conversão top-1 existe apenas na avaliação experimental.
- **Concordância com escopo explícito.** `agreement` compara somente o simbólico e o Bayesiano, e a interface diz isso. Se a hipótese final difere da mais provável da rede, um aviso à parte indica a diferença.
- **Peso aplicado, não configurado.** Exibe `symbolic_weight_applied`, que é 0,15 quando somente a baseline H0 foi ativada.
- **Campos numéricos como texto.** Evita os problemas de `type="number"` com vírgula decimal e leitores de tela. A conversão ocorre na validação, que aceita vírgula ou ponto.
- **Sem valores iniciais.** Os campos numéricos e o indicador nutricional começam vazios, para não sugerir um caso típico. As observações começam desmarcadas, como o padrão `false` da API.
- **Estado em memória.** O caso e o resultado ficam em um contexto React. Sair do formulário e voltar preserva os dados. Um novo envio apaga o resultado anterior antes de começar, para que uma falha não deixe na tela um resultado que não corresponde ao caso atual.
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

### Pendente de verificação manual

Estes itens exigem uma pessoa e **não foram executados**:

- [ ] **Leitor de tela (NVDA ou Narrador):** percorrer o fluxo completo e confirmar o anúncio do título de cada página, das dicas e erros dos campos, do status de carregamento, do alerta de falha e das tabelas.
- [ ] **Zoom real de 200% e 400%** pelo navegador, em todas as telas.
- [ ] **Alto contraste do Windows:** conferir barras, foco e botões.
- [ ] **Teclado do início ao fim** em Firefox e Edge, além do Chrome.
- [ ] **Dispositivo móvel:** teclado virtual dos campos numéricos e toque nos controles.

## Testes

```powershell
cd frontend
npm test
```

São 123 testes em 8 arquivos, todos com `fetch` simulado. Cobrem as páginas, a validação e seus limites, o corpo enviado, os tratamentos de `422`, `503`, `500`, rede, tempo limite e resposta incompatível, a prevenção de envios duplicados, os cinco blocos de resultado, a navegação por teclado e a análise com `axe-core`.

O CORS é coberto no backend, em `tests/test_cors.py`.

Para testes manuais, [docs/massas_de_teste.md](massas_de_teste.md) reúne casos prontos, com os resultados esperados.

## Limitações

- **`500` inesperado aparece como erro de rede.** O Starlette trata `Exception` fora do `CORSMiddleware`, então a resposta `Erro interno inesperado.` chega sem cabeçalho CORS e o navegador a bloqueia. Falhas de agente (`AgentExecutionError`), `422` e `503` não são afetadas. Nenhuma análise incorreta é exibida; apenas a mensagem é menos precisa.
- **Sem persistência.** Recarregar a página apaga o caso e o resultado. Não há histórico.
- **Somente desenvolvimento local.** O CORS libera apenas o servidor do Vite; `npm run preview` (porta 4173) é bloqueado. Publicar o `dist` exige incluir a origem no backend, definir `VITE_API_BASE_URL` e configurar o servidor para devolver `index.html` nas rotas.
- **Texto do backend em formato próprio.** `explanation` e `summary` são exibidos sem alteração, com ponto decimal e em ordem própria, enquanto a interface usa vírgula.
- **Sem modo escuro.** A interface usa somente o tema claro.
- **Conformidade WCAG não declarada,** pelas pendências acima.
