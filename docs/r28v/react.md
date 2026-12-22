# Rodada 28v — área "react" (apps/web)

Escopo: tickets TIL-REACT-103 … TIL-REACT-108 da seção 20 ampliada da Mesa (s20b §20.5). O Streamlit continua
sendo o produto de referência; o React é a casca (docs/STATUS_DA_MIGRACAO.md). Base: `claude/r28v-integracao`
(9e6e200, com o PR #43). Código: commit `aba089e`.

Comandos rodados em `apps/web`: `npm ci`, `npm run build` (verde), `npm test` (**42/42 verdes**, 3 arquivos),
`npm audit` (0 vulnerabilidades). Nenhum arquivo Python foi tocado → a suíte Python não foi rodada (combinado no prompt).

Arquivos novos: `src/http.ts` (pedidos), `src/validate.ts` (validadores à mão), `src/health.ts` + `src/HealthBadge.tsx`
(saúde composta), `src/MatchBrowser.tsx` (catálogo paginado), `src/ModelCatalog.tsx`, `src/FuzzyDemo.tsx`,
`src/__tests__/{fakeApi.ts, validate.test.ts, http.test.ts, app.test.tsx}`. Alterados: `src/api.ts`, `src/App.tsx`,
`src/LabPanels.tsx`, `src/styles.css`, `vite.config.ts`, `package.json`/`package-lock.json`,
`.github/workflows/full-regression.yml` (job "Build web").

## Como provei que os testes falhavam antes

Copiei para uma pasta temporária os arquivos `App.tsx`, `LabPanels.tsx` e `api.ts` da base (9e6e200) e rodei ali o
`app.test.tsx` novo: **12 de 13 falharam**. O único que passa no código antigo é "troca rápida de filtro não mistura
listas" — a casca antiga já descartava a resposta velha com a variável `active` (não cancelava o pedido, mas não
misturava); fica como teste de regressão. Ressalva honesta: parte das falhas no código antigo também vem de rótulos
de acessibilidade que não existiam (ex.: o seletor de partida não tinha `<label>`), mas o comportamento testado
(paginação, selo, fuzzy no carregamento, "0 catalogados", n_facts, POST duplicado, crédito/limitações) também faltava.
Os testes de `validate.test.ts`/`http.test.ts` testam módulos novos (não existiam antes).

---

## TIL-REACT-103 — lista parada em 30 partidas

**Veredito: CONFIRMADA** (na parte do cliente; a busca unificada no servidor não é desta área).

- Evidência: `apps/web/src/api.ts:57` (base) — `new URLSearchParams({ limit: "30" })`, sem offset nem página
  seguinte; `apps/api/main.py:370-407` aceita `limit ≤ 100` e `offset ≤ 1.000.000` e não devolve cursor, `has_more`
  nem total. A UI não tinha busca por texto.
- Mudança: `fetchMatchesPage` + `parseMatchPage` (`src/api.ts`) e `MatchBrowser` com "Carregar mais partidas".
  - Se a resposta trouxer `next_cursor`/`has_more`, usa o que a API disse e manda `cursor=<valor>` (sem offset).
  - Se não trouxer (API de hoje), segue por `offset` = quantas já carregou; "há mais" é **deduzido** (página cheia) e a
    tela diz isso ("a última página pode vir vazia").
  - Texto: vai como `q`. Só é considerado aplicado se a resposta ecoar o texto (`q` ou `filters.q`/`filters.text`).
    Se a API ignorar, a tela filtra só as partidas já carregadas (sem acento/maiúscula) e avisa
    "A API ainda não filtra por texto…". Nunca quebra.
  - Duplicatas entre páginas (mesmo `match_id`) são descartadas.
- Testes: `app.test.tsx` "Carregar mais … por offset", "usa next_cursor/has_more", "busca por texto…";
  `validate.test.ts` "paginação do catálogo" (6 casos).
- Não validado: API real com cursor (o outro agente ainda não publicou). **Os nomes dos parâmetros `q` e `cursor`
  são suposição** — se a API usar outro nome, basta trocar em `buildMatchesParams`/`echoedQuery`. Filtros na URL e
  histórico do navegador (pedido da Mesa) não foram feitos.
- Risco/reversão: só cliente; reverter o commit volta ao limit=30.

## TIL-REACT-104 — "API online" só pelo /healthz

**Veredito: CONFIRMADA.** Um item da correção pedida já está feito no servidor (ver abaixo).

- Evidência: `apps/web/src/App.tsx:49` (base) chamava `checkApiHealth()` → `api.ts:47` só `/healthz`; o próprio
  `/healthz` (`apps/api/main.py:338-342`) diz que é só liveness. Banco ausente → selo "API online".
- Já corrigido no servidor (contestação parcial da Mesa): "não executar PRAGMA quick_check a cada polling" —
  `main.py:344-362` já guarda o resultado por `TIL_API_READY_TTL` = 300 s e só faz `SELECT 1` no meio.
- Mudança: `src/health.ts::checkHealth` consulta `/healthz` e, se vivo, `/readyz` (5 s cada, cancelável):
  - pronto → "API online · base pronta" (mostra `dataset_version`/`version` se a API um dia mandar);
  - vivo + 503 `database_unavailable` → "API ativa · base indisponível" (ainda baixando ou ausente);
  - vivo + 503 `database_not_ready` → base não passou na conferência; `/readyz` lento → degradado por tempo;
  - `/healthz` não responde → "API fora do ar" (e não consulta `/readyz`).
  - Fora do "pronto": texto acionável + botão "Tentar de novo"; sondagem 30 s, com falha recua até 5 min.
- Testes: `http.test.ts` "saúde: processo × base" (6), `app.test.tsx` (2 de TIL-REACT-104).
- Não validado: navegador real; o caso "dataset ainda baixando" só pelo detalhe `database_unavailable` (é o que a API
  devolve hoje — não existe um estado próprio "baixando").

## TIL-REACT-105 — demonstrações fuzzy/genéticas parecendo análise real

**Veredito: PARCIALMENTE CONFIRMADA** — o #43 já rotulou os dois painéis; faltava o principal do aceite.

- O que o #43 já resolveu: títulos/eyebrows "DEMONSTRAÇÃO", "Exemplo:" no número, entradas ilustrativas escritas,
  elenco do genético declarado fictício.
- O que faltava (confirmado): os cálculos fuzzy **rodavam sozinhos no carregamento** com 75/85 e 65/70/50/45
  (`App.tsx:66-77` da base) — o aceite pede "nunca usar valores fixos silenciosamente no primeiro carregamento".
- Mudança: `FuzzyDemo.tsx` só chama a API ao clicar "▶ Rodar o exemplo fixo"; faixa permanente "DEMONSTRAÇÃO ·
  entradas fixas…" nos dois painéis (borda tracejada); genético mostra formação, semente (42), gerações (150), nº de
  jogadores e de fragilidades fictícias.
- **Nova descoberta ligada ao ticket**: a comparação genético × húngaro é desigual por construção — o húngaro escolhe
  só por nota × encaixe (`src/squad/genetic.py::baseline`, linha ~130) e depois é medido na aptidão COMPLETA (com o
  bônus que só o genético otimiza). O "ganho" sempre tende a favorecer o genético. A tela agora diz isso e mostra
  também a conta só nota × encaixe dos dois (`so_nota_encaixe`, que a API já devolvia).
- Teste: `app.test.tsx` "a demonstração fuzzy não roda no carregamento" (falhava na base).
- Não feito: simulador com entradas editáveis ou conexão com dados reais (decisão de produto).

## TIL-REACT-106 — pedidos, erros e estados

**Veredito: CONFIRMADA** em todos os pontos de evidência da Mesa.

- Evidência (base): pedidos sem cancelamento (`App.tsx:33-43` só ignorava a resposta), `fetchModels().catch(() =>
  setModels([]))` (`App.tsx:65`) → "0 catalogados" quando a API caía; casts `as { items: … }` sem validação
  (`api.ts:61,68`); `LabPanels.tsx:29` `current = matchId ?? analyzable[0]` — a partida escolhida continuava valendo
  mesmo fora da lista filtrada (o `<select>` mostrava outra); chips e botões podiam disparar vários POST seguidos.
- Mudança:
  - `src/http.ts::requestJson`: tempo-limite (15 s; 60 s para IA/relatório/genético; 5 s saúde) + cancelamento por
    quem pediu; erro tipado (`timeout`, `aborted`, `network`, `unauthorized` 401/403, `rate_limited` 429,
    `unavailable` 502/503/504, `not_found`, `http`, `contract`) com `detail` do servidor; `X-Request-ID` de 8
    caracteres em todo pedido, repetido na mensagem de erro.
  - `src/validate.ts`: validadores à mão (sem Zod). Campo ausente/nulo vira `null` ("não informado"), nunca 0;
    tipo errado → erro de contrato com o caminho (`resposta.items[0].name`).
  - Estados separados na tela: carregando, vazio, erro (com "Tentar de novo"), erro ao carregar mais (mantém o que
    já veio), contrato, indisponível, não autorizado, limite (429).
  - Catálogo de modelos com erro mostra "catálogo indisponível" + mensagem; vazio de verdade diz "catálogo vazio".
  - `LabPanels.tsx::reconcileMatch`: partida que sai da lista volta para a primeira disponível com aviso
    ("A partida escolhida saiu da lista com o filtro atual; voltei para …") e cancela o pedido em andamento.
  - Sem POST duplicado: perguntar/relatório/genético/fuzzy ficam bloqueados enquanto um pedido roda.
  - `n_facts` (e `n_fatos` do relatório) nulo → "fatos lidos: não informado".
- Testes: `http.test.ts` (11 de pedidos), `validate.test.ts` (6), `app.test.tsx` (7 de TIL-REACT-106).
- Não validado / pendente: o servidor **não registra** o `X-Request-ID` (só o cliente mostra) — correlação de ponta a
  ponta depende da API; retry automático com backoff só na sondagem de saúde (nos dados o retry é explícito, por
  botão, como a Mesa pediu "sem duplicar POST"); navegação "para trás" não testada (não há rotas no React).

## TIL-REACT-107 — atribuição, versão e limitações

**Veredito: CONFIRMADA.**

- Evidência (base): tipo `Match` sem `attribution` (`api.ts:1-12`) apesar de `main.py:403-406` mandar;
  ficha do modelo mostrava só `limitations[0]` (`App.tsx:129`) e omitia versão, entradas, saídas e código.
- Mudança: cada partida mostra "Fonte: <data_source>" e "Crédito: <attribution>" quando a API manda (ex.: Wyscout
  CC BY 4.0). Ficha do modelo: status traduzido (`modelStatusLabel`: Experimental, Implementado · treinável,
  Descontinuado, Não avaliado, Sem dados suficientes; desconhecido aparece como veio, nunca vira "aprovado"),
  versão ("sem versão registrada" para `unversioned`), código, entradas, saídas, métricas e **todas** as limitações
  num `<details>` com a contagem. Campo ausente = "não informado".
- Teste: `app.test.tsx` "crédito da fonte … TODAS as limitações" (falhava na base).
- Não feito: data de atualização/cobertura por fonte (a rota `/matches` não traz), baseline/validação/conjunto de
  treino do modelo (o catálogo `src/machine_learning/model_catalog.py` não tem esses campos — seria mudança da API).

## TIL-REACT-108 — testes do React

**Veredito: CONFIRMADA** (não havia script de teste).

- Mudança: devDependencies `vitest@5.1.2`, `@testing-library/react@16.3.3`, `@testing-library/dom@10.4.2`,
  `jsdom@31.3.0`; script `"test": "vitest run"`; bloco `test` no `vite.config.ts` (jsdom); API falsa em
  `src/__tests__/fakeApi.ts` (sem nenhum dado real; níveis BOXSCORE/EVENTS fictícios). CI: passo
  "Web tests (Vitest + Testing Library)" no job "Build web" depois do build — **bloqueia**; `npm audit` continua só
  informativo.
- Resultado: 42 testes verdes (validação de JSON, paginação, erros/timeout, saúde, telas).
- Não feito (fica para depois): Playwright (fluxos em navegador), axe-core, contrato gerado do OpenAPI, matriz de
  celular/tablet. O jsdom do Node 22 local pede Node ≥ 22.22 — o CI usa Node 24 (ok).

## Campo `n_facts` nulo (pedido do prompt)

**Tratado.** `parseLabAnswer` aceita número, nulo ou ausente; nulo/ausente → "fatos lidos: não informado". Antes a tela
mostraria "null fatos lidos" se a API mandasse `null` (`LabPanels.tsx:64` da base).

## Descobertas novas

1. **API: `n_facts: 0` fixo no caminho do cérebro** — `apps/api/main.py:488` devolve `"n_facts": 0, "facts": []`
   sempre que o cérebro responde; a casca mostrava "0 fatos lidos" numa resposta cheia de números. Quem cuida da
   API está trocando para `null`; o React já está pronto. (Fora da minha área — não mexi.)
2. **Genético × húngaro desigual por construção** (ver TIL-REACT-105). Só o texto da tela mudou; o algoritmo não.
3. O relatório da IA quebrava a tela se `limites` faltasse (`report.limites.join`) — agora opcional.

## Riscos e reversão

- Tudo está em `apps/web` + um passo do CI. Reverter = `git revert aba089e` (volta a casca anterior e tira o passo).
- O passo de teste no CI passa a bloquear o job "Build web" se algum teste do React quebrar.
- Parâmetros `q`/`cursor` precisam bater com a API do outro agente (ver TIL-REACT-103).

## Decisões do dono (Matheus) não tomadas

- Se as demonstrações fuzzy/genético ficam na tela principal, viram simulador com entradas editáveis ou saem.
- Se o React passa a ter rotas (URL com filtros, voltar do navegador) e Playwright no CI.
- Prioridade da paridade React × Streamlit (hoje a casca continua mínima).
