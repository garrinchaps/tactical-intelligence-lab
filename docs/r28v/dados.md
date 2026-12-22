# Rodada 28v — integridade de dados (área "dados")

Base: `claude/r28v-integracao` (9e6e200). Avancei o ramo do worktree para ela por *fast-forward*, sem checkout, porque o
worktree tinha sido criado na `main` (b022336), que ainda não tem o `overview_kpis` do PR #45. Testes novos:
`tests/test_r28v_dados.py` (23 testes). Cada teste novo foi rodado contra o arquivo antigo (`git show HEAD:<arquivo>`
copiado no lugar e depois restaurado) e **falhou**, exceto dois testes de guarda, que estão marcados abaixo.

Nada foi lido ou gravado na base real. Tudo foi feito com bases temporárias (`tmp_path`).

---

## TIL-DATA-095: ausente, zero real e "não aplicável" nos números por jogador

**Veredito: CONFIRMADA.**

**Evidência.** `src/squad/matchday.py::recent_player_stats` (antes linhas 181–208):
- usava `s.get("totalGoals", 0) or 0` e o mesmo padrão para os outros 7 campos;
- um JSON ilegível virava `{}`, ou seja, tudo zero;
- `groupby().sum()` juntava ausente com zero.

`player_table` (antes linhas 331–343) fazia `(0, 0)` e `... if ss is not None else 0` para gols, assistências,
finalizações e amarelos quando o atleta não tinha linha de números.

Cenário reproduzido: a fonte manda gols, mas não manda cartões. `amarelos` saía `0` para todo mundo, como se a fonte
dissesse "sem cartões".

Também confirmado: a chave de cartões da FotMob é `yellow_cards`/`red_cards` (`fotmob.py::PLAYER_MAP`), mas o código
só lia `yellowCards`. Na FotMob, os cartões eram *sempre* zero.

**Causa raiz.** O valor padrão `0` no `get` e o `sum()` sem `min_count`.

**O que mudou.**
- Novos estados: `OBSERVED_ZERO` ("zero observado"), `OBSERVED_NONZERO`, `NOT_PROVIDED` ("não fornecido") e
  `SOURCE_ERROR` ("erro na fonte").
- `stat_state(stats, campo)` devolve `(valor, estado)`. `PLAYER_STAT_KEYS` lista as chaves aceitas para cada campo
  (ESPN em camelCase e a grafia da FotMob para os cartões).
- `recent_player_stats`:
  - campo ausente fica `NaN`, e a soma usa `min_count=1` (tudo ausente continua ausente);
  - JSON inválido ou que não é um dict conta como erro;
  - novas colunas de cobertura: `jogos_com_numeros`, `json_invalido` e `cob_<campo>`.
- `player_table`:
  - `gols`, `assistencias`, `finalizacoes`, `amarelos`, `gols_ult5` e `assist_ult5` ficam `None`/`NaN` sem registro
    (helper `_known_int`);
  - nova coluna `jogos_com_numeros`.
- Nota (qualidade e fase), em `_production_component`:
  - a produção (gols + 0,7 × assistências) só existe com **os dois** campos registrados;
  - quem não tem o dado recebe a **mediana do elenco**, um peso neutro declarado. Isso vale quando há ≥ 5 jogadores com
    o dado e ≥ 50% dos titulares da janela o têm;
  - com cobertura menor, a produção sai da conta **de todos** e os pesos são renormalizados;
  - o porquê (`nota_base`) diz qual regra foi usada;
  - com isso, a ausência nunca baixa nem sobe a nota de ninguém em relação aos colegas.
- Consumidores preservados e corrigidos (nenhum quebrava com `NaN`, mas alguns mostravam "nan" ou contavam errado):
  - `reasons`: `NaN` é verdadeiro em Python, então o texto "nan gol(s)" podia aparecer;
  - `sector_weaknesses`: amarelo sem registro não vira pendurado, e o texto mostra um inteiro;
  - `threats`: ordena pelo que foi registrado e devolve `None` em vez de `NaN`;
  - `src/ui/pages/squad.py` (cartão "Quem decide do lado deles"): mostra "sem registro de" no lugar de `None`.
- A suspensão por vermelho (`suspensions`) e por amarelos (`yellow_suspensions`) lê `match_timeline`, não os números
  por jogador, então não foi afetada. Conferido com `grep`.
- Usos de `recent_player_stats`/`player_table`: só `matchday.player_table` e `ui/pages/squad.py` (linhas 258 e 527).
  O Assistente não chama essas funções.

**Testes.** Falhavam antes e passam depois:
- `test_stat_state_ausente_zero_e_erro`;
- `test_recent_player_stats_json_vazio_zero_e_invalido` (`{}` → ausente; `{"totalGoals":0}` → zero; inválido →
  ausente com `json_invalido`);
- `test_soma_parcial_conta_so_os_jogos_com_o_campo`;
- `test_player_table_sem_cartoes_na_fonte_nao_vira_zero`;
- `test_player_table_sem_linha_de_numeros_e_none_e_nao_penaliza`;
- `test_pouca_cobertura_tira_producao_de_todos`;
- `test_threats_nao_mostra_nan`.

Teste de guarda, que já passava antes e continua passando: `test_campo_ausente_nao_muda_a_nota_de_ninguem` (um campo
ausente que não entra na nota não muda nem qualidade nem fase).

**Não validado.**
- O efeito na base real (quantos atletas mudam de qualidade/fase) não foi medido.
- Não verifiquei, com resposta real, se a FotMob omite também `goals=0`. O comentário da rodada 13 em
  `player_highlights` diz que ela omite estatística zerada. Por isso **não** tratei omissão como zero: na FotMob, um
  gol ausente vira "sem registro" e entra a mediana do elenco.
- Limite que continua: a produção divide pelo número de jogos da janela de escalações, mesmo quando os números cobrem só
  parte desses jogos (já era assim antes).

**Riscos.**
- A ordem do "Melhor possível"/"Provável" pode mudar para atletas sem números. Antes eles eram puxados para baixo pelo
  zero; agora recebem a mediana ou a regra comum.
- Reversão: `git revert` do commit do TIL-DATA-095.

**Decisão do dono.** Se a FotMob deve ser tratada como "omissão = zero" (convenção da fonte) depois de uma conferência
com resposta real.

---

## TIL-SQUAD-098: a nota 40 artificial no melhor XI

**Veredito: CONFIRMADA.**

**Evidência.** Em `src/squad/planner.py::best_xi`, `pd.to_numeric(sq.get("nota")).fillna(40)` alimentava o algoritmo
húngaro.

Cenário: centroavante medido com nota 30 contra centroavante sem nota. O sem nota entrava, porque 40 > 30, e saía com
`nota: None`, sem nenhuma explicação.

**O que mudou.**
- `UNRATED_SELECTION = 0.0` é o peso neutro declarado, usado só na escolha.
- `UNRATED_TIEBREAK = 0.01 × encaixe` desempata entre atletas sem nota.
- Política: atleta sem nota só entra quando não há alternativa com nota para a vaga, ou quando outra evidência o põe lá
  (o `bonus`, por exemplo a titularidade recente em `probable_xi` ou o ajuste ao rival).
- Cada vaga devolve:
  - `nota`: a observada, ou `None`;
  - `nota_escolha`: o número usado no algoritmo;
  - `sem_nota`;
  - `motivo_sem_nota`, que é um destes três: "por falta de alternativa com nota", "por outra evidência (titularidade
    recente/ajuste ao rival)" ou "pelo encaixe na posição";
  - `porque`, com o motivo, para aparecer no cartão "Por que cada jogador foi escolhido".
- Escolha manual na tela (`squad.py`, "Ajustar à mão"): atualiza `sem_nota` e limpa `motivo_sem_nota`.

**Testes.** Falhavam antes e passam depois:
- `test_best_xi_sem_nota_so_entra_sem_alternativa`;
- `test_best_xi_todos_sem_nota_escolhe_pelo_encaixe_e_marca`;
- `test_best_xi_mistura_e_vaga_sem_jogador` (3 atletas para 11 vagas: 8 vagas ficam vazias);
- `test_best_xi_sem_nota_com_titularidade_explica_a_outra_evidencia`.

**Não validado.** A tela no navegador.

**Riscos.**
- Antes, um atleta sem nota passava qualquer um com nota abaixo de 40. Agora isso não acontece, então o XI pode mudar.
  É o objetivo do ticket.
- Reversão: revert do commit.

**Nova descoberta, fora da minha lista e não alterada.** `src/scout/engine.py::build_simulation` faz o mesmo com
`fillna(45)` (linhas ~2851 e 2867: `x["nota"].fillna(45)` e `_num(...) or 45`). Fica para quem cuida do Scout; a
regra do brief não permite mexer na ordem do Scout aqui.

---

## TIL-SQUAD-099: documentação e pesos da nota do elenco

**Veredito: CONFIRMADA.**

**Evidência.**
- A docstring de `planner.lab_rating` dizia valor 0,55, uso 0,20, estatística 0,35 e externa 0,10 (soma 1,20).
- O código usava `{"valor": 0.35, "uso": 0.20, "externa": 0.10, "desempenho": 0.35}` (soma 1,00).

**O que mudou.**
- `LAB_RATING_WEIGHTS` é a fonte única dos pesos.
- A docstring é gerada a partir dela (`lab_rating.__doc__ = _LAB_RATING_DOC.format(...)`).
- `applied_weights(componentes)` devolve os pesos renormalizados, que somam 1. `applied_weights_text` gera o texto da
  nova coluna `pesos_aplicados` (por exemplo "valor 0,64 · uso 0,36", "manual 1,00" ou "sem base"). A coluna é texto,
  não dict, para não quebrar ordenação, deduplicação e cache.
- Corrigido junto: um elenco sem a coluna `nota_manual` quebrava (`'numpy.float64' object has no attribute 'isna'`).

**Testes.** Falhavam antes e passam depois:
- `test_pesos_da_nota_uma_fonte_e_docstring_alinhada`: a soma dá 1; cada peso aparece na docstring; "0,55" não aparece
  mais; os pesos aplicados somam 1 em 4 combinações; sem componente, o resultado é vazio;
- `test_lab_rating_renormaliza_sem_base_e_manual`.

**Não validado.** A exigência de "a mesma nota em Jogador, Comparar e Escalação" não foi conferida. São motores
diferentes: o overall do Scout é aplicado depois (`apply_scout_overall`).

**Decisão do dono.** Os pesos em si não mudaram; continua a decisão de quanto cada componente vale.

---

## TIL-ID-100: identidade canônica de atleta

**Veredito: PARCIALMENTE CONFIRMADA.** O mapa está abaixo. Corrigi o caso de risco claro, `planner.lab_rating`.

**Evidência do caso corrigido.** Em `lab_rating`:
- a nota externa era ligada com `external.assign(_c=player_core(nome)).drop_duplicates("_c")`: o primeiro homônimo da
  fonte emprestava a nota a todo atleta com o mesmo núcleo de nome. Exemplo: "Vitor Hugo" 81 e "Vítor Hugo" 55, os dois
  com o núcleo `vitor hugo`;
- o desempenho fazia `drop_duplicates("_core", keep="last")`;
- dois atletas do elenco com o mesmo núcleo recebiam a mesma nota.

**O que mudou.** `_unique_name_map`:
- liga primeiro pelo nome exato;
- liga pelo núcleo só quando ele é único na fonte (ou todas as linhas dele têm o mesmo valor) **e** único no elenco;
- núcleo com valores diferentes na fonte não liga nem pelo nome exato, porque o nome sozinho não prova a pessoa;
- caso ambíguo fica vazio (`NaN`).

**Testes.** Falhavam antes e passam depois:
- `test_lab_rating_homonimo_na_fonte_externa_nao_empresta_nota`;
- `test_lab_rating_dois_homonimos_no_elenco_nao_recebem_a_mesma_nota_pelo_nucleo`.

**Mapa: lugares que usam nome/núcleo como chave local** (não alterados, exceto o primeiro):

| Lugar | Uso | Risco |
|---|---|---|
| `squad/planner.py::lab_rating` | nota externa e desempenho por `player_core` | **corrigido** |
| `squad/planner.py::probable_xi` | titularidade por `player_core` (`fcore`) | médio: dois homônimos no elenco dividem a mesma titularidade |
| `squad/matchday.py::player_table` | `tm_values` → valor e posição por `player_core` (`setdefault`/`dict(zip)`) | médio: o homônimo do cadastro do mesmo clube empresta valor/posição |
| `squad/matchday.py::canonical_names` | junta grafias por regras com candidato único | baixo (já recusa ambíguo) |
| `scout/engine.py` 1187, 2080/2084, 2794, 3101, 3228, 3443, 3572, 3643, 3725 | `drop_duplicates("core"/"_core")` | alto em 2084/3643/3725 (escolhe a primeira linha por núcleo); o resto é dedupe de mesmo jogo/mesmo clube |
| `scout/snapshot.py:892` | `by_core` com `drop_duplicates("_core")` sob `core_ok` | médio |
| `ui/pages/scout.py:582` | `lookup_source.drop_duplicates("_core")` | médio |

Um `person_id` imutável para todos os módulos é refatoração grande e fica fora desta rodada. Os casos do Scout são de
outro dono de arquivo.

---

## TIL-DATA-102: divergências que deixaram de existir; correspondência entre fontes

**Veredito: CONFIRMADA** (as duas partes).

**Evidência.**
- `consolidate.record_divergences` fazia `return 0` quando não havia divergência e só fazia `INSERT OR REPLACE` nas
  atuais. Cenário: ESPN 19 × primária 15 gravado; a ESPN corrige para 15; a linha "19" continuava lá como atual, para
  sempre.
- `siblings` usava só times + data ±1 dia. Copa do Brasil × Brasileirão, sub-20 × principal ou placar diferente viravam
  "a mesma partida".

**O que mudou.**
- Migração **aditiva e idempotente** em `_ensure_divergence_schema`, junto do `CREATE TABLE` que já ficava no
  `consolidate.py`. Não precisei mexer em `db.py`/`user_version`, porque essa tabela nunca esteve no esquema
  versionado.
  - `ADD COLUMN estado/resolvido_em/atualizado_em`; linhas antigas viram "atual".
  - Nova tabela `source_divergence_history`, só de acréscimo, com os eventos aberta, mudou, resolvida,
    nao_comparavel e reaberta.
- `record_divergences` reconcilia o conjunto inteiro da partida a cada cálculo:
  - o que continua divergente → "atual";
  - comparado sem divergência → "resolvida", com data;
  - não deu para comparar → "nao_comparavel" (não é o mesmo que resolvida);
  - divergiu de novo → "reaberta".
  - O valor antigo não é apagado.
  - Retorno: quantas divergências estão atuais. O teste antigo (`test_divergence_is_recorded_never_averaged`) continua
    valendo.
- `divergence_history(db, match_id)` devolve o histórico.
- `siblings` + `_same_fixture`: a candidata não pode contradizer a partida.
  - Placar diferente, quando as duas fontes têm placar, separa. Com os times trocados (mando invertido), o placar é
    aceito nas duas leituras, porque há fontes que trocam os nomes sem trocar os gols — o teste antigo
    `test_day29_community_datasets.py::test_consolidation_precedence_and_divergences` tem esse caso e continua verde.
  - Feminino ou base × principal separa (`gender.is_women_competition`/`is_youth_competition`).
  - Competição incompatível separa (`_comp_compatible`). Usa `comp_names.comp_key`, igual ou contido pelas palavras
    cortadas em 5 letras. Exemplos: "Spanish LALIGA" ⊇ "LaLiga"; "Brazil Serie A" = "Brasileirão Série A"; Série A ×
    Série B ficam separadas.

**Testes.** Falhavam antes e passam depois:
- `test_divergencia_corrigida_fica_resolvida_com_data_e_historico` (o caso do critério: 19 → 15 e depois 21);
- `test_sem_comparacao_nao_e_resolvida`;
- `test_migracao_aditiva_de_tabela_antiga`;
- `test_irmas_respeitam_placar_e_competicao`.

**Não validado.**
- Base real. É possível que alguma fonte escreva a competição de um jeito que o `comp_key` não reconheça (por exemplo
  "Primera División" argentina × "Liga Profesional"). Nesse caso a partida irmã deixa de ser achada: o efeito é perder
  a comparação, nunca juntar errado.
- `ui/pages/match_center.py::_sources_panel` só chama `record_divergences` quando a comparação **não** está vazia.
  Então o estado "nao_comparavel" só aparece por outros chamadores ou numa chamada direta. Não mexi no `match_center`,
  que está fora da minha lista: basta chamar `record_divergences` antes do `if tab.empty: return`.

**Riscos.**
- `siblings` também alimenta `scoped_evidence` (Assistente) e `fotmob.py`. Por ficar mais estrito, pode haver menos
  irmãs.
- Reversão: revert do commit. As colunas e a tabela novas não atrapalham o código antigo.

---

## TIL-DATA-080 / TIL-DATA-081: KPIs de Dados & Fontes

**Veredito: CONFIRMADA.**

**Evidência.** `src/ui/pages/catalog.py::overview_kpis` (PR #45):
- "com eventos oficiais" era `data_level = EVENTS`, ou seja, o que a fonte publica, mas o rótulo sugeria lances
  gravados;
- "partidas no catálogo" contava linhas da tabela, e a mesma partida em 3 fontes contava 3;
- a licença era "conforme cada fonte", sem indicar onde ver a matriz;
- o campo `ingestion_timestamp` do registro era a **hora do cálculo** (o padrão `utc_now_iso`), e aparecia no tooltip
  como "Ingestão";
- a data do jogo era comparada como texto (`match_date.str.len() >= 8` e `max()`), então "data quebrada" podia ganhar
  de uma data de verdade.

**O que mudou.** São 8 cartões:
- **registros no catálogo**;
- **partidas únicas (estimativa)**: `unique_fixtures`, ver abaixo;
- **fonte publica lances (nível EVENTS)**;
- **partidas com lances gravados**;
- **com estatísticas (boxscore)**;
- **só placar**;
- **jogo mais recente** (`pd.to_datetime(errors="coerce")`);
- **última gravação no banco** (maior `last_synced`, com o mesmo cuidado).

Detalhes:
- O `ingestion_timestamp` de cada registro passa a ser "última gravação no banco …", ou "desconhecida".
- A hora do cálculo entra no método ("calculado em …") e numa legenda em horário de Brasília.
- Licença: `LICENSE_COMBINED`, "fontes combinadas", que indica a matriz por fonte (tabela abaixo, Bastidores › Sistema ›
  📜 Fontes e licenças e `docs/LICENCAS.md`).
- O backend mostra o nome do arquivo do banco em uso, e não o caminho completo (para não expor a pasta do usuário).
- `unique_fixtures` aplica a mesma regra principal de `search_all.one_per_game`: dois times pelo nome canônico de
  `_team_canon` e data a até 1 dia da primeira gravação do grupo. Não usa os critérios de nome parecido e de placar,
  que fazem `O(n²)` no dia e seriam lentos para ~450 mil linhas. Por isso é **limite superior**, e o texto diz isso.
- Com cache por versão do catálogo (`_unique_cached`).
- Sem as colunas necessárias, o valor é `None` e a tela mostra "—".
- `tests/test_r28u_proveniencia.py` (PR #45) foi atualizado para 8 cartões. As 6 chaves antigas continuam, com os
  mesmos valores.

**Testes.** Falhavam antes e passam depois:
- `test_registros_x_partidas_unicas`;
- `test_tres_datas_separadas_e_licenca_combinada`;
- `test_catalogo_sem_gravacao_nao_inventa_ingestao`.

**Não validado.**
- O tempo do `unique_fixtures` no catálogo real (estimativa: um laço em Python de ~450 mil iterações, cerca de 0,5–1 s,
  em cache).
- A tela no navegador (8 cartões em 2 linhas de 4; no celular o CSS já empilha).

**Decisão do dono.** Se vale gastar o custo do `one_per_game` completo (com nome parecido e placar) num processo de
fundo, para trocar a "estimativa" pelo número exato.

---

## Descobertas novas

1. **FotMob × cartões:** a chave `yellow_cards`/`red_cards` não era lida pela Escalação. Corrigido junto do
   TIL-DATA-095.
2. **`scout/engine.py::build_simulation`** usa `fillna(45)` como nota para a simulação do XI. É o mesmo problema do
   TIL-SQUAD-098, em outro módulo. Não alterado.
3. **`lab_rating` sem `nota_manual`** quebrava (`numpy.float64` sem `isna`). Corrigido.
4. **`match_center._sources_panel`** sai antes de registrar quando a comparação fica vazia, então "não comparável"
   nunca é gravado pela tela. Não alterado (fora da lista).

## Arquivos tocados fora da lista

- `src/ui/pages/squad.py` (outro agente também mexe nele; mudança mínima, só estas linhas):
  - cartão "Quem decide do lado deles" (commit d9ff29d): a linha
    `f'{t["gols"]} gols e {t["assistencias"]} assistências nos últimos …'` virou três linhas que escrevem
    "sem registro de" quando `gols`/`assistencias` é `None`;
  - "Ajustar à mão" do campinho (commit 7aa049e): no `p.update(...)` entraram 2 argumentos,
    `sem_nota=bool(not row.empty and pd.isna(row.iloc[0]["nota"]))` e `motivo_sem_nota=None`.
- `tests/test_r28u_proveniencia.py`: expectativa de 6 → 8 cartões.
- Em `src/squad/matchday.py`, além de `recent_player_stats` e `player_table`, mudei consumidores diretos desses números:
  `reasons`, `sector_weaknesses` e `threats`. Não mexi em `next_fixtures` nem em `ref_day`.

## Commits e testes

- d9ff29d TIL-DATA-095 · 7aa049e TIL-SQUAD-098/099 + TIL-ID-100 · 36a9789 TIL-DATA-102 · b81fa13 TIL-DATA-080/081 ·
  este relatório no commit seguinte. As 4 conferências (.env, prefixo de chave Google, data/lake, *.db) voltaram vazias
  antes de cada commit.
- Área: `tests/test_r28v_dados.py` (23) + testes antigos afetados (day19, day26, day29, day36, r28u_proveniencia):
  154 passed. Antes: 266 (matchday) e 226 (planner) nos arquivos ligados a cada módulo.
- Suíte inteira, uma vez, no fim: `python -m pytest -q -p no:cacheprovider -x -W error::pandas.errors.Pandas4Warning`
  → **1144 passed**, 30 warnings, 1036 s. O Assistente não foi tocado (prova fixa não precisou rodar).
