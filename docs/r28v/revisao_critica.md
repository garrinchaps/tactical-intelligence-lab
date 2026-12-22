# Revisão crítica independente — rodada 28v (`claude/r28v-integracao` @ 95424c9)

Base de comparação: `b022336` (main). 57 commits, 123 arquivos, +12.835 / −938. Revisão feita num worktree destacado,
só leitura (nenhum commit, push, stash ou reset). `.env` e a base real não foram abertos.

## Números medidos aqui

| Verificação | Resultado |
|---|---|
| `python -m pytest -q -p no:cacheprovider -x -W error::pandas.errors.Pandas4Warning` | **1.355 passed, 0 failed**, 30 avisos (sklearn), 213,7 s |
| `python -m src.intelligence.lab_ai.benchmark` | **232/232** (10 Atlético-MG × Boca + 222 da prova ampla), mediana 0,001 s, pior 0,269 s |
| `apps/web`: `npm ci` | ok, 0 vulnerabilidades |
| `apps/web`: `npm run build` | ok (253 kB JS) |
| `apps/web`: `npm test` | **INSTÁVEL**: 1ª execução 1 falha / 41 ok; depois 3 execuções: falhou, falhou, 42/42. Os testes que caem alternam (`n_facts nulo aparece como 'não informado'` e `POST da IA não é duplicado`) |

O relatório react.md diz "42/42 verdes" — foi uma execução de sorte.

---

## BLOQUEANTE

### B1. Teste do React instável → CI da `main` fica vermelho ~3 de 4 vezes
- `apps/web/src/__tests__/app.test.tsx:158-167` e `:169-180`; código em `apps/web/src/LabPanels.tsx:49-64` e `:69-80`.
- Causa: o `<select>` "Partida para analisar" aparece assim que `analyzable` tem itens, mas `matchId` só é preenchido
  no `useEffect` (`reconcileMatch`) DEPOIS da renderização. `findByLabelText` pode resolver antes do efeito; o clique
  no chip chama `ask()` com `current === null` e não faz nada → o `waitFor` estoura em 1 s. O mesmo vale para o
  usuário real: um clique logo depois que a lista chega é ignorado sem aviso.
- O `full-regression.yml:91` roda `npm test`, então o job `web-build` falha de forma aleatória.
- Correção mínima: (a) no teste, esperar o select ter valor antes de clicar
  (`await waitFor(() => expect(select.value).not.toBe(""))`); (b) no componente, derivar
  `current = matchId ?? analyzable[0]?.match_id ?? null` (sem esperar o efeito) ou desabilitar chips e botões enquanto
  `current === null`. Rodar `npx vitest run` 10 vezes seguidas antes do merge.

---

## IMPORTANTE

### I1. `TIL_API_FONTES=todas` quebra o uso que o CLAUDE.md descreve, e o React não tem como entrar
- `apps/api/policy.py:13-14, 72` + `apps/api/main.py:413`: com `todas`, toda rota que lê a base exige login com papel
  privado, e o app nem sobe sem `SUPABASE_URL`. É o fail-closed pedido pela Mesa, e está certo.
- Mas `CLAUDE.md:1379` ainda diz "`TIL_API_FONTES=todas` = API privada do dono". O cliente React
  (`apps/web/src/http.ts`) não manda `Authorization` em lugar nenhum (só mapeia 401/403 para "unauthorized"). Na
  prática o dono que liga `todas` passa a ver "sem autorização" em todas as telas do React.
- Nenhum script, workflow ou ferramenta do repositório usa `todas` (conferido com grep), então nada mais quebra.
- Correção mínima: atualizar CLAUDE.md §7 (27x) e `docs/API_POLITICA.md` com a regra nova e escrever no React que
  `todas` exige login (ou adiar a mudança até existir login no React).

### I2. CLAUDE.md não registra a rodada 28v, e o texto da 28u ficou desatualizado
- O diff do CLAUDE.md só traz a 28u. Não há seção 28v, e a contagem de testes diz 1.121.
- `CLAUDE.md:1761` ainda promete `weight_sensitivity` na tela (TIL-SCOUT-079 tirou essa promessa do código).
- `CLAUDE.md:1762` lista "nota 40 no melhor XI (060)" como pendente, mas o TIL-SQUAD-098 resolveu isso.
- A regra do §8 manda atualizar §6/§7.
- Correção: bloco "Rodada 28v" com os tickets por área, 1.355 testes, a instabilidade do React e os pendentes abaixo.

### I3. Tickets da Mesa que ninguém atacou (nenhum relatório docs/r28v nem commit cita)
- TIL-ACCESS-087 (acessibilidade da proveniência)
- TIL-UX-116 (acessibilidade e celular de todos os fluxos)
- TIL-UX-084 e TIL-QA-122 (homologação visual com dados autorizados; só há prints de fixture no tático e no catálogo)
- TIL-UX-115 (mapa de navegação, 24 rotas)
- TIL-UX-117 (padrão universal de vazio/parcial/indisponível)
- TIL-QA-120 (matriz de cenários por módulo)
- TIL-QA-121 (benchmark por intenção e motor; a prova continua só com o total 232/232)
- TIL-CI-083 (CI dos PRs 28u num SHA único)
- TIL-ARCH-118 (decomposição dos módulos grandes)

Atacados só em parte, como os próprios especialistas declaram:
- TIL-GUARD-093: não confere a quem pertence o número (time, jogador, período).
- TIL-AI-094: `facts` não instrumentado.
- TIL-OPS-088: monitor sim; causa do erro de 22/12 não achada.
- TIL-OPS-110: sem checkpoint nem trava.
- TIL-PERF-111: só o `block_transition`.
- TIL-POSTHOG-112/113: o gancho do Assistente não foi aplicado (`docs/TELEMETRIA.md:40`), e não há painéis com dados.
- TIL-ID-100: só `planner.lab_rating`; os casos de alto risco em `scout/engine.py` 2084/3643/3725 ficaram.
- TIL-PLAN-099.
- TIL-FUT-068: só o rótulo.
- 047b: diagrama de confiabilidade.

### I4. Ausente vira zero no Scout (regra de honestidade)
- `src/scout/engine.py:3167`: `pd.to_numeric(r[col], errors="coerce").fillna(0) + bonus`. Uma sugestão sem
  `score_scout` passa a valer 0 (+ voto) e entra na ordem como se tivesse nota.
- Além disso, os votos são casados por `_core` (núcleo do nome, `engine.py:3157`): dois homônimos no mesmo mercado
  dividem o 👍/👎. É o mesmo problema do TIL-ID-100.
- `engine.py::build_simulation` faz `fillna(45)` na nota (achado do próprio dados.md, não corrigido). Fica igual ao
  "40 artificial" que o TIL-SQUAD-098 tirou do planner.
- Correção mínima: somar o bônus só onde há nota (`r[col] = s + bonus.where(s.notna())`); usar `pid` quando existir;
  em `build_simulation`, a mesma política do `UNRATED_SELECTION`.

---

## MENOR

1. **Próximos jogos podem duplicar** (`src/squad/matchday.py:867-873`, `src/squad/load.py:93-96`):
   - Antes, ficava 1 jogo por dia. Agora o agrupamento é por `team_core` do rival, sem os apelidos aprendidos
     (`team_alias`). Exemplo conferido: "FC Cologne" × "1. FC Köln" dão núcleos diferentes ("cologne" ≠ "koln") →
     o mesmo jogo aparece 2× (ESPN e FotMob).
   - Correção: no `_side`, usar `same_team_names`/`team_alias` para o rival.
2. **`score_probs.stage_info`**:
   - O teste de FINAL vem antes do teste de mata-mata, então "fase final" vira "final".
   - "rodada"/"jornada" em `_STAGE_LEAGUE` faz rodada de copa virar "pontos corridos".
   - `venue_state` conta o próprio jogo em `fixtures.venue`, o que empurra para "casa_confirmada" (≥ 2).
   - Correção: ordem dos testes e excluir o jogo atual da contagem.
3. **Telemetria** (`src/ui/telemetry.py:37`): `GUARD_STATUS` não tem `parcial` nem `degradado`. Quando o gancho do
   Assistente for ligado, esses estados viram "desconhecido". Acrescentar os dois.
4. **Divergências** (`src/ui/pages/match_center.py:373-379`): `_sources_panel` sai antes de `record_divergences` se a
   comparação vem vazia, então "nao_comparavel" nunca é gravado pela tela (declarado no dados.md). Mover a chamada
   para antes do `if tab.empty`.
5. **`_comp_compatible`** (`src/data_hub/consolidate.py:37-47`): "Copa do Mundo" × "FIFA World Cup" e
   "Liga Profesional" × "Primera División" dão incompatível (conferido). A irmã deixa de ser achada e a comparação se
   perde. O efeito é seguro (perde a comparação, não junta errado), mas o Assistente e o mapa de chutes perdem a fonte
   irmã. Usar `comp_names.comp_key` com os sinônimos PT/EN.
6. **Testes fracos (conferem texto do código, não o comportamento)**:
   - `tests/test_r28v_prejogo.py:15-22, 88-90, 293, 319` (substrings de `squad.py`);
   - `tests/test_r28v_assistente.py:87, 342` (`inspect.getsource`);
   - `tests/test_r28v_operacao.py:463-466` (ganchos por substring).
   Passam mesmo com a tela quebrada. Pelo menos um teste de cada deveria chamar a função com dados.
7. **`scout.py:1508`**: `round(float(n.get("urgencia") or 0))` na chave de cache. É inofensivo, mas
   `_score_breakdown` usa `round(v.get("valor", 0))` e quebra se `valor` for `None`. Usar `_d(...)`/"—".
8. **Heatmap 8×8 do placar a 360 px**: não validado por ninguém (só o 6×6 antigo tinha print).
9. **`drop_played`** usa `frozenset` dos times sem categoria (N6 do prejogo): um jogo do sub-20 jogado pode tirar o
   jogo do profissional.

## Conferências de regra
- Nenhum `pyyaml`/`bs4` novo. Dependências novas só de teste no web: vitest, jsdom, @testing-library. Nenhuma linha
  nova com cara de chave (prefixo Google, `hf_…`, `phc_…`).
- Telemetria desligada por padrão, catálogo fechado, sem texto livre: ok.
- Ordem senha → `prefetch` em `app.py:326`: ok.
- `present()` fecha em erro (tira os números e avisa): ok.
- `final_check.CAPTIONS` cobre parcial e degradado e o Assistente mostra; o `ai_analyst` não passa pelo `finalize`,
  então nunca chega a parcial/degradado (coerente).
- React × API: os nomes `q`, `cursor`, `next_cursor`, `has_more`, `limit`, `offset`, `data_level` batem
  (`apps/web/src/api.ts:73-83, 96-140`).
