# Rodada 28v — pré-jogo, previsão e carga

Área: pré-jogo (Escalação › Próximo jogo / Jogo hipotético), previsão do resultado e carga/recuperação.
Base: `claude/r28v-integracao` (9e6e200). Commits: `08287bf` (carga, calendário) e `0dd12fb` (previsão).
Tickets: TIL-FUT-066…075 e TIL-MODEL-085 (seção 19, §19.5 e §19.8), mais TIL-FIX-101 (seção 20 ampliada).

Testes novos: `tests/test_r28v_prejogo.py`, com 29 testes. Rodei antes da correção: 28 falharam e 1 passou.
Esse 1 era o teste do calendário na forma inicial, que passava por acaso por causa do fuso; reescrevi e ele passou a falhar.
Depois da correção, os 29 passam.
Validação de tela: Streamlit AppTest com a previsão simulada (`_probabilities` e `_load_panel`), sem navegador e sem a base real.
No AppTest, deram certo os casos de fase indefinida, a volta sem ida, a ida informada à mão e as duas hipóteses de mando.
Suíte completa (`python -m pytest -q -p no:cacheprovider -x -W error::pandas.errors.Pandas4Warning`): 1.150 passed, 30 avisos, 0 falhas (49 min 50 s).
Prova fixa do Assistente (`python -m src.intelligence.lab_ai.benchmark`): 232/232.

A previsão-base não mudou: força, mando de ±10% e Poisson com Dixon-Coles estão iguais. `MODEL_VERSION` continua "r28u".
Só mudaram o contexto, os estados e a honestidade do que aparece na tela.

---

## TIL-FUT-066 — carga referenciada ao kickoff — **CONFIRMADA (e pior do que a Mesa descreveu)**

**Evidência (no código antes da correção)**
- `src/ui/pages/squad.py:503`: `_matchday(team, version, n, target_competition)` não recebia data nenhuma.
- `squad.py:812`: `_next_match_tab` chamava `_matchday(team, version, n, target_comp)` sem o kickoff.
- `src/squad/matchday.py:407`: `team_loads(..., ref_day or date.today().isoformat(), ...)`.

**Descoberta nova.** Em `matchday.py:344`, dentro do bloco do elenco, o código fazia `ref_day = max(newest, ros_day)`.
Isso reaproveitava o nome do parâmetro. Sempre que havia elenco da ESPN ou da FotMob (quase sempre), a carga era calculada na data do elenco ou do último jogo com escalação.
Ou seja: nem era a carga de hoje.
Se a referência era o dia do último jogo, esse jogo ficava fora da conta, por causa do `_d < ref`.
O teste `test_066_player_table_nao_troca_a_referencia_pela_data_do_elenco` reproduz: a referência saía `2026-12-01`, a data do elenco, em vez do kickoff.

**Mudança**
- `load.reference_day(kickoff)` usa o dia do kickoff em Brasília (UTC−3, como o resto da tela). Ausente ou ilegível dá `None`, nunca uma data inventada.
- `load.reference_label`: com jogo, "jogos até DD/MM — carga na véspera do jogo de …"; sem jogo, "carga até hoje (…) — não é a carga no dia da partida".
- `matchday.player_table`: a variável do elenco virou `ros_ref`. A carga usa o `ref_day` recebido e devolve `info["carga_referencia"]`.
- `squad._matchday(..., ref_day=None)`: o parâmetro entra na chave do `st.cache_data`, então trocar de jogo recalcula a carga.
- `_next_match_tab` passa `ref_day=kick_ref` (kickoff do jogo escolhido). O jogo hipotético passa `None` e a carga vira "até hoje".
- `_load_panel(..., ref=a.get("carga_referencia"))` mostra a linha "Referência: …".

**Testes**
- `test_066_referencia_e_o_dia_do_kickoff_em_brasilia`
- `test_066_duas_datas_de_kickoff_dao_janelas_e_descanso_distintos`: com a mesma história de minutos, um jogo amanhã dá 3 dias de descanso e 180 min; daqui a uma semana, 9 dias e 0 min.
- `test_066_player_table_nao_troca_a_referencia_pela_data_do_elenco`
- `test_066_a_cadeia_da_tela_passa_o_kickoff_e_entra_na_chave_do_cache`
- `test_066_jogo_hipotetico_e_carga_ate_hoje`

**Não validado.**
- A tela com a base real.
- Jogo de outro país em que o dia local difere do dia em Brasília: a convenção adotada é Brasília.

**Reversão.** `git revert 08287bf`.

## TIL-FUT-067 — minutos ausentes = inconclusivo — **CONFIRMADA**

**Evidência.** `load.py:45` (antes): `mins[w7].fillna(0).sum()`.
A r28u só acrescentou um aviso. O limiar continuava aplicado à soma parcial, e 90 min conhecidos mais um jogo sem minutos davam "normal" 🟢.

**Mudança**
- `player_load` ganhou o estado `inconclusivo` (❔, fora do verde).
  - O texto diz "dados parciais — pelo menos carga X". `piso` traz o nível medido e `parcial` vale True.
  - Exceção: se o piso já prova carga ALTA, o nível fica "alta", marcado como parcial.
- O descanso fica desconhecido quando há jogo sem minutos depois do último jogo medido: `descanso_max_dias`.
- `cobertura`: jogos em 14 dias, com minutos, sem minutos e fora da súmula. Aparece numa coluna nova, "Cobertura", na tabela de prontidão.
- `team_loads` agora separa três situações:
  - **fora da súmula**: a partida do clube tem minutos de outros jogadores e ele não aparece. Conta 0, e isso é dito.
  - **na súmula sem minutos**: desconhecido.
  - **jogo do clube só com placar** (sem números por jogador): desconhecido para todos.
- Os jogos do clube vêm de `matches`, não só de `match_player_stats`. Antes, o jogo só com placar simplesmente sumia e virava descanso.

**Testes**
- `test_067_minuto_desconhecido_nao_vira_normal`
- `test_067_piso_que_ja_prova_carga_alta_continua_alta`
- `test_067_jogo_mais_recente_sem_minutos_deixa_o_descanso_desconhecido`
- `test_067_fora_da_sumula_e_zero_mas_jogo_sem_numeros_e_desconhecido`
- Os testes antigos `test_r28t` e `test_r28u_previsao` continuam verdes.

**Risco.** Com fontes parciais, mais atletas vão aparecer "inconclusivos". É o comportamento pedido: unknown não é descanso.

## TIL-FUT-068 — escopo da carga — **CONFIRMADA; resolvida só pelo rótulo**

**Evidência.** `team_loads` filtra `p.team_name IN (aliases do clube)`.
Não existe ID canônico de atleta seguro entre clube, seleção e empréstimo. O `canonical_names` da Escalação é feito só por nomes, dentro do clube.

**Decisão.** Não incluí seleção nem outros clubes, porque juntar por nome cria risco de homônimo.
O escopo agora é declarado:
- `load.SCOPE` = "jogos deste clube presentes na base (seleção, empréstimo e clube anterior não entram)";
- o campo `escopo` vai em cada resultado;
- o texto aparece em `LIMITS`, na legenda do painel.

**Descoberta nova (corrigida).** A consulta da carga não tinha filtro de gênero nem de base.
Um time feminino ou sub-20 com o mesmo nome entraria na conta. Agora há `comp_sql(names, "m")` nas duas consultas.

**Teste.** `test_068_escopo_da_carga_e_declarado`.

**Pendente (do dono).** Incluir minutos de seleção depende do ticket TIL-ID-100, que trata da identidade canônica do atleta.

## TIL-FUT-069 + TIL-FIX-101 — deduplicação por partida canônica — **CONFIRMADAS**

**Evidência**
- `load.py:99` (antes): `drop_duplicates(["jogador", "_day"])`. Dois jogos no mesmo dia viravam um.
- `matchday.py:749` (antes): `drop_duplicates("_d")`, ou seja, um jogo por dia no calendário.
- Achado a mais: a chave era a DATA UTC (`kickoff[:10]`). A mesma partida em duas fontes com fusos diferentes, por exemplo 21:30Z num dia e 00:30Z no outro, aparecia duas vezes.

**Mudança.** `load.fixture_clusters`. Duas linhas são a mesma partida quando têm:
- mesmo mandante e mesmo visitante, pelo `team_core`; os nomes do próprio clube contam como um só;
- mesma categoria: masculino × feminino e principal × base/time B, pela competição e pelo nome;
- kickoff a até 36 h de diferença.

Mando invertido é outra partida. Usado em `team_loads` (uma linha por jogador e por partida, a de mais minutos) e em `next_fixtures` (uma cópia por partida, preferindo a ESPN).

**Contestação parcial da Mesa.** Placar e nome da competição não separam cópias.
- As fontes divergem no nome ("Brasileirão" × "Brazil Serie A" × "Série A") e às vezes no placar.
- Separar por isso contaria duas vezes os minutos da mesma partida.
- A mesma dupla, com o mesmo mando e na mesma categoria, não joga duas vezes em 36 h.

A competição entra só na categoria (gênero e base). Fica registrado como decisão técnica, que pode ser revista.

**Testes**
- `test_069_mesma_partida_em_tres_fontes_conta_uma_vez`: ids 10, 500M e 12B; "Cruzeiro EC" e "SE Palmeiras"; fuso de +1 dia.
- `test_069_dois_jogos_distintos_no_mesmo_dia_contam_dois`
- `test_069_feminino_e_base_nunca_se_juntam_ao_principal`
- `test_069_mando_invertido_e_outra_partida`
- `test_fix101_calendario_mantem_dois_jogos_no_mesmo_dia`: antes devolvia a cópia da FotMob e perdia o jogo da Copa.
- O teste antigo `test_fotmob_ids_and_fixture_dedup` continua verde.

**Não validado.**
- Adversário com grafias que o `team_core` não une (ex.: "Atlético-MG" × "Atlético Mineiro"). Nesse caso ficam duas linhas: a duplicação é visível, nenhum jogo se perde.
- Fixture adiada: aparece como outra linha se a fonte mudar o horário em mais de 36 h.

## TIL-FUT-070 / TIL-MODEL-085 — fase, não nome da competição — **CONFIRMADAS**

**Evidência**
- `score_probs.py:35`: "champions" em `CUP_WORDS`.
- `score_probs.py:161`, `guess_kind`: um jogo da fase de liga da Champions virava `unico`, com prorrogação e "chance de classificação".

**Investigação da base**
- A tabela `fixtures` (`espn.save_fixtures`) não tem stage, round, leg nem neutralSite. Grava só match_id, league, competition, kickoff, home, away, ids, status e venue.
- A FotMob grava `venue=""`.
- `matches.round_name` existe só para StatsBomb, API-Football, football-data, openfootball e Brasileirão; para ESPN e FotMob não existe.
- Conclusão: para os jogos futuros, a base hoje não tem a fase.

**Mudança.** `score_probs.stage_info(competição, fixture, ida)` devolve tipo, método, confiança e fase. Ordem:
1. Campos de fase da fonte (`stage`, `round`, `leg`, `notes`, `round_name`), quando o jogo trouxer. Confiança alta.
2. Ida achada na base, com mando invertido e na mesma competição. Vira `volta` só se veio até 14 dias antes, ou até 35 dias numa copa pelo nome. Confiança média.
3. Nome da competição:
   - formato misto (Champions, Europa League, Libertadores, Sul-Americana, Copa do Mundo…) → `indefinido`, confiança baixa;
   - copa → `unico`, confiança baixa;
   - liga → `pontos`, confiança média.

Na previsão (`predict`):
- `indefinido` mostra só o 1X2 dos 90 min, com aviso para o usuário escolher o tipo.
- Novo tipo `ida`: 1X2, sem classificação.
- A tela mostra "Tipo do jogo · como foi definido · confiança".

**Descoberta nova.** `first_leg` olha 70 dias para trás. Um reencontro na fase de grupos da Libertadores, a 49 dias, virava "jogo de volta" com classificação.
Agora esse caso dá `indefinido`. Teste: `test_070_ida_achada_perto_vira_volta_mas_reencontro_de_grupo_nao`.

**Outros testes**
- `test_070_champions_sem_fase_conhecida_nao_vira_mata_mata`
- `test_070_liga_por_pontos_e_copa_pelo_nome_com_confianca_baixa`
- `test_070_campo_de_fase_da_fonte_manda`

**Decisões do dono (não tomadas)**
- Gravar `competitions[0].leg`, `notes[].headline`, `season.slug/type` e `neutralSite` da ESPN na tabela `fixtures`. Exige mudar o esquema em `espn.py`, fora da minha área; o `stage_info` já lê esses campos quando existirem.
- Os limites de 14 e 35 dias são premissas.

## TIL-FUT-071 — sem ida verificada, sem classificação — **CONFIRMADA**

**Evidência.** `score_probs.py:187`: `agg = … if leg else 0`. A tela ainda dizia "conta como 0 x 0".

**Mudança.** Em `predict`, o jogo de volta só tem `classificacao` com ida verificada: achada na base, ou informada pelo usuário com `origem="informado pelo usuário"`.
- `ida_status` assume um destes valores: "achada na base", "informada pelo usuário", "não encontrada" ou "divergente entre fontes".
- Cópias da ida com placares diferentes ficam como não verificadas; a tela lista os placares.

Na tela:
- aviso "o placar da ida NÃO é suposto 0 x 0";
- formulário "Gols de X na ida / Gols de Y na ida / Usar o placar da ida que informei".

Um 0 x 0 só entra se o usuário o informar, e com esse rótulo.

**Testes**
- `test_071_volta_sem_ida_nao_assume_zero_a_zero`
- `test_071_ida_informada_pelo_usuario_entra_rotulada`
- `test_071_fase_indefinida_mostra_so_o_resultado`
- `test_071_ida_com_placar_divergente_entre_fontes_nao_e_verificada`

**Não testado:** ida em outra competição com nome de alias (já coberto por `test_r28u_previsao`) e homônimos de clube.

## TIL-FUT-072 — ida além do LIMIT 20 — **CONFIRMADA**

**Evidência.** `score_probs.py:128`: `ORDER BY match_date DESC LIMIT 20`, e o filtro `comp_key` só vinha depois, em Python.

**Mudança.** Tirei o LIMIT. A consulta já é restrita à dupla (mando invertido) e à janela de 70 dias.
As cópias da ida, a ±1 dia, viram uma só, com o campo `fontes`.

**Teste.** `test_072_ida_achada_com_mais_de_20_candidatas_antes`: 24 jogos de outras competições depois da ida certa. Antes devolvia `None`.

**Risco.** É baixo: na prática a dupla tem poucos jogos em 70 dias.

## TIL-FUT-073 — heatmap 0–7 — **CONFIRMADA**

**Evidência.** `squad.py:724` (antes): `np.array(r["matriz"])[:6, :6]`. O aviso só falava de 8+.

**Mudança**
- O mapa mostra a matriz inteira, 8×8, com eixos pelo `shape`.
- O título diz "(0 a 7 gols)".
- A legenda sempre informa a massa de 8+ gols (`omitted_mass`) e que ela foi redistribuída proporcionalmente.

**Teste.** `test_073_heatmap_cobre_a_matriz_inteira`; com xG alto, a massa de 6–7 gols é maior que 1%.

**Não validado.** Leitura visual no celular (8 colunas, 360 px).

## TIL-FUT-074 — mando em três estados — **CONFIRMADA**

**Evidência.** `squad.py:691` (antes): `st.checkbox(..., value=kind == "final")`, e não existia estado "não identificado".

**Mudança.** `score_probs.venue_state(db, fixture, nomes do mandante)` devolve três estados:
- `neutro_confirmado` ou `casa_confirmada`, quando a fonte traz `neutral`/`neutralSite`;
- `casa_confirmada`, quando o estádio é a casa habitual do mandante na base (2+ jogos dele lá, em `fixtures.venue` e `matches.stadium_name`);
- `nao_identificado`, quando não há estádio, nem histórico, ou o estádio é diferente da casa habitual. O texto diz que isso é só indício de campo neutro.

A tela ganhou o rádio "Mando de campo" com três opções: "Pela fonte/estádio — <estado>", "<mandante> em casa" e "Campo neutro". A escolha manual fica escrita na legenda.
Com mando não identificado, a conta usa o mandante do calendário, e a legenda também mostra o 1X2 na hipótese de campo neutro.
A final nunca vira neutra sozinha.

**Testes**
- `test_074_mando_em_tres_estados`
- `test_074_final_nao_vira_campo_neutro_sozinha`

**Não validado.** Estádios com grafias diferentes entre fontes: `_venue` só tira acento e pontuação.

## TIL-FUT-075 — data de corte da previsão — **PARCIALMENTE CONFIRMADA**

**Evidência.** N bruto, N efetivo e N com xG já apareciam desde a r28u.
Faltava a data: a legenda dizia "dados até hoje" (`squad.py:711`), o que era falso como data de corte.

**Mudança**
- `team_strength` devolve `primeiro_jogo` e `ultimo_jogo`.
- A legenda diz "dados até: X: último jogo usado DD/MM/AAAA · Y: …".
- A base fica "N jogos de DD/MM a DD/MM, ≈N efetivos (N com xG)".

**Teste.** `test_075_forca_traz_o_ultimo_jogo_usado`.

**Não feito.** Diagrama de confiabilidade por liga e intervalo bootstrap (§19.5.12, ticket 047b). Precisa da base real.

## §19.5.5 — limiar por posição — **CONFIRMADA (texto)**

O texto "posição de muita corrida: a carga pesa mais" sugeria uma ponderação que não existe.
Agora diz que o limiar é o mesmo para todas as posições e que a posição só contextualiza. O mesmo vale para a docstring e para `LIMITS`.

---

## Respostas às perguntas 1–10 (§19.10)

1. **Kickoff na carga.**
   - Caminho: `squad._next_match_tab` → `kick_ref = str(f["kickoff"])` → `_matchday(..., ref_day=kick_ref)` → `matchday.player_table(..., ref_day=)` → `load.reference_day` (dia em Brasília) → `team_loads` / `player_load(ref)`.
   - Chave de cache: o argumento `ref_day` do `_matchday`, que é `st.cache_data`.
   - Prova: `test_066_*`.
2. **Jogo com minutos desconhecidos na janela.**
   - A tela mostra "❔ inconclusivo", com o texto "dados parciais — pelo menos carga X · … N jogo(s) em 14 dias sem minutos na fonte (os números acima são o PISO…)".
   - A coluna "Cobertura" mostra, por exemplo, "1/2 jogos de 14 dias com minutos · 1 sem minutos".
   - Prova: `test_067_*`; no AppTest, a linha "Referência" e a legenda aparecem.
3. **Clube ou global.** Só os jogos do clube selecionado na base. O usuário vê isso na legenda do painel 🔋 (`LIMITS`, "Escopo: …") e no campo `escopo`.
4. **Dois jogos no mesmo dia.**
   - `fixture_clusters` agrupa por mandante + visitante + categoria + 36 h, não por dia.
   - Adversários diferentes dão chaves diferentes; principal e sub-20 dão categorias diferentes.
   - Prova: `test_069_dois_jogos_distintos_no_mesmo_dia_contam_dois` e `test_fix101_*`.
5. **Champions.**
   - Sem fase na fonte e sem ida perto: `indefinido` ("formato misto", confiança baixa), só o 1X2.
   - Com `stage="League Phase"`: `pontos`. Com `leg=2`: `volta`. Com ida a até 14 dias: `volta` (média).
   - Prova: `test_070_*`.
6. **0–0.** Era o `else 0` em `predict` (`score_probs.py:187`). Agora, sem ida verificada, não há classificação (`test_071_volta_sem_ida_nao_assume_zero_a_zero`).
7. **Filtro × LIMIT.** O filtro da competição era aplicado DEPOIS do LIMIT 20. Agora não há LIMIT, e o filtro roda sobre todos os jogos da dupla na janela (`test_072`).
8. **Heatmap.** Mostrava 0–5. Agora mostra 0–7 inteiro, e a massa de 8+ é dita sempre (`test_073`).
9. **Final neutra.**
   - Só é neutra se a fonte disser (`neutral`/`neutralSite`, que a ESPN tem mas o conector ainda não grava) ou se o usuário escolher.
   - Mando confirmado vem do estádio habitual do mandante, ou da escolha manual, registrada na legenda.
   - Prova: `test_074_*`.
10. **Última data por equipe.** `team_strength(...)["ultimo_jogo"]`, mostrada na legenda "dados até: …" (`test_075`).

## Descobertas novas

- **N1:** `player_table` sobrescrevia `ref_day` com a data do elenco (`matchday.py:344`). Corrigido em TIL-FUT-066.
- **N2:** `next_fixtures` usava a data UTC como chave. A mesma partida aparecia duas vezes quando as fontes estavam em dias UTC diferentes. Corrigido em FIX-101.
- **N3:** formatos de horário misturados ("…T20:00Z" × "…T20:00:00Z").
  - O `pd.to_datetime` adota o formato da 1ª linha e transforma as outras em NaT.
  - Efeito em `drop_played`: um jogo PASSADO ficava no calendário.
  - Correção: `load.utc_times` com `format="mixed"`.
  - Teste: `test_drop_played_com_formatos_de_horario_misturados`.
- **N4:** a carga não tinha filtro de gênero nem de base (`comp_sql`). Corrigido.
- **N5:** um reencontro de fase de grupos a até 70 dias virava jogo de volta (`first_leg` + `guess_kind`). Corrigido com o limite de distância.
- **N6 (não corrigido, fora do pedido):** `drop_played` compara a dupla sem mando e sem categoria (`frozenset`). Um jogo feminino com nomes iguais, já disputado na véspera, poderia esconder o masculino. O risco é baixo e fica registrado.

## Riscos e reversão

- **Mais "inconclusivo" na tabela de carga.** É intencional.
- **O tipo "Detectar sozinho" agora pode dar "indefinido".** Champions, Libertadores e Copa do Mundo sem fase passam a mostrar só o 1X2 até o usuário escolher o tipo. Antes mostravam uma classificação que podia ser falsa.
- **A previsão chama o motor duas vezes quando o mando não está confirmado** (hipótese de campo neutro). As duas chamadas ficam em cache.
- **Reversão:** `git revert 0dd12fb 08287bf`. Não há migração de banco.

## Decisões do dono (Matheus), não tomadas

1. Gravar no conector da ESPN a perna, as notas da fase, o tipo da temporada e o `neutralSite` (esquema da tabela `fixtures`).
2. Somar minutos de seleção ou de outro clube à carga. Depende da identidade canônica do atleta (TIL-ID-100).
3. Os limites de 14 e 35 dias para deduzir ida/volta, e o dia do kickoff em Brasília como referência.
4. Se "inconclusivo" deve mostrar a cor do piso, em vez do ❔.

## Não validado nesta sessão

- Base real.
- Navegador e celular (só AppTest).
- Respostas ao vivo da ESPN com fase e neutro.
- Diagrama de confiabilidade (047b).
