# Política de exposição da API (rodada 28p, revista na 28v)

Pedido da Mesa (Issue #33): cada rota da API com uma decisão explícita, e testes anônimos/autenticados.
A tabela abaixo é a mesma de `apps/api/policy.py` (o teste `tests/test_r28p_api_policy.py` falha se uma rota nova
aparecer sem decisão).

Rodada 28v (TIL-SEC-089): a decisão deixou de ser só documentação. `policy.decide()` é a única regra, e a API a aplica
em **toda** rota por uma dependência global (`apps/api/main.py::_guard`). Rota que não está na tabela recebe **403**
(falha fechada também para rota nova esquecida).

## Fontes públicas (padrão: `TIL_API_FONTES` ausente ou qualquer valor diferente de `todas`)

| Rota | Categoria | Anônimo | Com `TIL_API_PRIVADA=1` | Observação |
|---|---|---|---|---|
| `GET /healthz` | Saúde | sim | sim | só diz que o processo respondeu |
| `GET /readyz` | Saúde | sim | sim | processo × base × configuração, sem caminho; `quick_check` no máximo a cada 5 min |
| `GET /api/v1/matches` | Pública licenciada | sim | sim | só fontes ALLOW/ATTRIB (`license_policy`), filtro antes de paginar |
| `GET /api/v1/sources` | Pública licenciada | sim | sim | fonte barrada não aparece nem na contagem |
| `GET /api/v1/models` | Cálculo | sim | sim | cartões dos modelos, sem pesos nem dados |
| `POST /api/v1/ai/fuzzy/player` | Cálculo | sim | sim | só calcula sobre os números enviados |
| `POST /api/v1/ai/fuzzy/pressure` | Cálculo | sim | sim | idem |
| `POST /api/v1/ai/lab/ask` | Pesada | sim (com limite) | **401 sem token** | partida de fonte barrada = 404 |
| `GET /api/v1/matches/{id}/report` | Pesada | sim (com limite) | **401 sem token** | idem |
| `POST /api/v1/ai/genetic/lineup` | Pesada | sim (com limite) | **401 sem token** | só o elenco enviado |
| `GET /api/v1/me` | Login | **401** | **401** | devolve só `sub`/`email`/`role` do token |

Com `TIL_API_PRIVADA=1` qualquer conta autenticada (inclusive o papel `usuario`) entra nas rotas pesadas: elas só
mostram fontes públicas.

## Fontes privadas (`TIL_API_FONTES=todas`, só a API privada do dono)

| Rota | Exige |
|---|---|
| `GET /api/v1/matches`, `GET /api/v1/sources` | token válido **e** papel privado |
| `POST /api/v1/ai/lab/ask`, `GET /api/v1/matches/{id}/report`, `POST /api/v1/ai/genetic/lineup` | token válido **e** papel privado |
| `GET /api/v1/me` | token válido |
| `GET /healthz`, `GET /readyz`, `GET /api/v1/models`, fuzzy | nada (não leem a base) |

* Vale **com ou sem** `TIL_API_PRIVADA`: não existe mais combinação em que fontes privadas saiam sem login.
* Papel privado = `app_metadata.role` do Supabase (só o servidor do Supabase grava) em `TIL_API_PAPEIS_PRIVADOS`,
  padrão `admin,analista`. Conta comum (`usuario`) ou papel desconhecido = **403**. Valor inválido na variável volta
  ao padrão.
* Token sem assinatura válida, expirado, sem `exp`/`sub`, de outro emissor (`iss`) ou de outro público (`aud`) = **401**.
* **Sem autenticação configurada** (`SUPABASE_URL` vazio): a API **não sobe** (`create_app` levanta erro). Se a
  configuração mudar com o processo no ar, as rotas de dados respondem **503** e `/readyz` responde 503 com
  `configuracao: "insegura"`.

## Perfil público: nada se infere da fonte privada

Com fontes públicas, a base com partidas privadas responde **exatamente igual** à base sem elas: páginas, cursores,
`has_more`, filtros por texto/nível/fonte, contagem de `/sources` e a resposta 404 de uma partida privada (idêntica à de
um id inexistente). O teste `test_sec089_fonte_privada_nao_se_infere_por_contagem_pagina_cursor_ou_erro` compara as
duas bases.

## Contrato de `GET /api/v1/matches` (TIL-API-109)

* Ordem determinística: `match_date` decrescente, depois `match_id` decrescente; partida sem data vai para o fim.
* `cursor` (opaco, vem em `next_cursor`) pagina por posição: estável quando entram partidas novas no topo. `has_more`
  diz se há próxima página. `limit` + `offset` continuam aceitos (compatibilidade); `cursor` com `offset` = 400.
* Filtros: `q` (time ou competição), `team`, `competition` — sem acento e sem caixa ("sao paulo" acha "São Paulo");
  `%` e `_` são texto, não curinga. Até 80 caracteres. `data_level`, `data_source` como antes.
* A resposta devolve `q`, `team` e `competition` como recebidos (o cliente React só considera a busca aplicada quando
  o `q` volta igual) e `next_cursor` (texto ou `null`) + `has_more` (verdadeiro/falso).
* Sem contagem total (de propósito: contar 400 mil+ linhas a cada página é caro).

## Erros

Todo erro tem `detail` (como antes) e `error: {status, code, message, request_id}`. `X-Request-ID` do cliente (letras,
números, `. _ : -`, até 64) é aceito — senão o servidor cria um —, volta no cabeçalho da resposta e vai para o
registro `til.api` (só id, método, rota e status; nunca consulta, corpo ou token). Códigos estáveis: `pedido_invalido`,
`cursor_invalido`, `cursor_com_offset` (400) · `nao_autenticado` (401) · `sem_permissao`, `papel_sem_acesso`,
`rota_sem_politica` (403) · `nao_encontrado` (404) · `entrada_invalida` (422, `detail` é a lista de campos) ·
`muitas_chamadas` (429) · `indisponivel`, `base_indisponivel`, `configuracao_insegura` (503). O 413 do limite de corpo
é respondido antes do app e traz só `detail`.

## `/readyz`

`{"status": "ready"|"not_ready", "processo": "vivo", "base": "pronta"|"ausente"|"em_preparo"|"corrompida",
"configuracao": "ok"|"insegura", "versao_esquema": <user_version>}` — 200 só com base pronta e configuração segura.
Nenhum caminho de arquivo nem valor de variável aparece. "em_preparo" = existe o arquivo parcial do download
(`.partial`/`.gz`/`.tmp` ao lado da base).

## Limites

Todas as rotas pesadas têm limite de 30 chamadas/min por origem (`TIL_API_LIMITE`), no máximo 4 ao mesmo tempo
(503) e corpo até 64 KiB (413).

Decisões que continuam com o dono (não mudam sem ele): o padrão `TIL_API_PRIVADA=0` (o painel React ainda não envia
token), os papéis em `TIL_API_PAPEIS_PRIVADOS` e qualquer mudança no Supabase/RLS.
