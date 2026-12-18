# Política de exposição da API (rodada 28p)

Pedido da Mesa (Issue #33): cada rota da API com uma decisão explícita, e testes anônimos/autenticados.
A tabela abaixo é a mesma de `apps/api/policy.py` (o teste `tests/test_r28p_api_policy.py` falha se uma rota nova
aparecer sem decisão).

| Rota | Categoria | Anônimo | Com `TIL_API_PRIVADA=1` | Observação |
|---|---|---|---|---|
| `GET /healthz` | Saúde | sim | sim | só diz que o processo respondeu |
| `GET /readyz` | Saúde | sim | sim | abre o banco (só leitura); `quick_check` no máximo a cada 5 min |
| `GET /api/v1/matches` | Pública licenciada | sim | sim | só fontes ALLOW/ATTRIB (`license_policy`), filtro antes de paginar |
| `GET /api/v1/sources` | Pública licenciada | sim | sim | fonte barrada não aparece nem na contagem |
| `GET /api/v1/models` | Cálculo | sim | sim | cartões dos modelos, sem pesos nem dados |
| `POST /api/v1/ai/fuzzy/player` | Cálculo | sim | sim | só calcula sobre os números enviados |
| `POST /api/v1/ai/fuzzy/pressure` | Cálculo | sim | sim | idem |
| `POST /api/v1/ai/lab/ask` | Pesada | sim (com limite) | **401 sem token** | partida de fonte barrada = 404 |
| `GET /api/v1/matches/{id}/report` | Pesada | sim (com limite) | **401 sem token** | idem |
| `POST /api/v1/ai/genetic/lineup` | Pesada | sim (com limite) | **401 sem token** | só o elenco enviado |
| `GET /api/v1/me` | Login | **401** | **401** | devolve só `sub`/`email`/`role` do token |

Todas as rotas pesadas têm limite de 30 chamadas/min por origem (`TIL_API_LIMITE`), no máximo 4 ao mesmo tempo
(503) e corpo até 64 KiB (413). `TIL_API_FONTES=todas` libera todas as fontes (só para a API privada do dono).

Decisões que continuam com o dono (não mudam sem ele): o padrão `TIL_API_PRIVADA=0` (o painel React ainda não envia
token) e qualquer mudança no Supabase/RLS.
