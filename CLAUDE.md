# CLAUDE.md — Tactical Intelligence Lab (Tactical Vision)

Leia este arquivo inteiro antes de qualquer ação. Ele substitui o histórico das conversas anteriores.

## 1. O projeto

Plataforma pessoal de análise de futebol em Python + Streamlit: assistente tático que responde perguntas com
números conferidos, busca de jogos/times/jogadores, comparação, página de partida (lances, xT, redes de passe,
mapas), pontos fortes e fracos, escalação com plano de jogo, rede neural de "perigo da posse" e um lake de dados
de várias fontes abertas. Usuário: Matheus (Vanessa às vezes faz os pedidos por ele). Fale sempre em **português**,
com linguagem de futebol (não de estatístico).

**Premissa inegociável — honestidade técnica:** nunca inventar dado. Lacuna aparece como lacuna. Valor
desconhecido não vira zero. Toda estimativa diz que é estimativa e como foi feita.

## 2. Ambiente

- Windows 11 Pro · i7-4770 · GTX 1070 8 GB · 16 GB RAM.
- Pasta: `C:\Users\MATHEUS\TACTICAL_INTELLIGENCE_LAB`, venv em `.\venv` (`.\venv\Scripts\Activate.ps1`).
- Branch: desde a rodada 27y o código atual está na `main` (o PC usa `git checkout main` + `git pull`).
- Python 3.15 · Streamlit 1.67 · pyarrow instalado · `python -m pytest -q` (1.540 testes verdes na rodada 31, ramo `claude/gifted-knuth-q93cbz`; React: `npm test` em apps/web, 42 testes).
- App: `streamlit run app.py`.
- **Proibido usar `pyyaml` e `bs4`.** Use só: biblioteca padrão, httpx, pandas, numpy, duckdb, pyarrow, pytest
  (e o que já está em `requirements.txt`: scipy, plotly, mplsoccer etc.). Não adicione dependência sem necessidade.
- Visual padrão Football Manager: fundo `#090D16`, cards com borda `#1E2A44`, azul `#22D3EE`/`#3B82F6` para o time em
  foco/mandante, vermelho `#EF4444` para o adversário (`src/ui/theme.py`).

## 3. Regras de segurança (literais do usuário — valem sempre)

- NUNCA imprima, exiba em logs, registre em saídas de texto, inclua em código-fonte, testes, relatórios de execução
  ou mensagens de commit nenhuma chave ou credencial.
- **NUNCA abra, exiba ou altere o arquivo `.env`.** Para saber se uma variável existe, use código que só diga
  "definida/não definida".
- NUNCA adicione o `.env`, arquivos de banco (`*.db`), a pasta `data/` ou `data/lake` em commits.
- ANTES de cada commit, confirme que voltam vazios:
  1. `git ls-files .env`
  2. `git grep --cached -n "AI[z]a"`  (procura o prefixo das chaves Google; no código, escreva-o partido: `"AI" "za"`)
  3. `git ls-files data/lake`
  4. `git ls-files "*.db"`
- NUNCA faça `git push` sem o usuário pedir. Commits locais são ok.
- Se o GitHub bloquear um push por segredo, não libere — avise.
- NUNCA avance com testes falhando.
- Chaves do Gemini e da API-Football já foram expostas num chat antigo; o usuário foi orientado a trocá-las.

## 4. Como trabalhar neste PC (importante)

- **Não rode `python -m src.data_hub.sync` com o app aberto** — o SQLite aceita um gravador por vez e o PC fica lento.
- Antes de pedir para baixar algo, **verifique se já existe** (ver seção 6). Downloads pesados só com motivo claro.
- O usuário sempre roda todos os comandos que você manda. Prefira poucos comandos, explicados em uma linha cada.
- Ao terminar uma etapa: rode `pytest`, faça as 4 conferências, commit local, e diga em linguagem simples o que mudou.

## 5. Mapa do código

- `app.py` — navegação escondida; páginas principais (Assistente, Buscar, Comparar, Escalação) e telas de foco
  (jogo/time/jogador/competição) com pilha "← Voltar" (`src/ui/nav.py`). Barra do topo: uma busca, seletor de
  **nível de dado** (🟢 lances · 📊 estatísticas · 📄 só placar) e "só partidas reais".
- `src/ui/context.py` — cache (`cached_catalog`, `_bundle_parts` → `load_bundle`; o cache guarda só dict/DataFrame,
  nunca objetos), `chosen_levels()`.
- `src/data_hub/db.py` — SQLite (WAL, migrações por `user_version`). `stable_version()`: a interface só adota uma
  versão nova do catálogo 10 min depois da anterior (evita reler 300 mil partidas a cada clique durante um sync);
  gravações feitas pela própria tela invalidam na hora (`_touched`).
- `src/data_hub/service.py` — `MatchDataService.load()`: monta a partida (eventos/estatísticas), junta irmãos de
  outras fontes (`stats_sibling`), redireciona para a versão com lances.
- `src/data_hub/sources/*` — conectores; `src/data_hub/sync.py` (CLI `--only`, `--tudo`, `--desde`, `--ligas`),
  `autosync.py` (QUICK/DAILY, thread `til-autosync`, `AUTO_SYNC` no `.env`).
- `src/data_hub/net.py` — rede: httpx, timeout 15 s, backoff, `ascii_headers` (cabeçalho com acento quebrava tudo).
- `src/data_hub/coverage.py` → `docs/COBERTURA.md` (tamanho real da base, por fonte/competição/temporada).
- `src/data_lake/` — lake em parquet (`data/lake`), espelho opcional no SQLite, DuckDB, camada unificada de ids.
- `src/intelligence/` — `query_understanding.py` (intenção da pergunta), `scoped_evidence.py` (blocos de evidência),
  `dynamic_analyst.py` (redator local + Gemini com disjuntor), `src/guard/present.py` (confere cada número; tags
  [EXATO]/[DERIVADO] nunca aparecem na tela).
- `src/metrics/` — fatos da partida, xT, pontos fortes/fracos (percentil só no detalhe técnico).
- `src/machine_learning/` — `neural_net.py` (MLP NumPy, Adam, parada antecipada, ajuste fino),
  `model_registry.py` (GroupKFold por partida, teste isolado, bootstrap pareado por partida; CLI
  `python -m src.machine_learning.model_registry --treinar`).
- `src/squad/` — Escalação: `formations.py`, `planner.py` (nota do laboratório, melhor XI por algoritmo húngaro,
  provável XI, perfil dos últimos N jogos, plano neutralizar/explorar), `data.py` (leitura filtrada do lake).
- `src/ui/pages/` — `assistant.py`, `search_all.py`, `games.py` (foco do jogo), `match_center.py`, `clubs.py`,
  `players_search.py` (scout por 90 + carreira), `squad.py`, `compare.py`, `neural.py`, `catalog.py`.

**Convenções:** níveis `EVENTS` / `BOXSCORE` / `RESULT` / `SIMULATED` / `UPLOAD`. Ids internos por faixa de fonte:
statsbomb <10M · wyscout 10M · api_football 100M · football_data 300M · espn 500M · fdcouk 2B · openfootball 3B ·
intl 4B · understat 6B · brasileirao 7B · open_matchday 8B · cbf 9B · openplay 11B · fotmob 12B · skillcorner 13B
(tracking, rodada 29). Mesma partida em fontes
diferentes = mesma data ±1 dia + mesmos times (`_same`, `consolidate.py`); divergências são registradas, nunca
viram média. Coordenadas no padrão StatsBomb 120×80, ataque para a direita.

## 6. O que JÁ está baixado no PC do usuário (não peça de novo)

- **StatsBomb Open Data** inteiro em `C:\dados\statsbomb` (`STATSBOMB_OPEN_DATA_PATH` no `.env`).
- **OpenPlay** release `data-v0.1.0` (139 arquivos, 0,94 GB) — 26.547 jogos com lances (eventos convertidos ao abrir).
- **CBF / BrazilianFootball**: `C:\dados\cbf\results\processed\*_games.json` (65 arquivos).
- **Transfermarkt (dcaribou)**: competições, clubes, 50 mil jogadores, 656 mil valores, 89 mil jogos — e na v35
  passa a baixar `appearances` e `game_lineups`. Na v36 passa a baixar também `transfers` (`tm_transferencias`,
  base do vínculo jogador-clube) — conferir se o usuário já rodou `--only transfermarkt` depois da v36.
- **football-data.co.uk** (1993–hoje, 22 divisões + BRA/ARG/USA/MEX/JPN/CHN/AUT/DNK/FIN/IRL/NOR/POL/ROU/RUS/SWE/SWZ),
  **openfootball** (cópia git local), **seleções (intl)**, **Brasileirão Dataset (adaoduque)**, **open-matchday**,
  **Simonetti** (wc_data_*), **Wyscout** (5 ligas 17/18 + Copas).
- Base em 15/11/2026: ~300 mil partidas · ~32 mil com lances · ~64 mil com estatísticas · resto só placar.
- Backup: `python -m src.tools.backup_local` → `backups\` (não versionado).

**Fontes com limitação conhecida:**
- API-Football (plano grátis): só temporadas 2022–2024, sem `?ids=` (1 jogo por requisição), 100 req/dia; o app
  guarda isso em `source_state` e não gasta cota redescobrindo.
- ESPN: **causa raiz achada em 16/11/2026** — a ESPN passou a RECUSAR qualquer intervalo de datas
  (`dates=20251001-20251007` → HTTP 400 em TODAS as ligas). Aceita só dia (`20251004`), mês (`202510`) ou ano (`2025`).
  O conector agora pede por ano/mês. Validado daqui: 52 ligas com jogos 2025/2026 (~25 mil encerrados); fora:
  `bra.supercopa`, `kor.1`; Série C 2026 vazia. Comandos: `--only espn_temporada` (resultados + próximos jogos,
  ~1 pedido por liga/ano), `--only espn_resumos --limite N` (estatísticas + escalações + números por jogador, ~1 s
  cada, Brasil e Europa principal primeiro, continua de onde parou), `--only espn_elencos` (elenco atual + lesões).
  A ESPN agora vem LIGADA por padrão (ENABLE_ESPN_PUBLIC_FEED=false desliga). Rodada 28g: a NARRAÇÃO de cada jogo
  (`commentary` do resumo) vira números por jogador e mapa de chutes aproximado (`--only espn_narracao --limite N`
  completa jogos já baixados). Rodada 28h: API CORE da ESPN (`sports.core.api.espn.com`, `src/data_hub/sources/espn_core.py`)
  — estatísticas Opta completas do time (xG, xGOT, xA, PPDA, entradas no terço final/área, recuperações por terço,
  duelos…), ficha Opta de CADA jogador (~60 números: desarmes, interceptações, passes, terço final, toques na área,
  conduções progressivas, xG/xA…), chutes com xG e posição EXATA, momentum e — em ligas com cobertura completa
  (bra.1/bra.2/Libertadores/eng.1/arg.1… na temporada atual, ~1.300–1.900 lances por jogo) — os LANCES com coordenadas
  (nível EVENTS: rede de passes, xT, perigo). Acerto do passe deduzido pela ação seguinte (a ESPN não publica).
  `--only espn_detalhes --limite N` (~35 pedidos/~13 s por jogo, retomável, `source_state_core`).
- Understat: deu 0 partidas porque o SITE ESTÁ FORA DO AR ("We will come back soon", conferido em 16/11/2026) — não é
  defeito do PC nem do conector.
- **FotMob (rodada 5; desde 12/2026 responde HTTP 401 a tudo — API fechada, não contornar)**: JSON público do site (`/api/data/leagues`, `/api/data/matchDetails`), sem chave. ~100
  competições (`LEAGUES` em `src/data_hub/sources/fotmob.py`: Série A–D, Copa do Brasil, estaduais, Copa do Nordeste,
  sul-americanas, 1ª/2ª divisões europeias e copas, feminino, MLS, Liga MX), até 5 temporadas. Por jogo: estatísticas
  com xG/xGOT/xG de bola parada (distância/sprints só onde a liga mede, ex. Premier League), escalação com posição
  EXATA (layout), números por jogador (xA, chances criadas, passes no terço final, recuperações, duelos, nota da
  FotMob, id do atleta), mapa de chutes (`match_shots`), cartões, gols, substituições, desfalques. ~35 KB por jogo.
  Comandos: `--only fotmob_temporada --temporadas N` (resultados + calendário), `--only fotmob_jogos --limite N`
  (detalhes, retomável). Automático só com `ENABLE_FOTMOB=true` no .env (o usuário põe; nunca abrir o .env).
  Ids: faixa 12B. Uso pessoal e não comercial.
- Bloqueiam robôs (403, não contornar): FBref, Sofascore, zerozero/ogol, worldfootball. Pagas/sob contrato (não
  integradas, exigem chave/plano): Sportmonks, Sportradar, Opta/Stats Perform (Opta Vision), Wyscout (só o dataset
  aberto 17/18 que já temos), StatsBomb comercial. football-data.org precisa de chave (conector já existe).
- Rodada 20: novas ligas na FotMob (Rússia 63, Arábia 536, Japão 223, Coreia 9080, Catar 535, Emirados 538, Romênia 189,
  Israel 127, Hungria 212, Bulgária 270, China 120, Austrália 113, México 2ª 8976) e seleções de base (296, 306, 9848, 288,
  301, 287) + Libertadores Sub-20 (11022) — AINDA NÃO baixadas no PC (comandos na resposta da rodada 20).
- Nenhuma fonte aberta tem lances com coordenadas do Brasileirão nem dados físicos (velocidade, distância, mapa de
  calor de tracking).

## 7. Pedidos do usuário (v36) — estado

Feito na sessão 1 (15/11/2026, branch `claude/gifted-knuth-q93cbz`, 216 testes verdes):
1. ✅ Assistente: perguntas com alvo têm resposta própria — ranking de xG/perigo (xT + xG, rede neural como 2ª
   opinião), "fulano jogou?" (`presence`), erros do jogador separados por tipo (`errors`), maior falha tática e
   ponto forte da equipe (`weakness`/`strength`). Perguntas de fato não esperam o Gemini (mais rápido). Perguntas
   que caem no panorama vão para `data/assistente_sem_alvo.jsonl` e aparecem em Bastidores (viram casos de teste).
2. ✅ Rede neural: experimentos A–D (`EXPERIMENTS` em `model_registry.py`, B primeiro), Adam, 100 épocas, lote 256,
   paciência 10, He, treino do zero; parada antecipada também dentro das dobras; L2 corrigido (era dividido pelo
   lote); várias tentativas por clique; conferência de classes (13% positivas) e das 14 variáveis; texto do critério
   atualizado. CLI: `python -m src.machine_learning.model_registry --treinar --experimentos B`.
   Achado: 9 das 14 variáveis são zonas (one-hot) quase redundantes com distância/ângulo — o teto de AUC ~0,60
   vem mais das variáveis do que da arquitetura.
3. ✅ Nota 0–10 por atuação (`src/metrics/player_rating.py`): pesos por setor, erros pesam metade, desconto do
   "esperado" por 90 min (calibração PROVISÓRIA em 3 jogos da Copa 2022), < 10 min sem nota. Aba Jogadores com
   Ataque/Passe/Defesa/Duelos e erros; nota média na página do jogador (só jogos com lances dele).
4. ✅ Rede de passes: só o XI por padrão (ou titulares e quem entrou separados); textos em linguagem de futebol.
   Corrigido o minuto de quem entra quando o nome da troca é o completo ("Randal Kolo Muani").
5. ✅ (parcial) Clicar no jogador nas tabelas da partida e do elenco abre a página; respostas do Assistente têm botões
   dos jogadores/times citados. Falta: nomes dentro de textos/cartões HTML (o Streamlit recarrega a sessão em links).
6. ✅ Comparar: qualquer jogador com lances na base, recorte último jogo / últimos 5 / temporada.
7. ✅ Lista de jogos do clube respeita o nível de dado do topo.
8. ✅ Atleta unificado na busca (`unify_people` em `src/data_lake/ids.py`): nome curto/completo/abreviado + nascimento;
   homônimos e casos ambíguos ficam separados. Clube atual pelo Transfermarkt.
9. ✅ Escalação: elenco atual pelos jogos (`apply_transfers`: saiu = jogou por outro clube depois; chegou = jogou pelo
   clube nos últimos 150 dias); campinho de arrastar (`src/ui/drag_pitch.py`, troca com o banco e de formação;
   posições ficam no navegador, não voltam ao Python); marcas E/N/F/C no campo; expectativa só com jogos recentes
   (≤ 400 dias) com lances ou ≥ 5 estatísticas.

Lista A–J do usuário (sessão 2, 16/11/2026) — 233 testes verdes:
- ✅ A1 ESPN em janelas 7 → 3 → 1 dia (400 = janela recusada, contada em `janelas_falhas`) · A2 rede de passes com
  os 11 em campo num minuto (`on_field`) · A3/A4 (presença/falha tática) · A5 filtro de nível na consulta SQL.
- ✅ B2 `sync_policy.py`: incremental por competição, ao vivo a cada 1 min (só ligas com jogo rolando; varredura a
  cada 15 min), encerrada consolidada e congelada (`frozen_matches`), fixtures a cada 3 h · B3 `src/squad/tenure.py`
  (transferências + jogos, empréstimo/retorno, UNKNOWN fora do elenco) · B4 `src/data_hub/player_resolver.py`
  (nunca só o nome; `player_merge_candidates`) · B5 `python -m src.tools.cache_crests` (data/crests) + monograma ·
  B6 `src/data_hub/depth.py` (nível 0–4, selo na página do jogo) · B7 `source_divergences`.
- ✅ C `src/analytics/player_ratings.py` (pares por setor/competição com n ≥ 20, média com n mínimo 3 e minutos,
  abas Defensivo/Ofensivo/Passes, teste zagueiro × atacante).
- ✅ D campinho com tamanho ajustável e formação customizada; marcas em linguagem de futebol; diagnóstico do rival
  (2 fortes + 2 fracos com dado e jogo de origem; só jogos nível ≥ 2, senão "base insuficiente").
- ✅ E1 latência medida (`data/assistente_latencia.jsonl`, painel em Bastidores, meta < 8 s) · E5 "não tenho esse
  dado" · E3/E4 intocados.
- ✅ F1 cartões 14px · F2 idioma PT/EN/ES (`src/ui/i18n.py`) · F3 Fortes e fracos em cartões com barra · F4
  "o que é isto?" (`src/ui/glossary.py`) · F8 comparar qualquer jogador.
- ✅ G painel de fontes (aba 🩺 em Dados & Fontes, `src/data_hub/health.py`, ações em segundo plano).

Rodada 3 (16/11/2026, 247 testes verdes; testes não acessam a rede — `tests/conftest.py`):
- ✅ ESPN por ano/mês + fixtures (`fixtures`) + elencos (`espn_rosters`) + resumos priorizados; atualização automática
  (QUICK `espn` = temporada do ano + resumos da última semana; DAILY `espn_elencos`; ao vivo pela ESPN).
- ✅ Busca de jogos ordenada por data (o nome só filtra).
- ✅ Assistente: blocos táticos novos (`src/intelligence/tactical_blocks.py` + `tactical_writers.py`): corredores,
  como sofreu, entre linhas, eficiência, momentos, jogadas dos gols, diagnóstico dos defensores, duplas, erros que
  viraram perigo, plano para explorar a defesa; jogador ausente; gentílicos; pergunta de jogador sem bloco do time;
  teto de 10 s por pergunta para o Gemini (antes até ~58 s). Guard: inteiro só deriva de dois inteiros.
- ✅ Treino da rede em processo separado (`src/machine_learning/train_job.py`), andamento ao vivo, parar; float32.
- ✅ Escalação: aba 🔭 Próximo jogo (`src/squad/matchday.py`): calendário real, provável dos dois times pelas escalações
  recentes (posição e lado), lesões (ESPN) e suspensões (vermelho no último jogo), fragilidades por setor no campinho,
  quem decide, porquê de cada jogador; Provável/Melhor usam escalações reais quando há ≥ 3 jogos; 16 formações.
- ✅ Comparar em cartões (`duel_bars`), tabelas com 2 casas, campinho sem eixos de jardas, gramado listrado.
- Observação: a ESPN lista o volante Rodri (nasc. 22/06/1996) no elenco do Barcelona hoje; o usuário disse que ele não
  é do Barcelona — fontes divergem; a interface mostra a fonte do elenco.

Rodada 4 (16/11/2026, 259 testes verdes):
- ✅ Avaliação individual 2.0 (`src/analytics/rating_v2.py`): 7 dimensões na linha com pesos por função, 6 no goleiro
  (30/15/10/15/20/10), percentil contra pares da mesma função → nota (P5=2,0 … P99=10), encolhimento pelos minutos,
  confiança %, desempenho × impacto separados, nota 10 rara, teto 9,5 com pouca cobertura, "não observado" sem tracking.
  Referência: `python -m src.analytics.rating_v2 --referencia 300` (cache em data/processed). Aba Jogadores com radar.
- ✅ Fortes e fracos: aba "📊 Todas as métricas (fora da curva)" — ~35 indicadores por jogador contra a mesma função,
  só o que está ≥ P85 ou ≤ P15; no modo equipe, o indicador mais fora da curva de cada titular (`outliers`).
- ✅ Próximo jogo: provável = 0,5 temporada + 0,35 últimos 5 + 0,15 último jogo (titular que faltou 1 jogo continua
  provável, marcado "dúvida"); suspensão por acúmulo de amarelos (`YELLOW_LIMIT`, conferir regra da competição);
  encaixe por posição real das escalações (LM/RM da ESPN corrigidos pela formação, `multi_fit`, encaixe ao cubo);
  escalação OFICIAL da ESPN substitui a provável (~1 h antes) e notícias que citam os clubes (`espn.preview`).
- ✅ Assistente: duas perguntas na mesma mensagem, "foi bom ou ruim?", quem merecia ganhar (xG/xT), principal criador,
  quem mais atacou as costas, quem menos marcou, jogador ausente explicado, respostas com abertura direta e "Em resumo".
- Limitação: abaixo da Série B não há fonte aberta acessível (OpenLigaDB é alemã; football-data.org grátis só Série A).

Rodada 5 (16/11/2026, 276 testes verdes):
- ✅ URGENTE posições: `src/squad/positions.py` — posição precisa × genérica por fonte (G/D/M/F da API-Football só diz o
  setor, não vira centroavante/zagueiro), LM/RM da ESPN pelo desenho, mesmo jogo de 2 fontes conta 1 vez, cadastro do
  Transfermarkt como desempate; `squad_from_db` usa a mesma regra. Era a causa de Yamal no meio e Koundé na zaga.
- ✅ Escalação: jogo HIPOTÉTICO contra qualquer time com escalação; campinho em pé (nota no círculo, anel de encaixe,
  sigla, nome em etiqueta); próximos jogos sem duplicar ESPN × FotMob; pré-jogo do rival com estilo e problemas recorrentes.
- ✅ Fonte FotMob (ver seção 6) + nota 2.0 por estatísticas (`src/analytics/rating_box.py`, régua própria
  `python -m src.analytics.rating_box --referencia 400`), mapa de chutes e notas na página de jogos sem lances, cartão
  do jogador estilo FC (qualidade, fase, regularidade).
- ✅ Assistente: por que venceu (`src/intelligence/match_story.py`: fatos → leitura → hipóteses), parar vários jogadores
  (fonte comum, ligação, corredor), estratégias pelo perfil medido (zona 14, profundidade, drible, condução, cruzamento,
  aéreo, proposição), perigo por critérios separados, goleiro/escalação direto, presença (banco/não relacionado),
  sprints só com dado físico real, pronome = jogador anterior, perguntas de substituição/placar/estilo/jogos parecidos.
  Disputa de pênaltis fora dos blocos táticos.
- ✅ Rodada 5 tática: `src/analytics/match_patterns.py` (bola parada, impacto das substituições — associação, não causa —,
  estado do jogo) e `src/analytics/team_history.py` (identidade com consistência, problemas que se repetem ≥4 jogos e
  ≥60%, pós-jogo × habitual, jogos parecidos); seção "🧩 Padrões e histórico" no jogo; aba "🧬 Estilo e tendências" no clube.
- ✅ `python -m src.machine_learning.benchmark`: na amostra da Copa (64 jogos) a regressão logística com distância/ângulo/
  passes (AUC 0,640) é estatisticamente MELHOR que a rede (0,623); zonas e placar quase não ajudam. Modelo em uso não
  foi trocado (decisão do usuário); painel nos Bastidores.
- Não feito: padrões ofensivos por sequência (terceiro homem etc.), perfil de treinador (fontes não trazem treinador de
  forma confiável), tracking/360 de outras ligas (não existe aberto), estaduais/Série D por notícia de escalação.

Rodada 6 (16/11/2026, 278 testes verdes) — correções pedidas com prints:
- ✅ Escalação: `canonical_names` (matchday) unifica o mesmo atleta entre fontes (Konaté/Konate, Van Dijk, Alisson ×
  Alisson Becker; dois "Gabriel" não se juntam) — acabou a "dúvida" falsa; quem não está no elenco atual sai mesmo com
  escalações velhas na base; "% das vezes que começou"; rival ≠ próprio time; pontos fortes/fracos de cada jogador em
  blocos verdes/vermelhos (`player_highlights`, temporada × mesma função); aviso de escalações velhas/ausentes.
- ✅ FotMob AUTOMÁTICA: thread `til-fotmob` (autosync.py) com o app aberto — calendário diário (1ª vez com
  FOTMOB_TEMPORADAS=2), jogos dos últimos 10 dias, histórico de 5 temporadas em lotes de 300; ~0,7 s por pedido
  (FOTMOB_INTERVALO); jogo sem dado não repete por 7 dias (`fotmob_tried`); status na barra do topo. ENABLE_FOTMOB=false
  desliga. Sob demanda: jogo sem detalhes busca a versão FotMob na hora; Escalação de time sem escalações recentes baixa
  os últimos 12 jogos. CLI `--only fotmob_tudo` (5 temporadas, tudo, retomável).
- ✅ Profundidade FotMob: `match_extra` (momentum, corredores de ataque, desfalques, craque); jogo sem lances ganha
  "O jogo pelos dados da FotMob" (`src/ui/pages/fotmob_depth.py`) e Fortes e fracos (`fotmob_strengths.py`); Assistente
  em jogo sem lances usa `src/intelligence/box_analyst.py` (ranking de qualquer número, nota, anular criador, como evitar
  gols, por que venceu, físico só se a liga mede); Comparar jogador × jogador pela FotMob.
- ✅ Classificação desenhada (escudo, faixas, últimos 5); linha do tempo sem "****" quando a fonte não traz o autor;
  erro `_detalhe` em Fortes e fracos (modo Equipe) corrigido.

Rodada 7 (18/11/2026, 370 testes verdes) — velocidade e reclamações com prints:
- ✅ Velocidade: FotMob, OpenPlay, sync de 3 h/24 h, ao vivo, fotografia do Scout e referência do "jogo típico" rodam num
  PROCESSO SEPARADO de prioridade baixa (`src/data_hub/worker.py`, status em `data/worker_status.json`, encerra quando o
  app fecha; `AUTO_SYNC_MODE=thread` volta ao jeito antigo). Gravações das threads `til-*` não derrubam mais o cache da
  tela (`_touched`). Scout lê uma fotografia pronta (`src/scout/snapshot.py`, refeita a cada 6 h) — abre na hora.
  Corrigido erro de ordenação do Scout (coluna `realismo` era dict).
- ✅ Físico por 90 no Comparar e destaques: cada número dividido só pelos minutos dos jogos em que foi medido.
- ✅ "Duplicate column names" na aba Jogadores (FotMob) corrigido (`player_stats_table`); tabelas com cores sólidas,
  calor por coluna (vermelho para números ruins), "—" no lugar de "None".
- ✅ Diagnóstico do rival (`src/analytics/vulnerabilities.py` + `src/ui/vuln_view.py`): campinho com zonas de risco
  numeradas + cartões (evidência, como explorar, base): muito driblado, desarma pouco, perde aéreo, perde duelos,
  ponta/meia que não defende, saída de bola frágil sob pressão, contra-ataque cedido, chutes de fora, corredor que mais
  sofre, cruzamentos cedidos, zagueiro baixo × nosso atacante alto. Substitui as bolinhas F.
- ✅ Busca: mesma partida de fontes diferentes aparece 1 vez (data ±1 dia + times canônicos), com o nível mais rico.
- ✅ Jogo típico: referência cresce em segundo plano até 1.500 jogos com lances (`TARGET_MATCHES`).
- ✅ Rede: "parou com erro" era a validação fixa sem `density_is_360` — corrigido. Experimentos novos E/F/G com variáveis
  enxutas (sem as 9 zonas). Na amostra de desenvolvimento o G deu ganho +0,002 mas com IC incluindo zero → rejeitado
  (critério mantido). No PC, com mais jogos, rodar E,F,G.

Rodada 8 (18/11/2026, 372 testes verdes):
- Diagnóstico: "Scout sumiu / sem Voltar / interface velha / jogos repetidos" = o PC do usuário NÃO estava neste branch
  (a `main` é a v35 antiga, sem Scout). Agora a barra do topo mostra "versão: <branch> · <commit>" (`_app_version`).
- ✅ Tema escuro nativo em `.streamlit/config.toml`: no Streamlit 1.67 o CSS não alcançava botões/caixas (brancos com
  texto branco); seletores do tema atualizados (`stBaseButton-*`).
- ✅ Elenco ATUAL pela FotMob (`FotmobProvider.roster`, tabelas `fotmob_teams` e `fotmob_rosters`, 24 h de validade,
  1º acesso ~2 pedidos): manda na Escalação (`matchday.roster`, `apply_official_roster` no `_squad`, usado também pelo
  Scout) — quem não está inscrito sai, quem chegou entra com posição/idade/altura; aba "💶 Elenco e valores" do clube
  mostra o elenco inscrito hoje com lesões antes do cadastro do Transfermarkt.
- ✅ Rede neural na página do jogo: seção "🧠 Perigo (IA)" (`src/ui/pages/danger_view.py`) — ações perigosas por time,
  quem mais criou perigo, mapa das ações coloridas pela chance. Onde a rede é usada: Assistente (ranking de perigo,
  2ª opinião), página do jogo e Bastidores. Ela só avalia jogos com lances (coordenadas); FotMob/ESPN não têm ações.
- ✅ Comparar jogo × jogo sem duplicar a mesma partida de duas fontes.

Rodada 9 (18/11/2026, 382 testes verdes):
- Diagnóstico do PC: o branch local `claude/gifted-knuth-q93cbz` do usuário NÃO tinha upstream (`git pull` falhou) e
  ficou parado numa versão antiga (o `requirements.txt` dele nem tinha FastAPI) — por isso "nada aparecia". Correção:
  `git branch --set-upstream-to=origin/claude/gifted-knuth-q93cbz` + `git merge --ff-only origin/claude/gifted-knuth-q93cbz`.
- ✅ IA do laboratório (`src/intelligence/lab_ai/`): analista PRÓPRIO dados→texto e treinável — `facts.py` (fatos de
  qualquer jogo: estatísticas FotMob/ESPN ou lances, por time e por jogador, régua da base `reference.py` com milhares
  de jogos, empates no zero tratados), `switches.py` (reação de cada defensor às inversões: quem chega primeiro, tempo,
  avanço do ataque, lado frágil), `selector.py` (regressão logística NumPy treinada com 👍/👎 — v000 = pesos de
  analista; promove só se errar menos no teste; frases aprendem por Thompson), `writer.py` (resposta direta → números →
  leitura tática → como explorar/corrigir → resumo; concordância "1 cartão"), `engine.py` (foco = time citado; "como
  explorar a França" → foco é o outro; "não tenho X medido" quando o jogo não traz). É o motor PADRÃO do Assistente
  (resposta específica do analista clássico + "Leitura da IA do laboratório"; pergunta genérica → só a IA). Gemini
  agora desligado por padrão. Registro do que mostrou: `data/learning/lab_ai_shown.jsonl`. Treino: Bastidores → 🧠.
- ✅ Página do jogo: seção "📑 Relatório da IA" (`src/ui/pages/lab_report.py`) — plano, fases, destaques, inversões.
- ✅ Algoritmo genético de escalação (`src/squad/genetic.py`): torneio, cruzamento com reparo, mutação, elitismo,
  semente; aptidão = Σ nota × encaixe + bônus por fraqueza do rival (vulnerabilities) × perfil relativo do atleta
  (últimos 15 jogos FotMob); comparado com o melhor XI húngaro; nunca escala lesionado. Escalação → Plano de jogo.
- ✅ Site: API `POST /api/v1/ai/lab/ask`, `GET /api/v1/matches/{id}/report`, `POST /api/v1/ai/genetic/lineup` (banco
  só leitura) + painéis no React (`apps/web/src/LabPanels.tsx`: assistente, relatório, genético com elenco de exemplo);
  cartões de modelo `lab-ai-analyst` e `lineup-genetic`. Deploy público ainda NÃO feito (Netlify + hospedagem da API).

Rodada 10 (18/11/2026, 390 testes verdes):
- ✅ Erro "StreamlitDuplicateElementKey vuln_pitch_…" (a leitura do rival aparece em 2 abas) — chave por aba (`where`).
- ✅ Masculino × feminino: as fontes dão o mesmo nome ao time masculino e ao feminino (Bayern com Kane e Klara Bühl).
  `src/data_hub/gender.py` ganhou `comp_sql`/`is_women_competition`/`keep_same_gender` e o filtro entrou em TODAS as
  consultas por time (escalações, números por jogador, fragilidades, próximos jogos, Scout, histórico).
- ✅ Qualidade do Scout refeita (`add_quality_scores`): encolhimento bayesiano pelos minutos (mins/(mins+900)),
  nível do clube (percentil do valor do elenco) e reputação de mercado na função (35%); fotografia nova
  `scout_universe_v2.pkl`. Clube atual nunca é a seleção (último jogo por CLUBE). Histórico do Scout só masculino.
- ✅ Tabelas: `tidy_numbers` (idade/minutos/jogos inteiros, demais com até 2 casas) em todas as tabelas.
- ✅ Buscas só ao apertar Enter/Buscar (`st.form`) + cache das opções de times (`_team_options_cached`).
- ✅ Scout: TODAS as posições no "Três melhores por posição" (ranqueia sob demanda) e TODAS as nações do mercado com
  % de adaptação cultural (`_affinity`); janela de transferências em cartões por setor (Fica/Vender/Emprestar).
- ✅ Escalação: abas "🔭 Próximo jogo" e "🧪 Jogo hipotético" separadas; só "Meu time" no topo; adversário vem do
  próximo jogo ou do botão "🔎 Analisar este jogo"; campinho editável (arrastar) nas duas; desfalques/dúvidas agrupados.
  Página do time: botão "Analisar o próximo jogo" (abre a Escalação com o rival).
- ✅ IA: `lab_ai/availability.py` (mapa de dados do jogo: o que a fonte mede e o que não mede, no rodapé das respostas e
  nos relatórios); `lab_ai/player_intel.py` — nível 1 (um lance), nível 2 (partida: técnica, pé, pressão, cruzamentos,
  finalização, conduções, defesa por terço/corredor, perdas e consequência em 15 s, blocos de 15 min, placar,
  eficiência) e nível 3 (vários jogos: regularidade, tendência, "em X de Y jogos"); afirmações tipadas FATO / PADRÃO /
  INTERPRETAÇÃO / HIPÓTESE com n. Seção "🔬 Jogador (IA)" na página do jogo; relatório da IA com destaques por jogador;
  Assistente: jogador citado → leitura dele primeiro; a IA só substitui a resposta clássica quando achou números da
  pergunta. Leitura do rival ("Onde atacar") com Fato/Padrão/Interpretação/Como explorar/Hipótese.

Rodada 11 (18/11/2026, 399 testes verdes):
- ✅ Lentidão: "modo leve" (`src/data_hub/activity.py`): a tela marca `data/ui_active`; OpenPlay, FotMob histórico,
  réguas, fotografia do Scout e jogo típico ESPERAM enquanto o app está em uso; `wal_checkpoint(TRUNCATE)` periódico e
  `journal_size_limit` (o arquivo de escrita do SQLite inchava e deixava toda leitura lenta). FotMob: 60 s entre lotes.
  Jogo hipotético só calcula após "Analisar". `TIL_MODO_LEVE=0` desliga.
- ✅ Homônimos: `same_team_names` separa pelo país das competições nacionais (`_comp_country`, `_name_countries`) e
  recusa nome com palavra a mais (Barcelona × Barcelona SC × RCD Espanyol de Barcelona); `team_matches` tira liga
  nacional de outro país. `one_per_game`: mesmo placar + um time igual em ±1 dia = mesma partida. Filtro do clube
  "Com estatísticas ou lances (sem só placar)" (padrão).
- ✅ Assistente: BUG que fazia a IA colar blocos irrelevantes — o motor normal "LOCAL_SCOPED_ENGINE" era tratado como
  "fora do assunto". Agora `lab_ai/direct.py` detecta o número perguntado (para fora, no alvo, terço final, desarmes,
  posse…) e responde direto com ranking e fonte; sem número reconhecido não acrescenta nada; sem o dado diz "não tenho".
  Página de treino renomeada "IA do laboratório (treino e bastidores)".
- ✅ Scout: viabilidade com `nationality_market` (quão comum é a nacionalidade na liga do clube + no próprio elenco;
  mesmo país = 100) e `career_context` (titular no auge em clube muito maior = exceção); pesos novos (nacionalidade 24%,
  carreira 17%) e tetos; corte inicial já considera nacionalidade; não sugere quem é pior que o titular (salvo jovem
  promissor ou oportunidade de contrato). Carências só nas posições que o time escala (`roles_used`; meia central vira
  volante/meia se o técnico não usa). Identidade: superficial < 8 jogos, inicial 8–29, detalhada 30+ e desenhos usados.
  "Três melhores por posição" ranqueia só a posição (antes vinha vazio) e filtros num formulário; idade inclusiva.
  Teto de potencial (`potencial_teto` ≥ qualidade); joias só dentro do alcance do clube. Nota externa sozinha vale
  metade. Nomes do elenco ligados ao mercado (`_merge_roster` com `canonical_names`). Empréstimos da FotMob
  (`fotmob_loans`): comprar/deixar acabar/renovar e aba dos emprestados pelo clube; janela num formulário com
  "Finalizar planejamento". Gráfico de médias × competição; radar antes × depois; dossiê PDF com campinho
  (`src/scout/dossier_pdf.py`). Fotografia `scout_universe_v3.pkl` (aproveita a v2 recalculando só as notas).

Rodada 12 (18/11/2026, 411 testes verdes):
- ✅ Assistente 100% pela nossa IA: `lab_ai/router.py` responde por intenção (próximo jogo, desfalques, quem jogou melhor
  pela nota, substituição com nota + momentum + trocas do técnico, profundidade com proxies honestos, chances claras
  perdidas, ponto forte/atenção/o que fazer melhor/como explorar — sem destacar impedimentos/cartões) e cai no
  `direct.py` (passes errados, bolas longas com aproveitamento, erros que viraram gol, defesas; ranking com minutos e
  desempate pelos minutos). Duas perguntas na mesma frase; "…? em qual momento?" fica uma pergunta só. Presença, gols,
  escalação e erros continuam no analista clássico.
- ✅ Bastidores pela matéria (`src/intelligence/course.py` + `src/ui/pages/course_view.py`): mapa de quem decide cada
  coisa (Q1), fuzzy × probabilidade (Q2), Mamdani com centroide numérico (Q3), Mamdani × Sugeno (Q4), XOR e forward
  pass do modelo em uso (Q5), passo de gradiente (Q6), diagnóstico da curva e SUGESTÃO DO PRÓXIMO TREINO (Q7), matriz
  de confusão/paradoxo da acurácia na validação real (Q8), arquiteturas (Q9), codificação/roleta×torneio/mutação (Q10),
  penalidade R (Q11), pseudocódigo e convergência do AG (Q12). Erro "numpy boolean subtract" da tabela corrigido.
- ✅ Busca mais rápida (cache por consulta; índice de jogadores em `data/processed/player_index.parquet`, refeito 1×/dia
  pelo worker). Alturas: FotMob manda (Gabriel Barbosa 1,78 m), "zagueiro baixo" exige ≥ 6 duelos aéreos e ≥ 50% ganhos.
  Leitura do rival com campinho dos jogadores nas posições + nomes clicáveis. Comparar: homônimos separados pelo id,
  aba Resumo (gols, assistências) e Aproveitamento (%); 1 jogo = totais com minutos.
- ✅ Padrões e histórico em jogo só com estatísticas: "🧠 Leitura da IA" (forte, atenção, explorar, trocas, melhor, fases).
- Site idêntico ao app: ainda não (pedido para depois).

Rodada 13 (18/11/2026, 422 testes verdes):
- ✅ Velocidade: índices novos no SQLite (visitante+data, mandante+data, competição+data, números por jogador por time,
  escalações por jogo, estatísticas por time) + `PRAGMA optimize` — antes "jogos do time" varria a tabela inteira pelo
  visitante. Os índices NÃO são criados ao abrir o banco (travava app e pytest): `python -m src.tools.criar_indices`
  (app fechado, uma vez) ou o processo de fundo com a tela parada. Seções pesadas da IA abrem sob demanda.
- ✅ Scout: régua nova (`add_quality_scores`): pico de valor de 3 anos (`valor_pico_3a_eur`, veterano de elite), nível =
  45% clube + 55% liga (`_level_map`, `clube_liga`), quem domina a liga perde menos pelo nível, 0 min no ano não herda
  histórico antigo (só 1/3), nota FotMob em todas as funções; `precocity` (valor e minutos contra a mesma idade) no teto
  de potencial; fotografia `scout_universe_v4.pkl`. Características (`src/scout/traits.py`: artilheiro, maestro,
  motorzinho, driblador, xerife, paredão, grande promessa… só ≥ P85–90 da função, com porquê). "Três melhores por
  posição" corrigido (o cache ignorava a posição). "Adicionar ao plano" com callback + barra do plano + abas com estado.
  Elenco e notas pelos jogos do PRÓPRIO clube (`club_player_stats`, `roster_quality`: homônimos não zeram mais).
  Dossiê com porquês/atenção (`why_chosen`) e mais motivos de recusa (não agrega, pior que o titular, fase, estilo,
  lesões, salário). "Finalizar planejamento" mostra o elenco planejado no app (`src/ui/plan_board.py`: campinho +
  profundidade por posição). Sem lista oficial, quem não joga há 300+ dias sai do elenco (Diogo Jota, Izquierdoz).
- ✅ Jogo: abas Perigo/Relatório/Jogador (IA) viraram partes de Redes & xT, Padrões e Jogadores (abrem sob demanda);
  "⚖️ Os dois times"; xT/jogadas/importância seguem o período escolhido; corredores defensivos desenhados no campo;
  bola aérea contada honestamente (vitória = "Aerial Lost" do rival; nada de passes altos como "disputas ganhas" —
  era o "12 de 12 (100%)"); sem o interruptor "Só partidas reais"; jogo sem estatística diz que nenhuma base achou.
  Clube: formações com padrões de ataque e defesa (`team_history.formation_patterns`).
- ✅ Pré-jogo (`src/squad/matchups.py` + `src/ui/matchday_view.py`): cartão do confronto, campo único com os dois XIs,
  confrontos meu time × rival (FORÇAR/PROTEGER/EVITAR; duelos por desenho em 5 fundamentos + estilo × problema
  sistêmico; "escancarado" só topo×fundo da base), índice fuzzy Mamdani de exploração, 👍/👎 por confronto; conteúdo
  antigo nas abas Onde atacar / Escalações e porquês / Leitura do rival / Onde sofremos / Editar o campinho / Notícias.
- ✅ IA única (`src/intelligence/lab_brain.py`): um lugar para o 👍/👎 de qualquer tela (pesos Beta por tipo, 0,6–1,4),
  "🧠 Treinar tudo" (seletor do Assistente, rede de perigo com os parâmetros sugeridos pela Q7, réguas, índice de busca).
  Bastidores: "IA única" + matéria com "Em palavras simples" e "Onde está no app" em cada questão (`course.SIMPLE`).
- Site idêntico: NÃO feito. Caminho honesto para ficar idêntico: publicar o próprio app Streamlit (não reescrever em
  React) com uma cópia só-leitura do banco — exige hospedar o banco (vários GB) e decidir onde.

Rodada 14 (18/11/2026, 427 testes verdes):
- ✅ Travamento do pytest/app: índices de velocidade fora da abertura do banco (`ensure_speed_indexes`,
  `python -m src.tools.criar_indices`, worker com a tela parada).
- ✅ Pré-jogo: "Onde atacar/Onde sofremos" ignora quem não joga (desfalque ou fora da provável) — `vuln_view.render(...,
  lineup=, out=)`. "Porquês" do XI: FotMob omite stat zero → só físicos são escalados (`PHYSICAL_KEYS`); totais de
  goleiro viram por 90; indicador com > 45% de zeros na régua não vira destaque (acabou "bloqueios 0,11 melhor que
  92%" de centroavante e "erros que deram chance 20,0"); plural correto ("laterais"); texto diz "números de N jogos".
- ✅ Scout: homônimo do cadastro recebe o histórico pelo CLUBE (Zé Lucas, Otávio etc. tinham nota 48 de preenchimento);
  sem minutos e sem valor = sem nota (lacuna); zagueiro/volante medidos também pela construção (passes que quebram
  linhas, vezes driblado); jovem ≤ 23 no topo do valor da função pesa mais a reputação (Cubarsí); fotografia v5.
  `python -m src.tools.onde_esta "Nome"` explica por que um jogador não aparece (Mauro Coronel: liga paraguaia está na
  lista da FotMob, id 199, mas os jogos dele ainda não foram baixados com detalhes).
- ✅ Empréstimos registráveis à mão (`scout_manual_loans`) somados aos da FotMob na janela (comprar/deixar acabar/renovar;
  reintegrar/vender/renovar).
- ✅ Jogo de ida "sumido": não era apagado — o filtro padrão do clube escondia jogos só com placar. Padrão agora "Todos os
  jogos"; teste garante que dois jogos com mesmo placar/times/competição em datas diferentes nunca se juntam.
- ✅ PageRank (`src/analytics/pagerank.py`): força real dos times na página da competição (perdedor "vota" no vencedor,
  laço para quem vence); já existia na rede de passes.
- ✅ IA do Assistente treinável como a rede de perigo (`src/intelligence/lab_ai/trainer.py`): 👍/👎 (peso 3) + rótulo
  automático das perguntas que pedem um número, separação por pergunta, curva treino × validação, parada antecipada,
  promoção só se errar menos, sugestão dos próximos parâmetros; "Treinar tudo" usa isso.

Rodada 15 (19/11/2026, 429 testes verdes):
- ✅ Ligas sul-americanas: a fila de detalhes da FotMob era "Brasil/Europa inteiros (5 temporadas) antes de tudo" — o
  Paraguai nunca chegava (Mauro Coronel: 1 jogo com números). Agora a fila vai do MAIS RECENTE de todas as ligas (faixas
  de 120 dias) e as sul-americanas estão na prioridade (`PRIORITY`); atalho `--ligas sulamericanas` (`REGIONS`).
- ✅ Velocidade: (1) conexão do SQLite reaproveitada por thread no banco principal (`_thread_conn`; no Windows cada
  abertura custa 10–30 ms e uma tela abria dezenas; `TIL_REUSE_CONN=0` desliga); (2) versão de cache POR TIME
  (`team_version`: só muda com jogo/estatística nova do time ou na virada do dia) — a versão geral mudava a cada 10 min
  nas atualizações e apagava o cache de todas as telas; (3) caches pesados em disco (`persist="disk"`: estilo do clube,
  formações, histórico/padrões, fragilidades do rival, próximo jogo, confrontos, elenco, perfil) — reabrir o app é
  instantâneo; (4) pré-aquecimento: depois de uma busca, a página dos 2 primeiros times é calculada em segundo plano.
- ✅ IA do Assistente: avaliação detalhada (`trainer.evaluate`: acerto do 1º fato, AUC, precisão/revocação/F1, perda),
  promoção exige perder menos E não acertar menos o 1º fato, validação cruzada em 5 dobras por pergunta
  (`cross_validate`) e busca automática η × λ (`auto_search`) na tela de treino.

Rodada 16 (19/11/2026, 435 testes verdes) — avaliação de jogadores refeita (diagnóstico em docs/DIAGNOSTICO_AVALIACAO.md):
- ✅ Etapa 0: seleções reconhecidas (lista ampla PT/EN + "U20/Sub-20"; Monaco fica clube) — Tzolis/Son/Irankunda não têm
  mais a seleção como "clube atual". `python -m src.tools.cobertura_jogadores` mede a cobertura POR JOGADOR por competição.
- ✅ Etapas 1–5 (`src/scout/evaluation.py`, CLI `python -m src.scout.evaluation`, refeito 1×/dia pelo worker →
  `data/processed/evaluations.parquet`): jogo a jogo (titular × reserva pela escalação, posição pela escalação → cadastro,
  adversário pelo PageRank da competição, casa/fora, posse do time); uso (jogos, minutos, titularidades, entradas, % dos
  minutos do time); por 90 com ações defensivas ajustadas pela posse; fatia do xG+xA do time; percentil DENTRO da
  função e da competição (métrica ausente = não avaliada); avaliações separadas — desempenho/90, temporada (≥ 900 min e
  ≥ 35% dos minutos), regularidade, impacto, contra fortes, potencial, revelação, custo-benefício, geral entre ligas
  (nível da competição ESTIMADO: tabela prévia + jogadores que atuaram em duas competições); função tática pelo perfil;
  ficha explicável (qualidades, limitações, contexto, onde rende, não avaliado/não observável); validação (estabilidade
  entre turnos, zero sem minutos, zero reservas, viés por cobertura). Tela nova "🏆 Rankings" no menu.
- ✅ Nota antiga do Scout (mantida como avaliação geral): 0 min no último ano = sem nota; fama de mercado × minutos do ano
  (peso cheio só com 1.350+ min); fotografia v6.
- Pendente: modelo aprendido de transferência entre ligas (hoje: estimativa prévia + pares), custo-benefício e idade só
  para quem está no cadastro do Transfermarkt sem homônimo.

Rodada 17 (19/11/2026, 438 testes verdes):
- ✅ Monitor de velocidade (`src/ui/perf.py`): tempo de cada tela e das análises pesadas (@timed) em data/perf.jsonl;
  barra do topo mostra a última tela; Bastidores › "⏱️ Velocidade do app" com mediana/90%/pior e alerta.
- ✅ Nível das ligas APRENDIDO (`evaluation.league_model`): nota = habilidade + facilidade da competição (3 anos, ≥ 450
  min), mínimos quadrados alternados com regularização para a estimativa prévia; competição com < 3 jogadores ligando
  réguas fica na estimativa e é marcada.
- ✅ Idade/valor para quem não está no Transfermarkt: elenco da FotMob (`fotmob_rosters`) e Wikidata
  (`src/data_hub/sources/wikidata.py`, CC0, só nome único de jogador; worker completa 400/dia; CLI
  `python -m src.data_hub.sources.wikidata --limite 1500`).
- ✅ Download FotMob mostra ritmo e tempo que falta; `--intervalo` ajusta o ritmo só naquela execução.
- ✅ Plano completo de publicação 24 h idêntica ao app: `docs/PLANO_PUBLICACAO.md` (VPS + SQLite WAL + Litestream,
  worker como serviço, Caddy/Cloudflare, CI, monitoramento, licenças e 3 caminhos de abertura).

Rodada 18 (19/11/2026, 445 testes verdes):
- ✅ `python -m src.scout.evaluation` travava na base grande: a função tática comparava cada jogador com todos os
  colegas (O(n²)). Agora os percentis são calculados de uma vez (`_strict_pct` + `_classify`, mesmo resultado, 60 mil
  jogadores em ~0,5 s); a média ponderada do nível das ligas também ficou sem laço por grupo.
- ✅ Publicação GRÁTIS (`docs/PLANO_PUBLICACAO.md` reescrito): Hugging Face cobra apps Docker desde 29/09/2026 e
  Oracle/Google pedem cartão → plano = app no PC + Cloudflare Quick Tunnel (sem conta). `scripts/apresentar.ps1` pede
  a senha (só na memória da janela), liga o app com `AUTO_SYNC=0`, abre o túnel e copia o link; `python -m
  src.tools.apresentacao` confere tudo antes. `src/ui/gate.py`: acesso pelo túnel (cabeçalhos Cloudflare/proxy ou Host
  externo) = visitante → senha `TIL_SENHA` (hash + compare_digest) e botões pesados bloqueados (`visitor_blocked`);
  localhost entra direto. `TIL_MODO_PUBLICO=1` trata todos como visitantes e desliga a atualização automática.

Rodada 19 (19/11/2026, 454 testes verdes):
- ✅ Scout sem Série B/C e sul-americanas: os números por jogador da FotMob vêm SEM posição (só o goleiro) e o universo
  descartava quem não tinha posição. `engine.fill_positions_from_lineups` completa pela escalação do mesmo jogo e a
  posição mais comum ignora vazios; Rankings herdam a posição dos outros jogos (reserva). Na base de dev o universo foi
  de 22 → 188 jogadores. `engine.merge_rankings`: nota dos Rankings (geral entre ligas) entra na qualidade (25–45%
  conforme minutos; homônimo fora), completa idade/valor/liga de quem não está no Transfermarkt; filtro "Origem"
  (`origin_group`: Série B, Série C, América do Sul…) e colunas Liga/Nota dos Rankings na Busca manual. Fotografia v7;
  `python -m src.scout.snapshot` refaz completa; fotografia antiga reaproveitada fica "parcial" (aviso + refeita).
- ✅ Erro `scout_dec_gabriel_oliveira` (mesmo atleta 2× na janela): elenco sem duplicata (nome+idade) e chave única.
- ✅ Velocidade/celular: modo congelado (`TIL_CONGELADO=1`, `activity.frozen`): versões de cache sem a data, catálogo
  não muda, rede bloqueada na tela (só raw.githubusercontent do StatsBomb), caches pesados em disco sem expirar
  (`context.heavy_cache`: montagem do jogo, lances processados, Scout). Pré-aquecimento (`src/ui/warmup.py`, últimos
  jogos/times em data/recent_views.json, status em data/warmup_status.json e nos Bastidores) com tela de carregamento
  (`src/ui/loading.py`: campinho animado + passos; cobertura com atraso de 0,35 s em toda troca de tela). Visitante
  lembrado 12 h por cookie (HMAC da senha + dia, nunca a senha). Script com compressão do websocket.
- ✅ Fontes (`docs/FONTES_ANALISE.md`): ESPN `'id'` (item sem id derrubava a tarefa) corrigido; "database is locked" com
  nova tentativa (`sync._with_lock_retry`); painel junta tarefas (fotmob ← fotmob_jogos…, intl ← open_sources), marca erro
  antigo e "exemplos internos" (simulated). Agenda em 3 ritmos (`autosync.QUICK/DAILY/WEEKLY`, `MANUAL_ONLY`): bases
  históricas 1×/semana (antes relidas todo dia), API-Football e estatisticas_brasil só manual. Understat continua fora do ar.
- Pergunta "24 h sem o PC, grátis": com a base inteira não existe opção grátis sem cartão; proposta = versão vitrine no
  Streamlit Community Cloud (base reduzida publicada pelo PC) — ainda NÃO implementada (decisão do usuário).

Rodada 20 (19/11/2026, 467 testes verdes) — pedidos com prints do celular:
- ✅ Interface: a barra de busca/nível/idioma/jogo recente/"Foco tático"/status saiu do topo de TODAS as telas — busca e
  nível ficam só no 🔎 Buscar (`search_all.search_box`, formulário), idioma e status no popover ⚙️ Bastidores. Nenhum jogo
  pré-carregado (antes a final da Copa 2022 abria sozinha) e nenhum clube escolhido de fábrica (Scout/Escalação começam
  vazios). Gráficos sem barra de ferramentas/zoom (`src/ui/plot_config.py` envolve o plotly_chart uma vez + CSS do botão
  de tela cheia). Busca manual do Scout num formulário com "🔎 Buscar com estes filtros" (+ filtro por nome).
- ✅ Próximo jogo do Bayern ("FC Cologne" = "1. FC Köln"): `src/data_hub/team_alias.py` aprende apelidos pelos jogos em
  comum entre fontes (data ±1 + mesmo placar + um time igual, ≥ 2 jogos, nunca masculino×feminino/base); `same_team_names`
  usa; worker refaz 1×/dia; CLI `python -m src.data_hub.team_alias`. Versão dos caches da Escalação com "r20".
- ✅ Scout: 👍/👎 em cada sugestão (`scout_player_votes`, ±3 por voto líquido na ordem, não adiciona nem descarta; recusas
  continuam por clube); nunca sugere quem o próprio clube emprestou (`_not_ours`); joias com controle "Valor máximo"
  (padrão 75% da capacidade = maior compra 5 anos/faixa) e opção de incluir quem não tem valor; feminino fora
  (`fotmob_teams_v2` resolve o código do clube só com jogos do mesmo gênero — a antiga podia guardar o time feminino de
  "Cruzeiro"; `gender.drop_women_players` no universo/elenco); um nome por clube (`canonical_clubs`); homônimos com
  minutos/nota dos jogos do próprio clube (`fill_homonyms_from_club`); elenco usa a nota do mercado (régua do clube só
  completa quem falta).
- ✅ Overall 0–100 (`src/scout/overall.py`): reputação ajustada pela idade + desempenho na função × nível + nível da liga,
  curva tipo FC por família (mediana ≈ 63) + elite pela colocação (1º = teto da posição: ST 94, ponta 93, meia/volante/
  zagueiro 92, GK 91, lateral 90), pesos calibrados numa grade pelos ~42 craques de referência do usuário com trava de
  correlação ≥ 0,55 com o desempenho; relatório em data/processed/overall_calibration.json e no Scout ("ℹ️ Como a nota é
  feita"). Fotografia v8. Potencial recalculado na escala nova (+ seleção de base).
- ✅ Cobertura: FotMob com seleções de base (Mundial Sub-20/17, Sul-Americano Sub-20, Euros de base, Libertadores Sub-20 —
  `YOUTH_LEAGUES`, atalho `--ligas base`) usadas só como PROMESSA (traço "🏅 Seleção de base", "🌱 Grande promessa" com ≥ 3
  jogos; fora dos números de clube); Série C na prioridade e em `--ligas brasil`; 13 ligas novas (Rússia, Arábia, Japão,
  Coreia, Catar, Emirados, Romênia, Israel, Hungria, Bulgária, China, Austrália, México 2ª); `--only fotmob_elencos`
  (elenco atual de todos os clubes das ligas: idade, valor, posição — completa o "Sem referência" da Série B/C).
- ✅ Treino da IA pelo link (`src/ui/pages/ai_trainer.py`, Bastidores › "🎓 Treinar a IA (guiado)", botão no Assistente):
  1 Pergunte (perguntas sugeridas abrem no Assistente) · 2 Avalie (👍/👎 + motivo + comentário; respostas gravadas em
  data/learning/answers.jsonl) · 3 Treine (1 botão, parâmetros sugeridos pela IA, liberado para visitante) · 4 Onde
  melhorar (motivos, tipos com mais 👎, comentários, dicas). Treinos pesados continuam só no PC.

Rodada 21 (19/11/2026, 475 testes verdes):
- ✅ Erro `UnboundLocalError: pd` em Bastidores › Velocidade (import local escondia o módulo) corrigido.
- ✅ Overall mais exigente (`src/scout/overall.py`): componente novo T = nota FotMob 12 meses ajustada pela liga;
  Z padronizado por família e encolhido pela disponibilidade (min 12 m / 1.800); overall pela COLOCAÇÃO GLOBAL
  (`LADDER_R/LADDER_O`: ~10 jogadores 90+, ~40 87+, ~80 85+, ~400 80+, universo de referência 20 mil, reescalado em
  bases menores; resto pela curva `REST_*`, mediana ≈ 62) + teto por família; calibração com craques (sobe) E tetos do
  usuário (`REFERENCE_CEILINGS`: Maddison, Isak, Gnabry, Ekitiké, Musiala… ≤ 85; Lacroix ≤ 87); relatório com
  distribuição e tetos no Scout. Fotografia v9. Musiala saiu da lista de craques (pedido do usuário).
- ✅ Scout: "A IA sugere para" — carências / todas as posições / escolher posições.
- ✅ Velocidade: votos (Scout, Assistente, confrontos) em `st.fragment` — o clique refaz só o botão; abas pesadas montam
  só a aba aberta (`st.tabs(..., on_change="rerun")` + `if aba.open is not False`) no Scout, Escalação e clube; tela de
  carregamento com animação por área (`loading._ANIM`: assistente, buscar, scout, escalação, rankings, comparar, jogo,
  time, jogador, bastidores).
- ✅ "Onde ganhar o jogo" (`squad/matchups.py`): régua v2 com impedimentos, cruzamentos certos/tentados, bolas longas,
  passes que quebram linhas; duelo novo "pressão na saída"; combinações (`combo_findings`: cruzamento + cabeceio × zagueiro
  fraco no alto, bola longa nas costas × defensor que perde duelos — velocidade não é medida —, atacante deles no limite
  do impedimento, nosso atacante impedido, pivô que perde a bola de costas, deixar cruzar quem erra); de onde saem os gols
  (`shot_findings`, mapa de chutes: contra-ataque, bola parada, cabeça × normal da base); no máximo 2 dicas do mesmo tipo.
- ✅ Link FIXO + contas: `scripts/apresentar.ps1 -Tunel auto|tailscale|ngrok|cloudflare -Dono email` (Tailscale Funnel/ngrok
  = link sempre igual); `TIL_CONTAS=1` + código de convite `TIL_CONVITE`; `src/ui/accounts.py` (data/contas.db, scrypt,
  cookie assinado 30 dias, Google via `st.login` quando `.streamlit/secrets.toml` tem [auth] + Authlib —
  `python -m src.tools.configurar_login`); Bastidores › 👥 Contas (só dono: PC ou e-mail `TIL_DONO_EMAIL`); "Sair da conta".

Rodada 22 (20/11/2026, 499 testes verdes):
- ✅ Correções: Comparar mostrava "4 jogos" quando eram 40 (`components.fmt_num` cortava zeros de inteiros); recorte
  "Temporada mais recente" = todos os jogos desde o início da temporada (antes últimos 40); rótulos `rec_p90/disp_p90`
  com nome de futebol; tela de carregamento sem nomes de times/jogos (passos agrupados).
- ✅ Jogos de ontem: `FotmobProvider.sync_dates` (1 pedido por dia, `/api/data/matches?date=`) a cada 20 min no processo de
  fundo (`autosync._results_loop`) + botão "🔄 Atualizar resultados agora" nos Bastidores (só dono); ESPN ao vivo olha
  também ontem; modo congelado renova o catálogo a cada 3 h (`FROZEN_SETTLE_S`); `apresentar.ps1` agora deixa a
  atualização LIGADA (só `-Congelado` desliga). Causa provável no PC: o script de link desligava AUTO_SYNC.
- ✅ Janela de cmd: tarefa agendada antiga (`cmd /c`, a cada 3 h). `scripts/agendar_atualizacao.ps1` recria com
  `pythonw` (sem janela) + `src/tools/sync_silencioso.py` (pula com o app aberto) e `-Remover` apaga; `src/tools/proc.py`
  roda git/tasklist sem janela; `apresentacao` avisa se a tarefa antiga existe.
- ✅ Scout: mesmos filtros (idade, qualidade, valor, nacionalidade) no Top 5 e nos Três melhores (`_ai_filter_form`);
  "bom senso de patamar" (`engine.star_gap`: maior valor da carreira × jogador mais valioso do comprador, qualidade × melhor
  do elenco) — estrela fora do patamar vira "Fora da realidade do clube" e some da lista (interruptor mostra).
- ✅ Visão conjunta como padrão: todos os níveis de jogo na busca (`DEFAULT_LEVELS`), Rankings em todas as competições
  com "🌍 Geral entre ligas", Comparar na temporada, Escalação com 20 jogos.
- ✅ Velocidade (medida numa base SIMULADA de 301 mil jogos): catálogo único em memória por processo
  (`DataHubDB.catalog_memo/catalog_view`, incremental por `last_synced`, cópia em `data/processed/catalogo_*.parquet`);
  busca 4,5–9 s → 0,1–0,3 s; elenco da Escalação 15 s → ~4 s (`gender.women_only_players` e `clubs._name_countries`).
- ✅ Scout: dribles e desarmes da FotMob NUNCA entravam (chaves `dribbles_succeeded`, `matchstats.headers.tackles`);
  `engine.derived_rates` calcula % de passe/duelo/aéreo/drible/cruzamento/bola longa/chute pelas somas.
- ✅ Overall: `REFERENCE_TARGETS` (~130 notas-alvo de consenso, editáveis) + correção ridge dos vieses (idade, liga,
  minutos, posição) validada fora da amostra, distribuição mantida; tabela "nossa nota × referência" no Scout.
- ✅ Potencial (`src/scout/potential.py`) ao lado do overall: idade × talento (produção por posição, nota, minutos ×
  nível, valor para a idade, toques, seleção de base com percentil na competição, físico), com porquê e confiança.
  Fotografia do Scout v10.
- ✅ Seleções de base pelo id da FotMob: clube atual pelo elenco FotMob/último jogo por clube; homônimo resolvido pelo
  clube; quem só tem base entra com qualidade ESTIMADA (`youth_only_players`); elencos Brasil/América do Sul 1×/semana.
- ✅ Identidade tática (`src/analytics/tactical_identity.py`, `src/ui/identity_view.py`, `docs/IDENTIDADE_TATICA.md`):
  desenho por fase, saída com 3, PPDA real/aproximado, altura do bloco, transições, corredores, consistência, recortes,
  treinadores, contratação por função, plano contra o rival; aba no time, no pré-jogo, no Scout e no Assistente.
- ✅ Interface: `kpi_cards` (ícone + barra) e `versus_hero` (Comparar); faixa nos indicadores.
- ✅ Publicação 24 h: pesquisa no `PLANO_PUBLICACAO.md` §6.7 (app no Streamlit Cloud + núcleo privado no Hugging Face +
  lances das fontes públicas + Google login; pagamento único = mini PC); `python -m src.tools.publicar_nucleo` gera
  `data/publicacao/nucleo.db`; `src/tools/baixar_nucleo.py` baixa no servidor quando `TIL_NUCLEO_URL` existe.
- Não verificável daqui: notas de jogadores reais na base do PC (ajustar `REFERENCE_TARGETS` se algum nome ficar longe).

Rodada 23 (20/11/2026, 507 testes verdes) — inspiração FM24 (prints) com as cores do laboratório:
- ✅ Atualização "com o PC desligado": ao entrar no Windows (tarefa `TacticalLabAoLigar`, 2 min depois), a cada 3 h e às
  6h (`-WakeToRun`: acorda da suspensão; desligado de vez nada roda) — `sync_silencioso.catch_up` busca os resultados de
  CADA dia perdido (FotMob por dia, até 30 dias, `autosync.missing_days`) + detalhes desses jogos; com o app aberto as
  tarefas não fazem nada. `scripts/atualizar_tudo.ps1` (e `-Rapido`) roda em ordem tudo o que ficou faltando.
- ✅ Atributos estilo FM 1–20 MEDIDOS (`src/scout/attributes.py`): percentil na função com encolhimento pelos minutos;
  mentais não observáveis e velocidade sem sprints aparecem como "não obs."; grupos para radar; estrelas de capacidade e
  potencial pelo titular típico da liga (P75); veredito do olheiro 1–20; prós/contras (atributos, pé, altura, fase,
  seleção de base, estrangeiros, patamar). Fotografia do Scout v11 (`snapshot.with_attributes`).
- ✅ Jogador: aba "📋 Visão geral (olheiro)" (`src/ui/player_fm.py`: informação-chave, estrelas, atributos coloridos,
  radar, forma, prós/contras); dossiê do Scout com veredito + comparação do elenco na posição.
- ✅ Time: "🏠 Painel" (classificação, calendário e resultados, próximo jogo com lesões, estatísticas com colocação,
  dados dos jogadores, posição ao longo da temporada) e "📋 Relatório do olheiro" (`src/analytics/team_report.py`,
  `src/ui/team_report_view.py`: fortes/fracos com colocação na competição, jogadores-chave, jovem promessa, lesões,
  treinador/formação/mentalidade/pressão, factos do elenco × média da liga); no pré-jogo, com comparação de equipe.
- ✅ Interface: `src/ui/fm.py` (painéis, listas com ícones, atributos, radar, estrelas, veredito, pessoas, factos) + CSS
  global — todo `####`/`#####` vira cabeçalho de painel, expansores no mesmo padrão, cartões compactos no celular.
- ✅ Corrigido: apelido "tricolor" fazia São Paulo virar Fluminense (dedupe da busca e tabela com 22 times);
  legenda do momento ("verde/azul" com barras azul/vermelho); comparação do elenco quebrava (coluna `_cand`).
- ✅ Velocidade: universo do Scout em memória por processo (`snapshot.cached_universe/cached_data`, sem cópia a cada
  clique); Elo dos adversários com chave pela revisão do catálogo (antes refeito a cada jogo: forma de jogador 18 s →
  ~4 s na base simulada de 301 mil jogos); posição ao longo da temporada incremental.
- Seu PC não estava ligado a esta sessão: os comandos ficam para o `atualizar_tudo.ps1`.

Rodada 24 (20/11/2026, 515 testes verdes) — lista do usuário com overall, homônimos e cobertura:
- ✅ Identidade: histórico do Scout agrupado por PESSOA (`engine.assign_person_ids`: id da FotMob; sem id, junta ao id
  do mesmo nome no MESMO clube; senão "nome|clube") — o Otávio goleiro do Cruzeiro e o Otávio do Paris FC são dois
  perfis. Cadastro Transfermarkt só casa com a pessoa quando confere (`match_market_to_history`: nascimento > 13 meses
  ou goleiro × linha = outra pessoa; clube/nascimento/país somam; homônimo sem confirmação fica separado). Idade, país,
  valor, altura e clube inscrito pelo elenco FotMob (`attach_roster_identity`). Coluna `pid` única; página do jogador
  aberta de um elenco/tabela recebe o clube (`nav.open_view(..., club=, pid=)`) e mostra só o atleta desse clube.
- ✅ Cobertura: atleta ativo = 90 min no último ano (`ACTIVE_DAYS/ACTIVE_MIN_MINUTES`; antes 450 min e 4 jogos em 180 dias).
  `python -m src.tools.cobertura_scout` → docs/COBERTURA_SCOUT.md (por liga: na base, no Scout, com qualidade/idade/
  país/valor/potencial e o motivo de quem falta). Fotografia do Scout v12 (precisa refazer: `python -m src.scout.snapshot`).
- ✅ Qualidade única: elenco do Scout, Rankings (colunas Qualidade/Potencial do universo) e campinho do pré-jogo usam a
  qualidade do universo (`matchday_view.unified_quality`, ajustada à função pelo encaixe, até −8).
- ✅ Overall mais justo: veterano ×1,49 no máximo (era ×2,2), régua mais estreita para goleiros/laterais/zagueiros
  (`FAMILY_SPREAD`), tetos GK 90/FB 89/CB 91, lesão longa usa 85% da melhor temporada recente (`previous_season_minutes`),
  correção mais forte, ~70 alvos novos (goleiros e laterais inflados, veteranos, brasileiros). Liga do clube observado =
  competição do último jogo (acabou "Premier League" no Inter Miami). Não verificável daqui: notas reais no PC.
- ✅ Busca manual: Nome, Posição, Idade mín/máx, Qualidade mín/máx, Origem ("América do Sul (com Brasil)", "Brasil (todas
  as séries)", liga + país do clube), Nacionalidade, Liga, Clube, Potencial mínimo, Valor mín/máx (sem valor não some);
  coluna Potencial; potencial mínimo nas listas da IA. Atributos e nota da contratação em 1–100 (estrelas mantidas).
- ✅ Relatório do time: temporada atual (≥ 8 jogos) ou últimos 30 jogos COM números por jogador, partida única, atleta único
  (`team_report.key_players`); médias da liga pelos elencos inscritos dos clubes da competição (`league_rosters`).
- ✅ Desenho por fase: k-médias exato 1D (`tactical_identity.shape_lines`, linha de trás ≥ 3) — acabou o 1-9-1.
- ✅ Dicas individuais (`src/squad/advice.py`): cada confronto com lado, perfil completo do atacante, 2ª fraqueza do
  defensor, quem apoia, nosso desenho e o modelo do rival (posse/pressão/cruzamentos); "Onde atacar" com plano combinado
  por jogador e 2×1 no mesmo lado (`vulnerabilities.personalize`).
- ✅ Treino da IA: 10 parâmetros (taxa, L2, épocas, paciência, lote, validação, peso 👍/👎, peso automático, redução do
  passo, semente) com (i) e recomendação pelo estado (`trainer.PARAMS/recommend`); abas "Em palavras simples" × "Parte técnica".

Rodada 25 (20/11/2026, 523 testes verdes) — lista "melhores do mundo" absurda, lentidão, busca de clubes:
- ✅ Nota v2 (`src/scout/rating_engine.py`): 9 atributos medidos (SHO/CRE/DRI/PAS/DEF/PHY/AIR/SEC/MOB; goleiro GKS/GKD/GKE)
  em percentil na família, pesos POR POSIÇÃO (volante: DEF 30%/PHY 20%/PAS 20%…), OVR bruto = 0,75·W + 0,15·E (2 maiores
  qualidades importantes) + 0,10·C (minutos + nota FotMob ≤ 5%) + polivalência (+0,5 a +1,5) − deficiência relevante;
  VALOR DE MERCADO E FAMA = 0%; números por 90 com peso no tempo (`*_p90w`: último ano 1 · 1–2 anos 0,6 · 2–5 anos 0,25);
  amostra pequena puxada ao meio (min/(min+450)) + `confianca_nota`; dificuldade limitada (−8 a +5, nível + adversários);
  estilos com % (destruidor/organizador/box-to-box, lateral ofensivo/equilibrado/defensivo, ponta driblador/finalizador…).
  Sem números por posição suficientes → desempenho geral + nota + nível (sem reputação), marcado em `ovr_motor`.
  Escala global (escada) e correção ridge mantidas; calibração `calibrate_v2` com erro fora da amostra; âncoras novas da
  lista do usuário (Mbappé/Kane 92, Romero 77, Rojas 72, Zé Lucas 70, M. Pereira 82, Benzema/Dovbyk/Maddison rebaixados…)
  e `POTENTIAL_TARGETS` (Yamal 95, Zé Lucas 86, Kaiki 85…) calibrando o crescimento (k 0,8–1,6). Ficha "De onde vem o
  overall" na visão geral do jogador. Fotografia v13 (`python -m src.scout.snapshot`).
- ✅ Potencial para todos os jovens ≤ 23 (sem nota atual = ESTIMADO pelos sinais, marcado); potencial ≥ overall; coluna
  Potencial e Estilo no elenco do Scout.
- ✅ Busca de clubes (`squad.clean_team_options`, usada no Scout/Escalação e no 🔎 Buscar): feminino/base fora, grafias do
  mesmo clube viram uma (núcleo + país dos jogos), nome sem palavra parecida sai (Lokomotiv em "cruzeiro"); `team_table`
  com país. `canonical_clubs` por região — acabou Raphinha/Pedri no "Barcelona SC".
- ✅ Velocidade: índice núcleo/pid no `find_player` (`snapshot._index`), `quality_map` para Rankings/campinho, identidade
  do rival memorizada (`matchups._identity_memo`).
- ✅ Rede neural: MemoryError (2,2 mi de lances) corrigido — float32 sem cópia, perda por época numa amostra de 200 mil e em
  blocos (`_out`), previsões em blocos; painel completo da rede também dentro de "IA única (treinar tudo)".
- ✅ Mecanismos táticos com evidências cruzadas (`src/squad/patterns.py`): transição, bloco baixo, lados/cruzamento,
  pressão na saída, segunda bola, presença na área, bola parada — só com evidência nos números dos dois times; 2+
  evidências = escancarado; confiança pela amostra; espelho defensivo. Duelos contra o mesmo defensor viram 1 cartão
  (`merge_same_defender`).
- ✅ Base: FotMob com 9 competições novas (Ásia Sub-20/23, CONCACAF Sub-20, Eliminatórias Euro Sub-21, Intercontinental
  Sub-20, Amistosos Sub-21, Toulon, Olimpíadas, UEFA Youth League); `atualizar_tudo.ps1` baixa calendário + detalhes de
  5 anos (`--ligas base --temporadas 5`). Sul-Americano Sub-17 e torneios africanos de base não existem na FotMob.
- ❌ Resultado na base real (lista do usuário): o motor por atributos colocou jogadores com 0–40 minutos (Luuk de Jong,
  Ratão, Tissoudali), goleiros bolivianos e a Série B no topo; Mbappé 88, Haaland 84. REVERTIDO na rodada 25b.

Rodada 25b (20/11/2026, 526 testes verdes) — correções depois da reclamação ("estragou o app"):
- ✅ Nota volta ao modelo anterior (reputação + desempenho + nota FotMob + nível, calibrado) — `rating_engine` fica só como
  LEITURA (atributos medidos e estilo na visão geral do jogador, sem dizer que é a fórmula da nota). Correções do que
  inflou a rodada 24: temporada anterior só conta para quem já voltou a jogar (≥ 300 min no ano); teto pela minutagem
  (`overall.minutes_cap`: até 300 min → 72, cresce até 1.800 min); 0 min no ano continua sem nota. Fotografia v14.
- ✅ Nome de uma palavra (Saúl, Fred, Gerson, Otávio) só junta cadastro × jogos com clube ou nascimento conferindo (o Saúl de
  41 anos era outro Saúl).
- ✅ Comparar: todas as grafias do mesmo nome ("Gerson" × "Gérson", `compare.name_variants`) e o homônimo do CLUBE escolhido;
  limite de linhas maior (Gerson do Cruzeiro aparecia com 1 jogo).
- ✅ IA única voltou a ser como era (sem a sub-aba da rede de perigo). O treino da IA do Assistente ganhou os controles no molde
  da rede de perigo: neurônios por camada oculta (vazio = 1 neurônio), η, épocas, L2, lote, experimentos A–D (1 neurônio, 8,
  16→8, 32→16), tentativas por clique, treino em segundo plano (thread + `data/learning/assistant_train_status.json`), cada
  um com (i) e recomendação pelo estado (`trainer.NET_HELP/recommend_net/train_network/run_experiments`); a versão campeã
  pode ser uma rede (`selector.mlp_from_record`).
- ✅ Probabilidades do jogo no pré-jogo (`src/analytics/score_probs.py`): placares (mapa como o do Sofascore), vitória/empate/
  derrota, mais de 2,5 e ambos marcam; mata-mata jogo único (prorrogação 1/3 dos gols + pênaltis 50%), jogo de volta com a
  ida achada na base e final (= título). Força pelos últimos 20 jogos (70% xG + 30% gols), Poisson + Dixon-Coles, mando ±10%.
- Não verificável daqui: notas reais no PC depois do snapshot v14.

Rodada 25c (22/11/2026, 527 testes verdes) — `atualizar_tudo.ps1` deu "database is locked" em todas as etapas e parou no 11:
- Causa: outro processo DO LABORATÓRIO gravando ao mesmo tempo (processo de fundo que sobrou do app e/ou tarefa agendada).
- ✅ Script: cria `data/atualizacao_manual.lock`, encerra só os Python desta pasta, espera o banco livre
  (`python -m src.tools.esperar_banco`), roda as etapas num try/finally e agenda as tarefas automáticas NO FIM (passo 15).
  `sync_silencioso` e o processo de fundo (`worker.py`) saem do caminho enquanto o marcador existir.
- ✅ Banco: `DataHubDB._migrate_patiently` (espera e tenta de novo; com as tabelas já existentes, segue sem a migração leve);
  `busy_timeout` de 60 s e ajustes (PRAGMA) que não derrubam a conexão. Passo 11 (`src.scout.evaluation`) mostra andamento.

Rodada 26 (22/11/2026, 528 testes verdes) — velocidade, limpeza e notas desatualizadas:
- ✅ Notas: veterano não ganha mais bônus de valor (fator idade ×1,10 no máximo; pico de valor de 31+ vale metade), nota FotMob
  ajustada mais forte pela liga, desconto de idade (−0,08 por ano depois dos 31) e pequeno empurrão para jovem titular em liga
  forte (`overall.age_prior`); alvos novos (Messi/CR7/De Bruyne e meias 30+ para baixo; Doué, Güler, Yıldız, Cubarsí, Huijsen,
  Zaïre-Emery para cima). Potencial: sinal "minutos para a idade" mais forte e piso para titular ≤ 21 anos com 900+ min;
  `POTENTIAL_TARGETS` com Eduardo Pape, Arroyo, Felipe Morais, Jonathan Jesus, Otávio, Zé Lucas. Não verificável daqui.
- ✅ Identidade sem vídeo: estilo pelos números de cada jogo (PPDA aproximado, bolas longas, onde finaliza e deixa finalizar,
  toques na área, grandes chances cedidas) — o texto "não há tracking/vídeo" saiu.
- ✅ Velocidade: fotografia do Scout sem as estatísticas brutas de cada jogo (`snapshot.slim`; a antiga é enxugada 1 vez ao
  abrir) — carrega mais rápido e usa menos memória.
- ✅ `python -m src.tools.limpeza` (`--simular`, `--vacuum`, `--sem-computador`): caches do Python/testes, fotografias antigas,
  catálogos velhos, .tmp, cache de tela 14+ dias, backups além de 2, registros > 5 MB, WAL devolvido + `PRAGMA optimize`,
  marcas `fotmob_tried` > 30 dias, %TEMP% do usuário com 3+ dias e cache do pip. Nenhum dado do banco é apagado.
  Passo 3 do `atualizar_tudo.ps1`.
- Atributos e notas mudam sozinhos com os jogos novos (fotografia refeita a cada 6 h pelo processo de fundo e no passo 12).

Rodada 27 (22/11/2026, 532 testes verdes) — lista dos melhores, pré-jogo, base e script mais curto:
- ✅ Overall: a reputação virou ESCALA REAL (log do valor ajustado pela idade, padronizado por família com mediana/desvio
  robusto, `overall.rep_z`) e P/T entram em desvios (`_probit`) — no percentil o topo ficava espremido (€180 mi ≈ €25 mi ≈
  P99) e Watkins/Toney/Kimmich passavam Mbappé/Haaland. Grade de pesos com wR até 0,6. Fotografia v15.
- ✅ Nível das ligas: nomes em formato de endereço ("premier-league", "super-lig") não batiam com a tabela e caíam no 0,60
  (`evaluation._fold` troca hífen por espaço); "Saudi Pro League"/"Emirados — Pro League" caíam na liga belga (0,76) —
  agora 0,64/0,52; o nível do overall mistura valor dos elencos (50%) com a tabela (50%). "Barcelona SC" no Barcelona
  espanhol corrigido (`canonical_clubs`).
- ✅ Base: `potential.youth_floor` (convocado 3+ jogos por seleção de elite → potencial ≥ 80; outras 74; nota na base até
  +6; vale depois da calibração), sinal "seleção de base" com peso 1,6 e bônus de elite; `overall.youth_quality` (sem
  minutos de profissional → qualidade ESTIMADA pela base: Sub-17 52–68, Sub-20 56–74); painel "🏅 Seleção de base" na
  visão geral do jogador (`engine.youth_profile`: jogos, minutos, titular, nota, números totais e por 90); 2 competições
  novas (10621 Eliminatórias CONCACAF Sub-20, 10068 Premier League Sub-18). A FotMob NÃO tem amistosos Sub-17/Sub-20,
  Sul-Americano Sub-17 nem Copinha (conferido na lista oficial). Cadastro do Transfermarkt com clube ANTERIOR confirma
  pelo histórico (`times_hist`: Zé Lucas no Sport → valor de mercado). Cabeçalho do jogador com o clube atual do Scout.
- ✅ Pré-jogo: mandante × visitante no cartão (`hero(team_home=)`); quem não tem nota no Scout aparece com a nota recente
  da escalação marcada "*" (antes "—"); `find_player` aceita grafia do clube diferente e prefere a linha com nota;
  confrontos com os 30 últimos jogos de cada time (eram 15) e só do mesmo gênero; legenda 0–100.
- ✅ Identidade: técnico do time feminino fora (`coach_periods` com `comp_sql`); desenho ATACANDO/DEFENDENDO estimado pela
  escalação + posse/cruzamentos/PPDA para times sem lances (`lineup_phases`, marcado como estimativa).
- ✅ Mapa de finalizações: lado do ataque decidido pelos próprios chutes (mandante → direita).
- ✅ `atualizar_tudo.ps1` só roda o que venceu (`src/tools/passos.py`, data/atualizacao_passos.json): elencos/calendário
  de base/índices 1×/semana, estatísticas/Rankings/base 1×/dia, Scout 6 h, pip só quando o requirements.txt muda;
  `-Tudo` força. Detalhes de base com limite 20.000 (todos). A limpeza mantém a fotografia mais nova até a v15 existir.

Rodada 27b (22/11/2026, 535 testes verdes) — ajustes finos pedidos com listas (a lista mundial ficou "praticamente
perfeita" e não deve mudar):
- ✅ Notas: volante comparado na nota FotMob só com volantes (`T` em `MID_DM`); fundo da curva menos castigado
  (`REST_O` 44→75, topo/escada intactos); Série B 0,64 e Série C 0,52; empurrão para jovem TITULAR fora das ligas de
  elite (`age_prior` young2); alvos novos do Brasil (Romero 78, M. Pereira 81, Kaio Jorge 79, Morisco, J. Jesus, Giay,
  Vitor Roque, Danilo, Bontempo, Melk, Lorenzo, Mec, Kauã Prates) e potenciais (Zé Lucas/Pape 88…). Simulação: topo igual.
- ✅ Base contínua (`potential.youth_floor`): 60 + 12·seleção de elite + 1,8·jogos + nota na base + minutos de profissional
  + valor para a idade (55–93, sem faixas fixas). Wikidata testada como 2º portal de base: não registra convocações
  (Endrick, Estêvão vazios) — não usada. Estilo novo de centroavante "Atacante de ruptura".
- ✅ Liga com um nome só (`evaluation.canonical_league`: "campeonato-brasileiro-serie-a" = "Brasileirão Série A").
- ✅ Santos × Santos Laguna (e qualquer homônimo): `gender.comp_sql` tira as ligas NACIONAIS de outro país
  (`foreign_competitions`: país = maioria ≥ 60% dos jogos de liga; internacionais ficam) — vale nas 19 consultas por time.
  `comp_country`/`COUNTRY_KEYS` agora em `src/data_hub/gender.py`.
- ✅ Entrosamento na melhor escalação (`matchday.pair_chemistry/chemistry_refine`): duplas vizinhas no desenho, pontos
  por jogo juntos nos últimos 15 × média do time; troca só com qualidade parecida (até 0,8 de 'val'); o porquê cita.
- ✅ Assistente: pergunta que só identifica o jogo → recepção (placar, números principais, gols, sugestões —
  `src/intelligence/player_line.py`); "como jogou X"/"o que X fez" → parágrafo em linguagem de futebol (antes chaves
  cruas); "o que deveria ter feito de diferente" deixou de ser "fora do assunto".
- ✅ Rankings: uma linha por jogador (e competição), qualidade do Scout por nome único quando o clube difere.
- ✅ Escudos: ids da FotMob de ~390 clubes (`src/ui/crest_ids.json`, CDN de imagens da FotMob); `alt` vazio (o nome
  aparecia duplicado quando a imagem falhava — "Grêmio Grêmio").
- ✅ Scout: adicionar ao plano/descartar num fragmento (`_card_actions`) — o clique refaz só o cartão.
- Fotografia v16; passos do script `scout_v16`/`rankings_r27` (rodam na próxima vez).

Rodada 27c (23/11/2026, 536 testes verdes) — informações faltando, fundo da régua, idades, filtros:
- ✅ Cadastro × jogos com nome diferente entre fontes ("Kaiki" × "Kaiki Bruno", "Gleison Bremer" × "Bremer", "Khéphren
  Thuram-Ulien" × "Khéphren Thuram"): índice por palavra do nome, só junta com o CLUBE conferindo
  (`engine._club_like`: "Real Betis" = "Real Betis Balompié", "Zenit St/Sankt Petersburg"; Nacional ≠ Atlético Nacional,
  Santos ≠ Santos Laguna). Liga do clube homônimo de outro país trocada pela liga dos jogos (Mauro Coronel no Nacional
  do Paraguai aparecia na Liga Portugal).
- ✅ Script: passo 6b elencos da FotMob de TODAS as ligas (1×/semana; idade, país, valor, posição e quem saiu — Varane,
  Dele Alli no Como) e 6c Wikidata para idades (agora também quem jogou ≥ 90 min).
- ✅ Idade ESTIMADA pela categoria de base quando nenhuma fonte tem nascimento (`idade_max_base`: limite da categoria +
  anos desde o último jogo − 0,5; marcada em `idade_estimada`).
- ✅ Fundo da régua: quem jogou pouco é puxado para o nível da PRÓPRIA liga, não para a média geral; teto por minutos
  58/62/66/70/75/84/99 (0/90/300/600/900/1.350/1.800 min) — estaduais com 90 min apareciam com 70; estaduais nível 0,5.
  Alvos: Bontempo 78, Vitão 74/85, Gustavo Henrique 70/79, Kaiki 79, Mauro Coronel 72/84, João Alencar 82 (pot).
- ✅ "↺ Redefinir critérios" na Busca manual do Scout, nas listas da IA e nos Rankings.
- ✅ Treino da IA: rótulo automático novo — pergunta que cita jogador marca os fatos dele como certos e os de outros como
  errados (`trainer._cited_players`).
- Fotografia v17; passos `scout_v17`/`rankings_r27c`.

Rodada 27d (23/11/2026, 538 testes verdes) — abertura, sugestões do Scout, potencial do topo:
- ✅ Abertura: a tela de carregamento espera só o ESSENCIAL (base + Scout) e no máximo 25 s; times/jogos recentes
  seguem em segundo plano (`loading.splash_gate`) — antes ficou 6 min em "Times que você abriu por último".
- ✅ Verba do clube (`engine.buyer_financial_profile`): 85% da maior compra dos 5 anos ou P80 das compras (não mais a
  mediana — Cruzeiro aparecia com 4,2 mi), conferida pelo valor do XI; campo "Verba para a janela" editável no Scout.
- ✅ Sugestões por perfil (`scout._profile_groups`): 🌱 3 jovens promessas (≤ 21, potencial > titular +2, até 60% da verba),
  📈 3 para investir (22–26, ≥ titular −3, potencial > titular +2), ⭐ 3 para chegar e jogar (≥ titular +1, ≤ 31, até
  120% da verba); quem é pior que o titular e não é promessa não entra (era o Martegani 65 para o lugar do M. Pereira 79).
- ✅ Busca manual: posição parecida entra junto (lateral esquerdo traz ala esquerdo…) com coluna "Observação".
- ✅ Elenco do Scout: potencial/valor/idade do universo para quem é do PRÓPRIO clube (Otávio com valor de homônimo e sem
  potencial); sem linha no universo → `find_player` pelo clube → potencial ESTIMADO pela idade e nota (marcado).
- ✅ Potencial do topo pela colocação (`overall.top_potential_ladder`: 1º 95, 2º 93,5, 5º 92, 10º 91, 25º 90, 60º 89) —
  só um jogador chega a 95. Fotografia v18; passo `scout_v18`.

Rodada 27e (23/11/2026, 548 testes verdes) — Assistente, notas do Brasil, potencial, abas do jogador:
- ✅ Assistente: o chat TRAVA no jogo aberto (`match_locator.should_switch`): só troca com os dois times + "x/vs/contra",
  placar ou ano, um time + "último jogo/ontem/ano", ou "trocar de jogo" (antes "no último minuto o Atlético…" levava a
  outro jogo do Atlético); interruptor 🔒 e botão "🔄 Trocar de jogo" em Opções.
- ✅ Motor de INTERPRETAÇÃO (`src/intelligence/lab_ai/reasoning.py`, roda antes do roteador): posse × controle,
  qualidade das finalizações (xG por chute), no gol × total (xGOT, goleiro), dentro × fora da área, bloqueadas, grandes
  chances, eficiência (gols × xG + simulação das chances), passes (campo de ataque × próprio), bolas longas, cruzamentos,
  escanteios, dribles, faltas (hipóteses ordenadas pela evidência + "critério do árbitro: não medível"), desarmes ×
  interceptações (por posse do rival), aéreo, formações (teoria do desenho conferida pelos corredores; desenhos da
  pergunta ≠ do jogo), substituições (associação, não causa), quem mereceu, sem olhar o placar, contradições,
  correlação × causa, erros de interpretação, dados ausentes, risco, estado do jogo (expulsão, tempo à frente). Resposta
  direta → números → leitura → limite; "qual jogador…" continua no ranking por jogador. "None'" na linha do tempo corrigido.
- ✅ Treino da IA: `trainer.suggest_next` — a sugestão do PRÓXIMO treino muda a cada treino (segue a direção que melhorou,
  volta na que piorou, aplica o diagnóstico da curva, nunca repete combinação); usada no guiado, na IA única e no painel.
- ✅ Notas: Brasil Série A +1 (65) a +3 (80+), Série B +1 a +2, nunca acima de 84 e nada muda acima de 84
  (`overall.brazil_bump` — topo mundial intacto); potencial SEMPRE inteiro; ordem do topo do potencial pesa o overall de
  hoje (Yamal 1º = 95); seleção PRINCIPAL (`engine.senior_caps/merge_senior`, `potential.senior_floor`: convocado ≤ 23
  anos de seleção de elite ≥ 80 + 1,5/jogo); cadastro × jogos tenta o nome mais longo do MESMO clube quando o nome exato
  é outra pessoa (Transfermarkt "Otávio" × FotMob "Otavio Costa", goleiro do Cruzeiro).
- ✅ Contratação (`attributes.contract_score`): ganho sobre o titular da posição (igual = 66), potencial do jovem, encaixe
  ±6, fora da realidade −12 — antes era o índice de encaixe (30–50 → "Não recomendado").
- ✅ Página do jogador: cartão com a MESMA qualidade/potencial/posição do Scout; abas "🗓️ Jogos" e "📊 Scout por 90"
  funcionam para todos (números FotMob/ESPN quando não há lances); abas montam só quando abertas.
- ✅ "Onde ganhar o jogo": uma dimensão por dupla atacante × defensor (a repetida perde 20%) e lista em rodízio (uma de
  cada tipo primeiro) — acabou o "tudo drible".
- ✅ Velocidade: abas do pré-jogo (8) e da aba Jogadores da partida só montam a aberta.
- ✅ Estaduais/Série D/Copa do Nordeste nos elencos FotMob (`REGIONS["estaduais"]`, passo 6 `elencos_r27e`).
- Fotografia do Scout v19 (passo `scout_v19`). Não verificável daqui: notas reais no PC depois da v19.

Rodada 27f (24/11/2026, 551 testes verdes) — "nenhuma aba abre em menos de 5 minutos":
- Causa achada e reproduzida: cada `DataHubDB()` refazia a MIGRAÇÃO (esquema + gravações) — e o app cria vários (filtro
  de país em toda consulta por time, Assistente, Scout). Com outro processo gravando (processo de fundo, atualização,
  tarefa agendada) cada abertura esperava até 60 s × 4 + pausas: 198 s medidos numa base simulada de 300 mil jogos.
- ✅ `db.py`: migração UMA vez por processo e arquivo (`_MIGRATED`, chave com a versão do esquema); banco já pronto e
  ocupado → espera no máximo 3 s e segue (`migrate(quick=True)`). Mesmo cenário: 198 s → 3 s; reabrir = 0,0001 s.
- ✅ Scout: `snapshot.load` sem a fotografia nova usa a ANTERIOR como está (marcada parcial) — antes recalculava as notas
  do mercado inteiro dentro da tela; a aba Scout relia a fotografia do disco a cada clique (`S.load()` só para saber
  se era a 1ª vez). O processo de fundo monta a nova com a tela parada.
- ✅ Processo de fundo: sincronização de 3 h/24 h espera a tela parada (até 30 min); fotografia do Scout idem quando
  já há uma anterior. Na tela: pré-aquecimento e times da busca cedem a vez à página aberta (`src/ui/busy.py`).
- ✅ `python -m src.tools.diagnostico_lentidao`: mede abrir banco, catálogo, buscas, time, Scout, WAL, índices, se há
  outro processo gravando e as telas mais lentas do uso; relatório em data/diagnostico_lentidao.txt.
- Base simulada (300 mil jogos), telas pelo Streamlit: busca 0,3–0,7 s (1ª 5,9 s, leitura do catálogo), time 2,6 s,
  jogador/Scout/Rankings/Escalação < 0,5 s.

Rodada 27g (24/11/2026, 552 testes verdes) — diagnóstico real do PC (banco 19 GB, 66.851 jogadores no Scout):
- O diagnóstico mostrou banco livre e abertura 0,1 s, mas piores casos de 306 s (Escalação `_squad`), 225 s (jogador),
  96 s (`_matchday`), busca "real madrid" 4,8 s e catálogo frio 10,8 s.
- ✅ Causa da Escalação: a tela BAIXAVA na hora 12 jogos da FotMob (pausa entre pedidos + tentativas) quando faltavam
  escalações recentes, e o elenco FotMob/escalação oficial ESPN também eram pedidos no clique. Agora tudo isso vai para
  `src/ui/bg_fetch.py` (thread, 1 download por chave a cada 30 min/6 h); a tela usa o que já está na base e avisa
  "📥 baixando em segundo plano". Base simulada: `_matchday` 11 s → 0,9 s. Scripts/CLI continuam baixando na hora.
- ✅ Busca com dois times ("real madrid"): `_split_two_teams` usa `fast_scores` (descarta cedo) e os nomes de time vêm
  do catálogo em memória, uma vez por versão (antes UNION nas 300 mil partidas a cada busca): ~4,4 s → 0,44 s com 30 mil nomes.
- Catálogo frio (10,8 s) acontece uma vez por abertura do app (na tela de carregamento); a cópia em parquet é gravada
  depois da 1ª leitura completa.

Rodada 27h (24/11/2026, 555 testes verdes) — Scout do Cruzeiro (prints do usuário):
- ✅ Sugestões por perfil vazias ("ninguém atende" em 🌱/📈/⭐): procuravam só entre os ~5 nomes da IA. Agora usam TODO o
  mercado nas posições pedidas (filtros aplicados, sem o próprio clube e os descartados), regras um pouco mais largas
  (promessa: potencial ≥ titular, até 80% da verba; investir: ≥ titular −5; pronto: até 150% da verba) e, faltando
  nomes, completa com os mais próximos do perfil marcados "≈" (`scout._profile_groups(pool=)`).
- ✅ Otávio: o MESMO atleta tinha 2 linhas no mercado do Cruzeiro ("Otávio" do cadastro sem minutos × "Otavio Costa" dos
  jogos, potencial 86) e o elenco pegava a errada. `engine.merge_club_aliases`: mesmo clube + mesma família + um nome
  contido no outro + idade ±1 + UMA linha sem minutos + só um candidato com jogos → junta (valor e potencial maiores
  ficam; apelido em `apelidos_core`, usado no elenco). Aplicado ao abrir a fotografia e ao montá-la.
- ✅ Goleiros: desconto de idade próprio (começa aos 35, metade, no máximo −0,2 — Rafael, Walter, Everson, Cássio, Fábio
  levavam o de linha, −0,48) e goleiro titular (1.800+ min) da Série A/B ganha +2 no ajuste do Brasil (teto 84).
- Fotografia v20 (passo `scout_v20`); a v19 é usada até a nova ficar pronta (processo de fundo com a tela parada).

Rodada 27i (24/11/2026, 558 testes verdes):
- ✅ Erros do Scout: `'float' object has no attribute 'get'` (cartão) e "DataFrame constructor not properly called"
  (dossiê) — linhas vindas do mercado inteiro têm NaN em realismo/compatibilidade/histórico (`scout._d`, `unpack`).
- ✅ Otávio: as DUAS linhas tinham jogos (ESPN "Otávio" 3.150 min × FotMob "Otavio Costa" 3.465 min).
  `merge_club_aliases` junta também quando os jogos coincidem (≥ 60% das datas) e é goleiro ou só uma linha tem id da
  FotMob; nome com dois candidatos continua separado. Vale para todo o mercado.
- ✅ Goleiro veterano titular (33+, 75%+ dos minutos): reputação (valor de mercado) pesa 40% (Fábio € 75 mil aos 46).
  Titular sem valor de mercado: reputação ESTIMADA pela mediana dos titulares do clube −0,25 (`_R_estimada`; Pedrinho,
  Wendel, Nino no Zenit).
- ✅ Joias U23 com o MESMO potencial do app (antes o teto antigo) e 60 nomes.
- ✅ Assistente: raciocínios novos `historia` (gol a gol, chutes/xG/pressão entre os gols, gols seguidos, virada,
  expulsão, trocas, corredores do 2º tempo) e `conselho` (dicas ao treinador pelos números: posse cedida, chutes
  cedidos, escanteios, faltas/amarelos, gestão da vantagem, posse sem profundidade, chute de longe, pressão no
  chutador, aéreo); grafia aproximada do time ("villareal"); "por que virou" passa pelo raciocínio mesmo quando o
  analista clássico achava que era pergunta de gols.
- ✅ `docs/DOCUMENTACAO_TECNICA.md` — documentação técnica completa (resumo, stack, arquitetura, funções, lacunas).
- Fotografia v21 (`scout_v21`); elencos de todas as ligas de novo no script (`elencos_todas_r27i`).

Rodada 27j (24/11/2026, 573 testes verdes) — sobre os commits do Codex no mesmo branch (77d7e88 votos do Scout;
c2a4058 identidade/overall/chat: campinho com o overall do Scout sem desconto de encaixe, apelidos no índice e no
`quality_map`, `merge_verified_player_duplicates` por id/nascimento):
- ✅ Sugestões por perfil vindas do mercado inteiro agora com viabilidade e compatibilidade calculadas (`_enrich` →
  `transfer_realism`/`tactical_compatibility`) e estrela fora do patamar fora (Bowen, Kim Min-jae no Cruzeiro);
  posição preenchida (acabou o "nan").
- ✅ Mesmo atleta em duas fontes, até depois de transferência (`engine.merge_cross_source_duplicates`: linha sem id da
  FotMob × uma única linha com id, nome contido, mesma família, idade/país compatíveis e ≥ 50% dos MESMOS jogos — data
  ±1 dia pelo mesmo clube): Kaiki (Cruzeiro, ESPN) → Kaiki Bruno (Como, FotMob), Arthur. Dois candidatos = separado.
- ✅ Otávio: datas das fontes com ±1 dia (fuso) e goleiro do mesmo clube com a mesma idade e nome contido = mesma pessoa.
- ✅ Identidade aplicada UMA vez: a fotografia unificada volta ao disco (`snapshot.IDENTITY_VERSION`); junção entre
  fontes em 1,2 s para 67 mil jogadores (dicionários + datas sem pandas; antes 47 s).
- ✅ Assistente: "<sub>em 90 min</sub>" aparecia cru no ranking — agora "(em 90 min)".

Rodada 27k (28/11/2026, 610 testes verdes) — sobre os ~70 commits do Codex no branch (identidade, goleiros, índice):
- ✅ `KeyError: 'meta'` no Analista IA: Assistente e Analista guardam a conversa na mesma chave — leitura tolerante.
- ✅ Duplicados por grafia do clube (Tiaguinho no "Grêmio" e no "Grêmio Foot-Ball Porto Alegrense", Raykkonen
  Internacional × Sport Club Internacional): nomes oficiais BR/AR/UY/EC/PE/CL em `ids.ALIASES` (CRB ≠ seleção Brasil;
  Botafogo-SP ≠ Botafogo); `merge_club_aliases` junta o MESMO nome no MESMO clube e família com idade compatível,
  salvo dois ids da FotMob diferentes (homônimos reais ficam). `canonical_clubs` roda antes na abertura da fotografia.
- ✅ Liga do clube (`engine.fix_club_leagues`): copa/torneio internacional/base nunca é a liga (Botafogo/Boca na
  "Sul-Americana", Antony na "Champions"); vale a liga nacional da maioria do elenco; "Premier Liga" ganha o país
  (Shakhtar estava na Rússia; o mapeamento fixo saiu de `LEAGUE_NAMES`).
- ✅ Notas: goleiro veterano volta a ter 45% de reputação (com 10%, Batz € 350 mil = 85); sinal do motor de goleiro
  encolhido pelo nível da liga (peso mínimo 70% do P antigo); goleiro do Brasil só metade do ajuste e sem o +2;
  `anchor_to_references`: quem está na lista de referência e é achado sem ambiguidade (2+ palavras ou nome único com
  minutos) = 40% números + 60% referência, tetos viram limite, marcado na explicação. Alvos novos (Courtois 90, Raya 86,
  Batz 71, Bowen 81, Toney 79, Undav 79, Messi 84, Neymar 79, Paquetá 80, Rossi 79, Almada 82, Paredes 82, goleiros da
  Série A/B…). Piso do potencial (titular jovem) não some mais na calibração do crescimento (Melk 52/65).
  Fotografia v23 (passo `scout_v23`); a v22 é migrada (só OVR) até a nova ficar pronta.
- ✅ Campinho: `find_player` com duas linhas do mesmo atleta (uma só do cadastro) usa a que tem minutos e nota
  (Fred 40*/Everson 49* no Atlético-MG).
- ✅ Clique no nome abre o perfil: elenco FotMob e Transfermarkt do clube, elenco e busca manual do Scout, Rankings
  (`clickable_table(..., age_col=)`).
- ✅ Rede de perigo: o "64 partidas" é o protocolo FIXO de comparação (Copa 2022, única com 360); o painel explica e
  mostra as partidas do modelo em uso + comando para treinar com mais (`--partidas-novas 3000`).
- ✅ Velocidade: índice de jogadores era refeito quase sempre (processo de fundo salvava sem versão; busca e perfil
  usavam versões diferentes) — índice com < 26 h vale e o novo é montado em segundo plano. Base simulada (300 mil
  jogos), telas com o app já aberto: time 0,5 s, jogador/Scout/Rankings/Escalação < 3 s na 1ª, < 0,5 s depois.
- ✅ Disco (`src.tools.limpeza`): `--relatorio` (maiores arquivos/pastas e tabelas do banco), `--apagar-copias`
  (cópias redundantes do banco — snapshot/deploy — só se o principal abrir com ≥ os mesmos jogos; pede SIM; nunca o
  principal nem o .gz), `--respostas-velhas` (respostas ESPN/FotMob de 45+ dias já gravadas no banco).
- Hospedagem (branch `deploy/til-novo-site-2026`, não alterado): Streamlit Community Cloud não comporta baixar 4,5 GB
  e descompactar 18 GB (memória/disco do plano grátis) — por isso 404/502/"Oh no". Caminho viável grátis: publicar o
  NÚCLEO reduzido (`python -m src.tools.publicar_nucleo`) no dataset do HF e apontar `TIL_NUCLEO_URL`.

Rodada 27l (28/11/2026, 614 testes verdes) — "impossível de mexer de tão lento" (medido com volume do PC: mercado
sintético de 67 mil jogadores × 202 colunas e base de 300 mil jogos):
- ✅ Causa grande: `snapshot.find_player` → `_club_scoped_rows` normalizava o clube dos 67 mil jogadores a CADA atleta
  procurado (1,2 s por jogador; elenco de 30 = 35 s; repetido no campinho, rival, elenco do Scout). Agora o núcleo do
  clube de cada linha é calculado 1× por fotografia (`_index()["club_core"]`), a decisão é por nome de clube distinto
  e o resultado fica memorizado por clube. `team_core`/`player_core`/`norm` memorizados (lru_cache). Mesmos resultados
  em 900 buscas (antes × depois). Elenco da Escalação 17,9 s → 2,1 s; Scout com clube 19,6 s → 5,6 s (1ª vez; depois
  cache); campinho 12 jogadores 0,3 s.
- ✅ Conexões do banco compartilhadas entre cliques (`db._POOL`, até 6; o Streamlit cria uma thread por clique e a
  conexão "por thread" morria com o cache de 64 MB de páginas); aninhado continua na mesma conexão.
- ✅ Consultas ≥ 0,5 s gravadas em data/perf.jsonl (tipo "sql", `_TimedConnection`); `diagnostico_lentidao` mostra telas,
  partes das telas e consultas mais lentas, memória livre, tipo de disco (HD/SSD) e o que o processo de fundo faz.
- ✅ Índice de jogadores da busca nunca é remontado DENTRO do app se já existe (lia lances e números por jogador
  inteiros); o processo de fundo refaz 1×/dia com a tela parada (o app só refaz se tiver 7+ dias).
- ✅ Página do jogador: cache pela versão do CLUBE (`players_search._pv`), não pela versão geral que mudava a cada ~10 min.
- ✅ Índice `idx_matches_synced` (atualização do catálogo varria todos os jogos; passo 4 do script `indices_r27l`).
- ✅ `use_container_width` → `width` (139 chamadas; os avisos enchiam o terminal a cada tela).

Rodada 27m (29/11/2026, 620 testes verdes) — diagnóstico do PC, Otávio, fontes táticas, IA generativa:
- ✅ Lentidão (diagnóstico real): a consulta de 199 s era a MONTAGEM do mercado do Scout dentro do clique (sem
  fotografia legível) — agora a tela usa a anterior ou monta em segundo plano; a migração de versão da fotografia
  também não roda mais na tela (`snapshot._in_ui`). `team_version` com duas buscas por índice (2,2 s → 0,001 s).
  Diagnóstico mostra só os últimos 2 dias.
- ✅ Notas (Otávio 58 com 3.555 min, 7,19, convocado): reputação (valor de mercado) dominava. `overall.zscore`:
  NÚMEROS CONTRA FAMA — quem joga muito e tem números acima do que o valor indica, a reputação perde peso na proporção
  da diferença (só para cima); `components`: convocado para a seleção principal nos últimos 18 meses tem reputação
  mínima (elite 0,8 desvio). Simulação (15 mil jogadores): top 100 igual, 187 sobem (até +14), goleiro no perfil do
  Otávio 60 → 74. Fotografia v24 (`scout_v24`). Não verificável daqui: a nota real do Otávio no PC.
- ✅ Aba Jogos do jogador: mesma partida de duas fontes = uma linha (`players_search.dedupe_same_match`: times
  normalizados + placar + data ±1 dia); "Jogos (em campo)" conta só quem jogou.
- Fontes táticas (Instagram prancheta.ec, ge Painel Tático, TacticUp, Categoria, Catapult, Futebol Interativo): NÃO
  foi possível ler daqui (bloqueio de rede da ferramenta). Nada foi copiado; a base tática foi escrita por nós.
- ✅ Base tática estrutural (`src/intelligence/lab_ai/tactical_kb.py`): 19 desenhos; achados por momento do jogo
  (saída com sobra/pressão encaixada, superioridade no meio, entrelinhas da dupla de volantes, lados do volante único,
  costas dos alas, ala 2×1, desenho estreito, dupla prende a zaga, atacante isolado contra 3, bloco de 5, transições
  com alas altos/volante único, espelho) com porquê, como explorar, como se proteger e o que conferir nos números.
  No Assistente (pergunta de formação/esquema/defeito/"como explorar o 3-5-2") e no pré-jogo ("♟️ Desenho contra
  desenho").
- ✅ IA generativa própria: `lab_ai/lm.py` — modelo de linguagem de trigramas com Kneser-Ney interpolado, do zero;
  corpus tático escrito por nós (`corpus_tatico.txt`) + respostas com 👍 (answers.jsonl × feedback); números viram
  `<num>`; treino 80/20 sem vazamento, grade do desconto D, curva de aprendizado, promoção só se a perplexidade de
  validação cair; geração palavra a palavra. `lab_ai/voice.py` — a mesma resposta em várias redações (cabeçalhos,
  conectores), escolhida pelo modelo com temperatura e penalidade de repetição; nunca muda número. Leitura de cenário
  (`reasoning.scenario`/tema "cenario": venceu sendo melhor nas chances ou não, posse, tempo na frente, expulsão,
  ponto estrutural do desenho) abre as respostas com vários temas. Painel ✍️ nos Bastidores (treino guiado) e etapa
  no "Treinar tudo".

Rodada 27n (30/11/2026, testes verdes — ver contagem no commit) — Assistente que entende a pergunta, Bastidores, Otávio/Kaiki:
- ✅ `lab_ai/intent.py`: classificador de INTENÇÃO feito do zero (Naive Bayes multinomial com palavras, pares e pedaços de
  4 letras — tolera "esztudiantes", "diverente"); 17 intenções, ~170 exemplos próprios + os que o usuário ensina
  (data/learning/intent_examples.jsonl, botão "🧭 Entendi como… / Ensinar a IA" embaixo de cada resposta); prova
  estratificada 20%, grade de α, matriz de confusão, pistas por intenção, promoção só se não piorar.
- ✅ `lab_ai/brain.py` (roda ANTES do restante do Assistente, confiança ≥ 55%): gols com minuto/assistência/situação/xG,
  "como jogou X" (ou "não encontrei X" + nomes parecidos / ficou no banco), melhor/pior em campo, o que o time errou,
  onde marcava pior (mapa de chutes, corredores, driblados; sem mapa diz o que não dá), como explorar, técnico (nome do
  técnico → time pela escalação; "o que fez de diferente" compara desenho e XI com os 10 jogos anteriores da base),
  troca que faltou (nota + momentum + trocas restantes), intervalo (1º tempo × 2º), plano para criar mais no próximo
  jogo, por que venceu, veredito/"detalhe isso"/"e o outro time?" pela memória da conversa (`brain_mem`). Sem os números
  da pergunta → cenário + veredito, nunca a tabela genérica. Dicas duplicadas do `r_advice` removidas.
- ✅ Bastidores em 3 partes: 📚 A matéria aplicada · 🎓 Treinar a IA (🧠 Treinar tudo, 🧭 Entender a pergunta, 💬 Respostas
  guiado, ✍️ Redação, 🎯 Rede de perigo) · ℹ️ Sistema (velocidade, perguntas sem alvo, atividade, contas — no canto).
- ✅ "Treinar tudo" em segundo plano (`lab_brain.start_background`, data/learning/train_all_status.json, andamento a cada 2 s);
  etapas pesadas (rede de perigo, réguas) só marcando a caixa; índice de busca saiu do treino (processo de fundo refaz).
- ✅ Velocidade: consultas lentas só são registradas quando a TELA espera (scripts de atualização não entram); cada medição
  leva a versão do app (`perf.app_version`) e o painel/diagnóstico mostram só a versão atual.
- ✅ Notas/identidade: referências por "Nome|Clube" (Otávio|Cruzeiro 71, Kaiki|Como 77); goleiro jovem titular (≤ 23, 1.800+
  min) com o ajuste do Brasil inteiro; junção entre fontes com vários candidatos decide pelos jogos em comum (Kaiki do
  Cruzeiro/ESPN = Kaiki Bruno do Como). Rankings: idade e nacionalidade completadas pelo Scout, idade até 50, busca num
  formulário (nome, posição, função, idade, minutos, "só times da temporada atual" — Fortaleza fora da Série A atual).
  Comparar: rótulo com o clube ATUAL (Fred ≠ "Fenerbahce"). Visão geral do jogador com atributos POR POSIÇÃO (goleiro:
  reflexos, saídas, jogo com os pés, reposição, segurança). Fotografia v25 (`scout_v25`), identidade `r27n`.
- Lorenzo (Cuiabá) não some por ser Série B: a lista "chegar e jogar" exige ser melhor que o titular, e a nota dele no
  modelo (≈ 65, alvo da rodada 27b) está abaixo; `python -m src.tools.onde_esta "Lorenzo"` mostra os números.
- Sites táticos (Instagram prancheta.ec etc.) continuam inacessíveis daqui — conteúdo colado pelo usuário pode virar exemplos.

Rodada 27o (30/11/2026, 631 testes verdes) — IA que entende de verdade + controle total do treino + correções da lista:
- ✅ Entender a pergunta: `lab_ai/intent_data.py` (gramática própria → ~4.500 perguntas com erros de digitação; nomes do
  jogo viram marcadores xtimex/xjogadorx/xtecnicox; `REAL_TEST` = 46 perguntas reais do usuário NUNCA usadas no treino)
  + `lab_ai/intent_nn.py` (rede neural do zero em NumPy: camadas/neurônios, ReLU/tanh/sigmoide, dropout, He/Xavier,
  SGD/Momentum/Adam, η + decaimento, lote, épocas, paciência, L2, suavização de rótulos, pesos por classe, dimensão do
  hashing, pistas; curvas por época, matriz de confusão, acerto por intenção; `diagnose`/`suggest_next` sugerem o próximo
  experimento com o porquê; `genetic_search` = AG nos hiperparâmetros com população, gerações, torneio, cruzamento,
  MUTAÇÃO e elitismo; treino em thread com status). Em uso fica quem acerta mais a prova real (rede 98% × Naive Bayes
  93% na base de dev; antes 66%). 23 intenções (novas: resultado/pênaltis, anular jogador, o que o jogador poderia ter
  feito melhor, por que fez os gols, comparar dois jogadores, ajuste tático por período). Bastidores › Treinar a IA ›
  "🧭 Entender a pergunta (rede neural)" com 7 abas (Testar, Treinar com controle total, Resultado, AG, Histórico,
  Ensinar, Como funciona); etapa no "Treinar tudo". Status com nova tentativa no Windows (PermissionError do .tmp).
- ✅ Cérebro com LANCES: jogadores e nota do laboratório pelos lances (`ensure_players`, `match_ratings`) — "o Messi jogou
  bem?" não dá mais "não encontrei"; disputa de pênaltis fora das finalizações (a França aparecia com 24 chutes e xG 5,9)
  e lida como resultado (Argentina 4 x 2 nos pênaltis, campeã); gol de pênalti identificado; o chute do gol casa pelo
  jogador e minuto (80' do Mbappé não é mais o pênalti do 79'); "maior defeito" conta pênaltis cometidos e vantagem
  perdida; defesa pelos corredores dos chutes e dribles sofridos; padrões de jogada traduzidos.
- ✅ Kaiki: a junção entre fontes olhava só os últimos 15 jogos (todos do Como × todos do Cruzeiro, nunca em comum) — agora
  vale o histórico de clubes da linha com id sem choque de datas (`merge_cross_source_duplicates`). Otávio: referência
  "Nome|Clube" pesa 90% (antes 60% → 65). Alvos: Douglas Luiz 79, Foden 85, Rabiot 81, Curtis Jones 78, Raphinha 91,
  Gabriel|Arsenal 88. Fotografia v26 (`scout_v26`), identidade `r27o`.
- ✅ Jogador › Jogos: jogos pela SELEÇÃO do país dele e jogos só com estatísticas (FotMob/ESPN) também aparecem.
- Pendente: tela Escalação ainda com pior caso de 48 s no PC (`squad._squad`); medir de novo após esta versão.

Rodada 27o-b (30/11/2026, 637 testes verdes) — duplicados, sem idade, notas do Cruzeiro, erros da Escalação, plano em texto:
- ✅ Identidade: `engine.merge_identity_gaps` (+ `name_match`: Joe/Joseph, Dan/Daniel, N'Dicka/Ndicka, ordem trocada) — linha
  com id da FotMob sem idade/valor recebe o cadastro do MESMO clube escrito de outro jeito; nome idêntico RARO em outro
  clube com jogos em sequência = transferência (Kaiki Cruzeiro → Como). A junção entre fontes também olha a linha do clube
  antigo com 0 min no ano (era por isso que o Kaiki continuava duplicado). Comparação do elenco no dossiê sem o próprio
  atleta repetido ("Otávio" × "Otávio Costa").
- ✅ Notas: referência "Nome|Clube" acha o atleta pelo nome contido e pega a linha que JOGA (o alvo do Otávio caía na linha
  errada); Otávio|Cruzeiro 73, Jonathan Jesus 79, Lautaro 87.
- ✅ Liga da TEMPORADA ATUAL pelos jogos dos atletas pelo próprio clube (`engine.current_season_leagues`, ≥ 5 jogos nos
  300 dias antes do último) — Ceará/Fortaleza na Série B em 2026 (o cadastro do Transfermarkt dizia Série A).
- ✅ Campinho: `find_player` acha nome com outra grafia no clube (`name_match`), ordem trocada no mercado inteiro (Lee Kang-In ×
  Kang-In Lee) e apelidos fixos (`CLUB_NAME_ALIASES`: Magalhães = o Gabriel do Arsenal).
- ✅ Escalação: "can only concatenate list" (o porquê do XI é lista e o texto de entrosamento era somado como texto) e
  "'float' has no attribute 'lower'" (posição vazia — `matchday._rpt`, score_probs, vuln_view) corrigidos; erro na tela agora
  mostra arquivo:linha e grava o rastro em data/erros_tela.log (`components.error_state`).
- ✅ Velocidade: lista de jogadoras (`gender.women_only_players`) com CROSS JOIN (o SQLite varria match_lineups: 26 s) e
  guardada em disco 24 h (data/processed/jogadoras.json).
- ✅ Assistente: "quem errou mais passes?" → ranking POR JOGADOR com precisão (goleiro fora); intenção nova `erros_chance`
  (perda de bola → chute do rival em até 15 s, pelos lances); gol de pênalti nomeado na história do jogo.
- ✅ Pré-jogo: "📝 Plano de jogo — leitura do cenário e o que fazer" (`src/squad/game_plan.py`): cenário, por onde atacar,
  quem, como receber (pé preferido: pé invertido corta para dentro, pé natural vai à linha de fundo), quem apoia, plano B,
  o que proteger, o momento e "3 ordens para o vestiário". Diagnóstico do rival com "Como neutralizar/Como explorar",
  "em X de Y jogos" e sem o zero que é falta de dado como exemplo.
- Fotografia v27 (`scout_v27`), identidade `r27o2`. Pendente: Scout `_rank_candidates` (até 37 s na 1ª vez) e `_squad`
  (pior 81 s) — medir no PC depois desta versão.

Rodada 27p (30/11/2026, 643 testes verdes) — auditoria do ChatGPT (20 itens) + lista do usuário + IA generativa neural:
- ✅ Auditoria: f-string que quebrava no Python 3.11 (`game_plan.py`); fotografia parcial é refeita pelo processo de fundo;
  preparação da base só depois do login; verificador marca "conferido/motor/falhou" (legenda 🔒/📐/⚠️ em cada resposta;
  a redação só entra com os MESMOS números); PPDA sem pressão = None (não 0); xG sem dado = None; "últimos N minutos"
  correto (e prorrogação); partida irmã só com placar igual e candidato único (era a contaminação Real Sociedad × Real
  Madrid com jogadores do Atlético — `python -m src.tools.conferir_jogo "A x B" [--corrigir]` limpa com backup);
  gravação parcial de estatísticas não apaga escalações; avaliação sem duplicar a mesma partida e por 90 por cobertura
  da métrica; conta Google nova fica "pendente" quando há convite; sessão revogada sai em até 2 min; buscador por sessão;
  valor do elenco com cobertura; Escalação avisa quando os vínculos não foram conferidos.
- ✅ Busca "kaiki" mostra o clube atual do Scout (Como); prós/contras sem "explosão" (sprints só em algumas ligas) e sem
  "pé esquerdo" como defeito; Comparar goleiro × goleiro com defesas, gols evitados, saídas e jogo com os pés (`GK_GROUPS`);
  Clube × clube: melhor 11 de cada time frente a frente pelo OVR ou pelo POTENCIAL (algoritmo húngaro, 4 desenhos,
  fora da posição perde até 8) + maior potencial por posição (`src/scout/club_xi.py`).
- ✅ Scout: 👍/👎 valem só para o clube em que foram dados (`player_votes(db, club)`); titular de clube muito maior não
  "desce de patamar" (Rodri → Crystal Palace, titular do Ajax → Série B: "Fora da realidade do clube").
- ✅ Notas: jogos de seleção de base ligados SÓ PELO NOME não dão mais idade a quem tem carreira longa (o Vitor Hugo
  veterano aparecia com 18 anos); potencial nunca abaixo do OVR (também nas fotografias antigas);
  `python -m src.tools.por_que_nota "Nome" [--clube X]` mostra cada pedaço da nota, idade e de onde veio, avisos.
  Fotografia v28 (`scout_v28`). Huguinho: conferir no PC com `por_que_nota` (não verificável daqui).
- ✅ Navegação: a tela fica no endereço (`nav.sync_url`, ?v=jogo&match_id=…) — F5 reabre a mesma tela e o "voltar" do
  navegador volta. Celular: CSS para telas ≤ 760 px (margens, colunas em 2/1, abas roláveis, tabelas com rolagem, botões
  maiores). Tabelas: colunas de texto com largura pelo conteúdo (nada cortado).
- ✅ IA GENERATIVA NEURAL (`src/intelligence/lab_ai/neural_lm.py`): rede neural de linguagem (Bengio 2003) do zero em
  NumPy — embeddings de palavra + embedding do TEMA, camada tanh, softmax; Adam, L2, dropout, lotes, decaimento, parada
  antecipada pela perplexidade de validação; gradientes conferidos numericamente; geração com temperatura/top-k/top-p/
  penalidade de repetição e reranqueamento (8 candidatas); números e nomes proibidos na escrita. Corpus: corpus tático
  (ampliado para 217 linhas) + 👍 + frases de análise do próprio código (sem docstrings). Na base de dev: perplexidade
  neural 42,7 × Kneser-Ney 55,9 no mesmo corte → o redator passa a usar a rede (`best_scorer`). Bastidores › Treinar a IA ›
  Redação: aba "Rede neural que escreve" com controle total (15 parâmetros com (i), sugestão do próximo treino, curva por
  época, histórico, gerar por tema), treino em segundo plano; etapa no "Treinar tudo"; no Assistente, "✍️ Texto livre
  escrito pela IA generativa" (marcado como não conferido).
- ✅ Velocidade: consulta do Comparar sem `LIKE` (varria milhões de linhas: 23–39 s) — grafias parecidas achadas em
  memória e índice por nome forçado (`INDEXED BY idx_pstats_player`, com plano B); jogos do jogador idem.
- Respostas (sem código): iPhone 8 Plus para no iOS 16 — o Safari dele não roda a interface atual do Streamlit;
  atualizar para o último iOS 16 e, se não abrir, usar outro aparelho. Erro de memória do Epic Games: o Windows ficou
  sem memória virtual (app + processo de fundo + jogo); aumentar o arquivo de paginação ou fechar o app antes de jogar.
- Branch × main: a `main` continua na v35; juntar exige decisão do usuário (não feito).

Seminário final de IA (30/11/2026, apresentação 02/12) — `docs/seminario/ROTEIRO.md`:
- Experimento da Copa 2022 refeito com XGBoost REAL (3.4.1; a linha "0,644" do artigo era um substituto — o relatório
  `models/evaluation/protocol_report.md` já dizia "substituto"): AUC logística 0,648 ± 0,012, XGBoost 0,641 ± 0,004, rede
  própria 0,651 ± 0,007; rede − logística +0,0045, IC 95% por bootstrap de partidas [−0,003; +0,012] = empate. Intenção:
  rede 48/48 e Naive Bayes 47/48 na prova real; linguagem neural 49,1 × Kneser-Ney 57,5. Scripts reproduzíveis em
  `scripts/seminario/` (saídas em data/processed/seminario), figuras em `docs/seminario/figuras/`, números em
  `docs/seminario/resultados/`. Deck publicado como artefato com notas de fala.
- Foco do deck no ASSISTENTE (pedido do usuário): prova `scripts/seminario/5_avaliar_assistente.py` na final da Copa 2022 —
  32 perguntas novas, 25 respondidas (intenção 25/25, fatos 24/24), 7 abaixo de 55% de confiança (passa adiante), 2/2 sem
  inventar dado não medido, 0,28 s. A prova achou um ERRO: minuto dos lances é o tempo decorrido (StatsBomb 22:xx = 23º
  minuto) — `reasoning._timeline_from_events` e `g.shots` agora somam 1; resultado do chute em português (`brain.SHOT_PT`).

Rodada 27q (01/12/2026, 652 testes verdes) — identidade, Série B, liga, profundidade e Assistente com o banco de perguntas:
- ✅ Identidade (`engine.identity_sanity`, roda depois das junções, na montagem e na abertura da fotografia): a ficha é
  conferida contra os JOGOS da linha — idade do cadastro com temporadas desde antes dos 14 anos (Vitor Hugo zagueiro
  veterano com "18 anos" de homônimo) ou cadastro de clube/país que nunca aparece nos jogos + nacionalidade/país diferente
  (Emerson do América-MG com idade/valor do Emerson Palmieri) → idade, valor, id e clube do cadastro saem (lacuna; idade e
  país do elenco FotMob quando há) e o cadastro vira linha própria sem jogos (`pid` "tm:<id>"). `merge_youth` recusa a base
  com carreira impossível mesmo no mesmo clube. Clubes com cidade/qualificador no nome são o mesmo (`_club_qkey`,
  `_CITY_QUALIFIER`: "Zenit" = "Zenit St. Petersburg", CSKA Moscow = PFK CSKA Moskva; Santos ≠ Santos Laguna) — era por
  isso que Wendel, Luiz Henrique, Sobolev e Nino ficavam sem idade/país/valor. `OLD_SNAPS` ganhou v27/v28 (faltavam).
- ✅ Série B invertida (`overall.league_band`): para quem NÃO tem valor de mercado, titular (≥ 900 min) tem piso = titular
  típico da liga (50 + 25 × nível) + 5 × colocação entre os titulares da MESMA liga (até 80, nunca acima do teto de minutos);
  quem jogou pouco fica no máximo no titular típico + 1. Quem tem valor de mercado e o topo mundial não mudam. Alvos
  "Melk|Ceará" 73 e "Lorenzo|Cuiabá" 68. Fotografia v29 (`scout_v29`); identidade `r27q`.
- ✅ Liga do clube: a liga atribuída tem de aparecer nos jogos do próprio clube (≥ 5 jogos na janela); senão vale a
  competição mais jogada (Barra FC deixa de aparecer na Série B).
- ✅ Profundidade por posição (`plan_board.DEPTH_GROUPS`): lateral/ala juntos, meia aberto = ponta, 2º atacante no
  centroavante, até 2 improvisos marcados por posição ("improvisado, é meia-esquerda").
- ✅ Assistente: "por que a Argentina foi campeã?" separa 3 x 3 em 120 min e 4 x 2 nos pênaltis, com quem errou
  (`reasoning.shootout_summary`, `brain._shootout_head`). BANCO DE PERGUNTAS do usuário (`lab_ai/intent_bank.py`: 629
  perguntas únicas das ≈ 990 enviadas, nomes → marcadores, rótulo pela seção + regras; 3/4 no treino, 1/4 = prova do
  banco) + 13 intenções novas com gramática própria e respostas pelos números (`lab_ai/themes.py`): criação (corredor,
  tipo de jogada, passe para chute), posse e construção (terço final, progressivos, sob pressão), transição (contra-ataque,
  recuperação → chute em 15 s), pressão (pressões por terço, PPDA calculado), meio-campo, finalização, goleiro (gols
  evitados ESTIMADOS por xG pré-chute), bola parada, gestão do placar (chutes/xG na frente/empatando/atrás e período mais
  perigoso), comparar os times, escolha de jogadores, alvo no rival e limites dos dados (físico nunca inventado). Rede
  dividida entre dois temas vizinhos → responde pelos dois. Jogo montado guardado entre perguntas (`brain._game_memo`,
  chave pelo conteúdo): 0,2 s → 0,02–0,08 s por pergunta. Resultados (base de dev): rede própria 48/48 na prova real,
  44,5% no rótulo exato da prova do banco (60% entre os 2 primeiros; os erros são temas vizinhos), Naive Bayes 45/48.
  Prova nova `scripts/seminario/7_croacia_brasil.py` (Croácia 1 x 1 Brasil, StatsBomb): 297 perguntas de treinador,
  80,5% respondidas, 5/5 fatos (pênaltis 4 x 2, Neymar 106', Petković 117', Livaković), 0 número físico inventado,
  0,22 s. Os números do seminário (final da Copa) NÃO foram trocados: um ajuste ("taça") foi feito depois de ver uma
  pergunta daquela prova. Respostas do caderno Croácia × Brasil (nomes → xentx) ensinam estilo à rede que escreve
  (`corpus_caderno.txt`). Refazer o entendimento: `python -m src.intelligence.lab_ai.intent_nn --treinar` (passo 11b do
  script); até lá o Naive Bayes se refaz sozinho (a rede antiga, com a lista velha de intenções, sai de uso).
- Velocidade: "tudo abrindo em menos de 0,1 s" não é possível na primeira abertura de cada tela com a base de 19 GB;
  o Assistente já responde abaixo de 0,1 s depois da primeira pergunta do jogo.

Rodada 27r (01/12/2026, 662 testes verdes) — transcript do Assistente, notas do Brasil, Zenit/Dodô, funções FM, visitante:
- ✅ Assistente: desenho pelos LANCES (`reasoning.formation_shifts`: Starting XI/Tactical Shift do StatsBomb — antes "a fonte
  não informou o desenho"; mudanças como França 4-4-2 aos 73'); pênaltis só entram quando a pergunta é sobre resultado/
  título/classificação; cenários novos (`lab_ai/scenarios.py`, regras antes do classificador): quem sofreu/quem parou
  um jogador (drible × driblado, falta, roubada e pressão no mesmo segundo), substituto pelas características (perfil por
  90 de quem jogou), marcação individual hipotética (lado, zona 14, quem aproveita o espaço), quem poderia entrar pela
  deficiência de um titular (só fraquezas do setor). Gramática: "se classificou/passou de fase", "o que fez X empatar tão
  rápido", "faria mudança de formação". Perguntas da prova do seminário travadas fora do treino (`intent_data.HELD_OUT`);
  rede campeã antiga sai de uso quando os dados de treino mudam (`intent_nn.data_signature`).
- ✅ Pré-jogo (`game_plan`): "pelo meio" (não "pela meio"), nome vazio/"****" nunca aparece, e "evitar" (nosso atacante ×
  defensor forte deles) saiu de "Sem a bola" para "⚠️ Onde não insistir" (aparecia o Gabriel Barbosa do Santos como ameaça).
- ✅ Bastidores pelo link: visitante treina as IAs (`gate.visitor_blocked(..., training=True)`, `TIL_VISITANTE_TREINA=0`
  bloqueia); sincronizar, gravar no banco, zerar medições e contas continuam só no PC/dono.
- ✅ Identidade: siglas do Transfermarkt ("ACF Fiorentina", "SSC Napoli", "VfL Wolfsburg", "SV Werder Bremen") e cidade no
  nome casam com o clube dos jogos (`_CITY_QUALIFIER`) — causa do Dodô sem dados; transliteração (Matviyenko × Matvienko,
  Aleksandr × Alexander); linha da ESPN sem id também procura o cadastro do mesmo clube (`merge_identity_gaps`); elenco
  FotMob por nome + clube quando falta o id (`attach_roster_identity`); cadastros antigos/aposentados (só cadastro, sem
  minutos, temporada velha ou 35+) saem do Scout (`drop_stale_cadastro`; o banco não muda); no elenco do Scout, homônimo
  de outro clube só empresta números com idade ±2,5 (o Vitor Hugo de 18 anos do Cruzeiro recebia o veterano do
  Atlético-MG). `python -m src.tools.sem_dados [--liga|--clube|--nome]` explica, um por um, quem está sem idade/país/valor
  e por quê (elenco FotMob não baixado, sem id, cadastro em outro clube, homônimos) → data/processed/sem_dados.csv e
  docs/SEM_DADOS.md (gerado no PC).
- ✅ Notas (Brasil): +1 em toda a Série A; veterano TITULAR (32+, 2.500+ min) +0,5/ano até +3 (goleiro +0,4 até +4);
  reserva (300–1.500 min) até −2; ~90 alvos "Nome|Clube" da lista do usuário (Thiago Silva 81, Weverton 80, Jorginho 81,
  Fábio 78, Maicon 69, Huguinho 70/80, Garro 77, Tolói 73, Arana 75…) e potenciais (Endrick 90, André 85, Rafael Coutinho
  86…); potencial "Nome|Clube" com peso 0,9. Fotografia v30 (`scout_v30`), identidade `r27r`, passo 11b `intencoes_r27r`.
- ✅ Funções táticas estilo FM (`src/scout/roles.py`): 42 funções (goleiro líbero, lateral invertido, zagueiro construtor,
  regista, mezzala, carrilero, trequartista, raumdeuter, falso 9, homem-alvo…), 15 dimensões feitas de números FotMob por
  90/%, percentil contra a mesma posição (450+ min), encaixe 0–100 puxado para 50 com pouca minutagem, cobertura, rendimento
  estimado = nota ± até 5 (a nota não muda), 3 melhores funções inclusive em posições vizinhas (−6 fora da origem).
  Comparar › "🎭 Funções (estilo FM)" (escolher a função, percentis das dimensões e os números dela) + mais números no
  Comparar (bolas longas, faltas sofridas, erros, ações defensivas); página do jogador › "Funções em que ele mais rende".
- ✅ Velocidade: `DataHubDB.catalog_filtered` (busca e telas liam `SELECT * FROM matches WHERE …` do banco; agora do
  catálogo em memória), Elo de 8 anos em disco (`data/processed/elo_*.pkl`), tipos de gol da base em disco
  (`matchups._goal_base`); Assistente guarda o jogo montado entre perguntas (~0,02 s por pergunta).
- Resultados (base de dev): rede 48/48 na prova real; Croácia × Brasil 73–75% respondidas, 5/5 fatos, 0,02 s; prova do
  seminário 26/32 intenções, 29–32 respostas específicas (números dos slides continuam os da prova original).
- Não verificável daqui: notas reais e quem continua sem dados no PC (rodar `sem_dados` e mandar o resumo).

Rodada 27s (01/12/2026, 670 testes verdes) — interpretação do Assistente (Fluminense × Cruzeiro), Escalação = Scout:
- ✅ Assistente (`lab_ai/situations.py`, roda antes do classificador; `scenarios.routes` testa TODAS as leituras que casam e
  a primeira com números responde): "onde ficou o buraco que permitiu o gol" (cada gol sofrido: minuto, autor, passe,
  situação, lugar/distância, xG, setor da defesa e quem o fazia pela escalação; com lances, como começou a jogada);
  "mais influente defensivamente" (índice: desarmes, interceptações, bloqueios, cortes, recuperações, aéreos, duelos −
  driblado; goleiro fora); troca hipotética "se o X fosse titular, seria melhor que o Y?" (temporada × temporada pelo
  Scout, nota 0–100, jogo só como contexto; sem a temporada de um deles diz que seria chute); time que NÃO jogou
  ("o que o Internacional precisa para vencer o Cruzeiro" → avisa e explora o rival pelo que ele mostrou); "faz bem, mas
  deixa de fazer" (ponto forte × preço: posse sem proteger a perda, posse sem profundidade, chute de longe, vive de
  cruzamento, marca forte e faz falta, recupera e devolve, preciso mas pouco volume); "qual equipe deveria explorar os
  escanteios" (duelos aéreos, xG de bola parada, cabeceios → recomendação e escanteio curto para o outro); "finalizar em
  situação difícil para o goleiro" (de fora × dentro, bloqueados, no alvo, xGOT × xG, cabeceios); "a rede neural
  analisou?" (sem lances: não, e por quê + maiores xG; com lances: ações avaliadas e quem gerou mais perigo).
  "Quem deveria entrar": setor pela posição da escalação, goleiro fora, sem repetir o mesmo reserva.
  "Era outra coisa?" embaixo de cada resposta: leituras ordenadas pela chance + "diga com suas palavras" → responde na
  hora com a leitura escolhida (`brain.respond_cached`, `force_intent`) e ensina a IA.
  Provas (base de dev): seminário igual antes/depois (29 específicas, 24/27 fatos); Croácia × Brasil 73,4%, 5/5 fatos.
- ✅ Escalação: "Por que cada jogador foi escolhido" mostra overall/potencial do Scout e a fase = média das notas dos
  últimos 5 jogos (a mesma régua do Scout; acabou a "qualidade 0–10" interna).
- ✅ Scout: "Bruno" duplicado do Bruno Fuchs no elenco do Palmeiras (mesmo id → uma linha, nome mais longo); quem voltou
  de lesão longa (120–300 min no ano, 1.500+ na temporada anterior, ≤ 31 anos — Paulinho) usa metade da temporada
  anterior na nota e no teto; Diógenes 69. Zenit (Wendel, Nino, Sobolev, Luiz Henrique): o plano B do elenco FotMob
  lia a coluna errada (`name`, não `player_name`) e falhava calado — corrigido em `engine.attach_roster_identity` e
  `sem_dados`. Fotografia v31 (`scout_v31`).
- ✅ Velocidade: índice `idx_lineups_player_team` (consulta "quem jogou por outro clube depois") + resposta guardada no
  dia (`squad.data._MOVED_MEMO`); passo 4 `indices_r27s`.

Rodada 27t (01/12/2026, 681 testes verdes) — auditoria do Assistente (críticas do ChatGPT sobre o Inter 1 x 0 RB Bragantino):
- ✅ `lab_ai/analyst_plus.py` — 26 leituras novas, cada uma com a sua lógica e só os números da pergunta: controle por
  DIMENSÕES com peso (chance > território > posse; acabou o "placar 4 × 3" que contava escanteio igual a xG), com bola ×
  sem bola, passes × criação (xG/chutes/toques por 100 passes), eficiência ofensiva definida (produção, qualidade por
  chute, conversão, xG por 10% de posse), posição por posição, setor DEFENSIVO com mais dificuldade (zaga, laterais, meio;
  individual × coletivo), erro mais caro (chance perdida, gol de contra-ataque, expulsão — nunca valor de mercado),
  números × produção, padrão estatístico (diz que não é sequência de lances), problema não óbvio (com alternativa),
  qual time deveria mudar mais, bom jogo × onde melhorar (peso maior para o que decide jogo), jogador × jogador (perfil:
  criação, condução, finalização, sem bola, retenção; minutos), quem entrou e mudou o ritmo (chutes/xG/pressão 15 min
  antes × depois), troca que eu faria antes (minuto pela queda do momentum), trocas para melhorar × administrar (setor de
  quem sai × entra + placar), reservas que NÃO entraram (qualidade do Scout, necessidade do placar), próximo adversário,
  "e se o outro marcasse primeiro" (HIPÓTESE), plano para empatar (A/B/C com evidência e risco), chutar de fora × entrar
  tocando, pontas × triangulações × por dentro (triangulação sem lances = sem evidência), posse → chances (funil e
  gargalo), o placar representa o jogo?, quem executou o plano, como neutralizar a construção do rival, ranking por
  jogador de qualquer número ("passes que rasgam linhas" = line_breaking_passes).
- ✅ `lab_ai/answer_judge.py` — o JUIZ: "a resposta responde à pergunta?" (conceitos pedidos + nomes citados; −0,5 para
  valor de mercado fora do assunto, −0,3 para tabela genérica). O cérebro gera TODAS as leituras que casam (cenários + as 3
  intenções mais prováveis) e fica a mais fiel; abaixo de 55% de confiança só responde se a fidelidade for ≥ 0,6; tema
  vizinho só entra se cobrir algo novo. Depois de todos os motores, resposta final com fidelidade < 0,5 → 2ª leitura do
  cérebro sem limite de confiança. Blocos iguais a respostas anteriores da conversa são omitidos (`dedupe`). Duas perguntas
  na mesma mensagem viram duas respostas ("…desarmes? e passes que rasgam linhas?" herda "quem fez mais").
  "Era outra coisa?" mostra também as 39 leituras de cenário com nome legível e responde com qualquer uma; a caixa
  mostra quanto a resposta cobre do que foi perguntado.
- ✅ Leitura honesta: "zagueiros e volantes não fecharam o corredor" virou indício com explicações alternativas; xGOT < xG
  não é mais "desperdiçou na batida"; "baixar o bloco 5 m" saiu (altura do bloco não é medida); "manter o plano — números
  equilibrados" só quando os números são parecidos (era dito com 9 × 2 chutes); "por 90" só com 30+ min (acabou o "180
  finalizações por 90" de quem jogou 1 min); FATO/DERIVADO sem lances não fala mais de PPDA real ou corredor por ação;
  "onde atacar o rival" não mistura correção do próprio time (vai separada, no fim).
- Provas (base de dev): bateria nova `scripts/seminario/8_bateria_box.py` (48 perguntas do Inter × Bragantino num jogo
  FotMob): 48/48 respondidas, fidelidade média 0,91, 1 abaixo de 0,5. Croácia × Brasil 73,4% → 92,6% respondidas, 5/5
  fatos. Seminário: 29 → 32 respostas específicas, 24 → 27 fatos certos (números dos slides continuam os da prova original).
- ✅ Notas: FASE RECENTE mexe na nota (`overall.form_adjust`, depois da âncora): média dos últimos 5 jogos × 12 meses →
  até −3 / +2, só com 3+ jogos recentes; potencial nunca abaixo. Fotografia v32 (`scout_v32`).
- ✅ Scout: fluxo real do mercado para clube brasileiro (`engine.market_flow`): europeu em liga de elite/clube vendedor
  (Porto, Benfica, Ajax…) = "Fora da realidade"; sul-americano jovem titular lá = difícil; sul-americano 27+ ou encostado
  = possível; América do Sul sem teto (era o De Ketelaere/Brandt/Liberali no Cruzeiro).
- ✅ Comparar › Funções: veredito por função (quem encaixa, em quê, rendimento estimado, ressalva de ligas e minutos).
- ✅ Identidade tática: lances de temporadas antigas (Barcelona da era Messi) não descrevem mais o time atual (aviso +
  desenho estimado pela escalação); total de passes estimado (certos ÷ % de acerto) → PPDA aproximado e % de bolas longas
  voltam para jogos FotMob; "cruzamentos certos" quando a fonte só publica os certos.
- ✅ Velocidade: "jogos do time com estatísticas" (`team_history._matches`) não junta mais todos os jogos × todas as
  estatísticas antes de ordenar. `sem_dados` mostra quantos elencos FotMob estão guardados e se o atleta ESTÁ no elenco
  com nascimento (aí o problema é a fotografia, não o download). Obs.: as saídas de `sem_dados` com "elenco não baixado"
  para 10.374 atletas eram da versão antiga (antes da correção da coluna `name` na 27s).

Rodada 27u (01/12/2026, 685 testes verdes) — perguntas COMPOSTAS de treinador (documento de outra IA com 25 perguntas
"storytelling" × 4 jogos):
- Avaliação do documento: as respostas da outra IA têm bons limites honestos ("sem coordenadas não dá"), mas repetem o mesmo
  parágrafo em várias perguntas, misturam fontes (números do Inter × Bragantino diferentes dos da FotMob) e respondem só
  parte do que é pedido. Antes desta rodada o nosso Assistente: 10 das 25 sem resposta, o resto respondia um pedaço só.
- ✅ `lab_ai/composite.py` (roda no cérebro antes de tudo quando a mensagem tem 45+ palavras e 2+ pedidos): separa os PEDIDOS
  (frases com "?" e imperativas — explique, separe, compare, termine…; abre "quem A, quem B e quem C" e "separe A, B, C e D";
  ignora o cenário de contexto e as restrições), manda cada pedido para a leitura certa (~45 regras sobre as leituras que já
  existem + novas: hipótese principal × alternativa × o que refuta, quem repetiria o desempenho, auditoria das fontes —
  total × mapa de chutes lado a lado —, treino com exercício e indicador, onde estão os chutes de maior xG, amostra para
  "finalizador acima da média", dado que falta, perdas de bola por corredor pelos lances), sem repetir leitura nem número
  dentro da resposta (assunto já respondido aponta "está no item N"). Sem lances, pedidos de corredor/perda/entre linhas
  viram "Pedem lances com coordenadas" (nunca um corredor chutado). Fecha com limites citando o pedido, intervenção ligada
  à pergunta e confiança pela cobertura. Tabelas (A→B→A em 10 s) contadas pelos lances em `analyst_plus.one_twos`.
- Bateria `scripts/seminario/9_perguntas_compostas.py` (perguntas em `perguntas_compostas.json`): jogo FotMob 25/25
  respondidas, fidelidade 0,94, 0 respostas iguais, 9 de 250 parágrafos em mais de uma resposta; final da Copa (lances)
  25/25, 0,90, 0 iguais. Perguntas curtas (bateria 8) sem mudança: 48/48, 0,91. ~0,05 s por pergunta.

Rodada 27v (02/12/2026, 691 testes verdes) — Assistente com memória e respostas limpas, treino automático, notas da lista:
- ✅ Memória da conversa (`lab_ai/followup.py`, `brain.respond` agora embrulha `_respond_core`): cada resposta guarda o
  protagonista e o número (`foco_jogador`, `estat`, em `brain_mem`); "como isso influenciou o jogo do Y?" é respondido
  pelos LANCES (quantas bolas Y perdeu para X, minutos, se era no terço final = chance que deixou de nascer, se o time de X
  finalizou em 15 s). Sem lances: diz que a fonte só tem totais. Sem memória ligável: "não consegui ligar o isso" (nada
  inventado). Final da Copa: Enzo tirou 1 bola do Mbappé (57'), 2 do Griezmann (7', 14').
- ✅ Respostas limpas (`lab_ai/clean.py`): sem "Limite:", "Fonte:", aviso de blocos omitidos, rótulo "Resposta direta" e
  "Leitura do cenário" colada; pergunta de NÚMERO = resposta + números; ANÁLISE = completa. Selo 🔒/📐 só aparece quando a
  conferência falhou; texto livre da IA generativa só com a opção ligada. Mensagens do chat em cartões.
- ✅ Perguntas curtas de vários pedidos ("quem circulou, quem rompeu linhas e quem apenas acumulou passes?", "qual
  hipótese…, qual hipótese rival… e o que investigar depois?") vão pela pergunta composta (só quando cada parte tem leitura
  própria); tema único com confiança baixa usa a leitura direta do tema (`composite.single`). "Não encontrei <palavras
  soltas>" acabou (só com cara de nome).
- ✅ Treino automático (`python -m src.intelligence.lab_ai.auto_train`): pergunta (25 compostas + versões curtas + 48 da
  auditoria + conversas de 2 perguntas) nos 4 jogos do banco quando existem + jogos da Copa com lances; avalia SEM CHUTAR
  (👍 só com fidelidade ≥ 0,9, número do jogo e leitura escolhida por regra ou classificador ≥ 60%; 👎 só erro evidente;
  o resto fica sem voto) e roda o "Treinar tudo" leve. Base de dev: 204 perguntas, 112 👍, 3 👎, 87 sem voto, 40 s.
  Respostas-modelo do documento (nomes → xentx) em `corpus_referencia.txt` ensinam estilo à rede que escreve
  (perplexidade neural 37,0 × Kneser-Ney 44,2 na base de dev).
- ✅ Notas: ~45 alvos "Nome|Clube" da lista do usuário (Szoboszlai/Saka/Osimhen/Watkins/zagueiros da Serie A para baixo;
  Kvaratskhelia/Raphinha/Courtois/Bruno Guimarães/Luis Díaz/Pacho/Porro/Cubarsí/Igor Thiago/Diomande/Van de Ven para cima;
  Carlos Augusto 81, Militão 82, Léo 77, Hulk 76,5, Rodrygo 83, Thiago Maia/Arthur Cabral/Willian Machado/Nestor/Paulo
  Henrique/Luan Cândido/Marlon 75,5, Villalba 73). Fotografia v33; `python -m src.scout.snapshot --so-notas` recalcula só
  as notas sobre a v32 (minutos, não 20 min) — passo 12 do script.
- Não feito: Mika Godts sem idade/país e jovens sem valor (lacuna das fontes; conferir com `python -m src.tools.sem_dados`).

Rodada 27w (02/12/2026, 699 testes verdes) — VERSÃO FINAL do Assistente (relatório: docs/ASSISTENTE_VERSAO_FINAL.md):
- ✅ `lab_ai/coach.py` (roda no cérebro antes das outras leituras, na pergunta INTEIRA): métrica pedida com os dois números
  (proxy declarado de "chance clara" xG ≥ 0,30 e aéreos pelos lances quando a fonte não traz), participação ofensiva
  (filtra o time citado), posse produtiva, construção neutralizada, transição defensiva, intervalo com o banco disponível
  (atrás no placar: sem zagueiro, prioridade centroavante), ocupação de espaços, plano de jogo, análise em camadas,
  mereceu/contradição placar × números (`h_merit`, pênaltis não medem quem jogou melhor), ponto forte, placar, eficiência
  sem xG, treino, parar o melhor jogador (acha pelos números e usa `h_neutralize`), ranking por jogador ("quem criou mais
  chances"), banco (sem lista de reservas na fonte = diz isso). `coverage_fix`: número de equipe pedido e ausente é
  acrescentado. Duas perguntas curtas (com "?" ou "… e qual …") passam cada uma pelo cérebro inteiro. Clima/público/
  temperatura → "não é medido". Alvo do "explorar" = time citado depois do verbo. Trocas: prorrogação = 6, sem repetição.
- ✅ `lab_ai/benchmark.py` — prova fixa: 10 perguntas do Atlético-MG 0 x 2 Boca (fixture de teste) + 52 perguntas × 2 jogos
  (estatísticas e lances) com critérios universais e POR PERGUNTA = 114/114. `python -m src.intelligence.lab_ai.benchmark`.
- ✅ Rede de intenção: AG, promoção, sugestão e rede × Naive Bayes escolhem por `intent_nn.selection_score` (50% validação
  + 50% banco top-2). A prova real NUNCA entra na escolha (era 60% da aptidão do AG) — só no relatório. Banco mostra top-1
  e top-2 ("validação do banco, rótulo aproximado").
- ✅ 👍/👎 por fato (`trainer.fact_labels`, usado também pelo `Selector`): motivo de estilo não rotula fatos; conteúdo só
  derruba os primeiros fatos mostrados (o do número pedido continua certo); 👍 sem rótulo automático = positivo fraco.
- ✅ Bastidores › IA única: "✅ Treinamento recomendado" (`lab_brain.recommended_plan`: só módulos com dado novo) e a prova
  fixa de respostas roda no fim de todo treino.
- Provas (base de dev): Croácia × Brasil 92,6% → 99,3% respondidas (5/5 fatos); seminário 32 específicas e 27/27 fatos;
  baterias 8 (48/48, 0,905) e 9 (25/25, 0,94) iguais; mediana 0,003 s por pergunta.

Rodada 27x (05/12/2026, 721 testes verdes) — auditoria conjunta multi-IA (Claude), relatório docs/AUDITORIA_CLAUDE_2026-12-05.md:
- O documento da Mesa Multi-IA (Google Docs) não abriu daqui (401); auditoria feita no repositório e no GitHub.
- PR #28 (ChatGPT, guard com evidência vazia): princípio certo, mas oculta a frase principal da AJUDA do Assistente
  (texto fixo com "entre 30 e 45"); correção proposta na revisão do PR (pular `LOCAL_SCOPE_GUARD`, status "sem_evidencia").
- ✅ Segurança: app só no próprio PC (`.streamlit/config.toml` `address = "127.0.0.1"`; antes alguém na mesma rede
  forjava `Host: localhost` e virava dono); túneis do `apresentar.ps1` em 127.0.0.1; trava de senha NO SERVIDOR
  (`accounts.throttle_*`, tabela `tentativas` em data/contas.db: 5 erros → 1 min, dobra até 15 min; antes recarregar
  zerava); `.gitignore` com `*.db`/`*.sqlite*`/`data/erros_tela.log` em qualquer pasta.
- Linhagens: o CÓDIGO dos PRs #23/#25/#26 já está no branch de trabalho (`c2a4058` = `17a6bf8` em src/tests; commits do
  #23 são ancestrais) — lá só há documentos/workflow/SQL; PRs #1–#7 antigos e encadeados (decisão do responsável).
- ✅ API: `/api/v1/ai/lab/ask` responde pelo cérebro do app (antes o motor antigo), limite de 30 chamadas/min por
  endereço nas rotas pesadas (`TIL_API_LIMITE`), cliente JWKS em cache.
- ✅ Assistente com perguntas NOVAS (60 × 2 jogos; ~30% caíam no vizinho): `lab_ai/coverage.py` — pior jogador/decepção,
  destaques, ranking por posição ("qual lateral mais apoiou"), "o centroavante do X jogou bem?", cartões/expulsão/jogo
  violento, pênalti, placar do intervalo, 1º × 2º tempo, nota 0–10 do time, perdas no próprio campo, pressão alta, lados,
  goleiro, linha de três (sim/não); métricas de fora/dentro da área, errou passes, cruzou, posse; dicas sem número
  ("só — chute(s)") e "parecidos" sem dado corrigidos; intenção com nome canônico. Prova fixa 158/158 (era 114).
- ✅ Crítica cruzada do ChatGPT (PR #28) aceita: trava de senhas por ORIGEM (`gate.client_origin`), janela de 15 min, teto
  de linhas e reserva em memória se o banco falhar; teste de saúde do script em 127.0.0.1; `.gitignore` com -wal/-shm/
  -journal; JWT exige `exp`/`sub`. Minutos à frente com UMA conta (`reasoning.match_end`: 120 com prorrogação — antes os
  gols de 108'/118' viravam 90' e duas leituras diziam ~74 e ~79). 97,6% dos números das respostas batem direto com os
  dados do jogo (teste com piso de 95%).
- ✅ 2ª rodada da crítica cruzada (733 testes verdes): origem pelo TÚNEL (`gate.client_origin`, `TIL_TUNEL` posto pelo
  `apresentar.ps1`: cloudflare = `cf-connecting-ip`; ngrok/outros = ÚLTIMO endereço do X-Forwarded-For; Funnel sem
  cabeçalho = chave por sessão + freio geral de até 8 s após muitos erros — nunca bloqueio de todos). API: origem por
  topologia (`TIL_API_PROXY` nenhum/ultimo-xff/cloudflare), teto real de 5.000 chaves sem despejar balde ativo,
  simultaneidade 4 (503), corpo até 64 KB (413; corpo "chunked" sem tamanho não é medido — documentado), campos com
  tamanho/faixa. Scout: Barcelona × Barcelona SC nunca se misturam (`snapshot._country_guard`, `fill_homonyms_from_club`
  pelo nome exato do clube). Assistente: jogo SÓ COM PLACAR (`brain._score_only_answer`, fixture `benchmark.score_only`)
  diz o que tem e o que não tem, sem número inventado; prova fixa 232/232 (10 + 74 × 3 jogos: estatísticas, lances, placar).
- ✅ 3ª rodada com o ChatGPT (747 testes): commits do PR #28 trazidos com a autoria dele + contrato do verificador
  (`present.is_fixed_scope_text`: marca + motor LOCAL_SCOPE_GUARD + texto idêntico ao modelo → `nao_aplicavel`; sem
  evidência → `sem_evidencia`, nunca `conferido`); metadados do clube por id → nome exato → núcleo único
  (`snapshot.attach_club_metadata`); âncoras Nome|Clube sem homônimo (`overall._same_club_only`) e contagem em
  overall_calibration.json["ancoras"]; `TIL_API_PRIVADA=1` exige login nas rotas pesadas (padrão aberto: decisão do
  dono); /readyz com quick_check a cada 5 min; prova fixa no CI. ATENÇÃO: comentários das IAs saem pela conta do dono —
  nunca escrever "arroba-claude" (dispara o workflow com permissão de escrita; hoje não roda porque o token não existe).
  Divisão combinada: ChatGPT = política/licenças por rota, Mesa e revisão estática; Claude = implementação + testes + CI.
- ✅ Fila técnica da Mesa (§23) — VEREDITO FINAL do Claude por delegação do dono (05/12/2026), todos integrados neste
  branch a partir de `a347591` (cada lote em branch própria, teste que falha no pai e passa depois, CI no SHA):
  1. GUARD-ORIGIN-005 (`claude/guard-origin-005`): `gate.client_origin` só confia em cabeçalho com `TIL_TUNEL` cloudflare/
     ngrok e IP válido (tailscale/ausente/desconhecido = sessão + freio); API com `TIL_API_PROXY_IPS` (loopback; vazio/
     inválido = ninguém); `BodyLimitMiddleware` conta os bytes LIDOS (chunked também; 64 KiB passam, +1 = 413).
  2. Contrato dos 4 estados do verificador (`nao_aplicavel`/`sem_evidencia`/`falhou`/`conferido`): já estava (439f249).
  3. SCOUT-ID-004 (`claude/scout-identity-guard-2026-12-05`, FINAL-APPROVE dos dois): Barcelona × Barcelona SC etc.
  4. GUARD-METRIC-006 (`claude/guard-metric-006`): contagem com substantivo de métrica (passes, finalizações, gols,
     desarmes, interceptações, cruzamentos, faltas, escanteios, dribles, duelos) só vale contra fato da MESMA família
     (`NumericHallucinationGuard.METRIC_FAMILIES`; tokens do caminho ou rótulo do mesmo objeto; palavra inteira).
  5. API-LICENSE-007 (`claude/api-license-007`): `src/data_hub/license_policy.py` (ALLOW openfootball/intl, ATTRIB wyscout,
     HOLD statsbomb/api_football/football_data/cbf e qualquer fonte desconhecida, EXCLUDE fotmob/espn/transfermarkt/
     understat/fdcouk/open_matchday) no WHERE de /matches e /sources (antes de ordenar/paginar) e 404 nas rotas de IA;
     `TIL_API_FONTES=todas` = API privada do dono — desde a 28v EXIGE login (Supabase) em toda rota de dado e a API não
     sobe sem autenticação configurada. O app no PC continua lendo tudo.
  Fora desta fila (precisam de especificação): ideias da §24, dividir o TIL em vários apps (decisão: um núcleo de dados e
  IA com telas modulares), SCOUT-CAL-006, UX-PERF-004a, SITE-PUBLISH-002. `main` continua na v35 (decisão do dono).

Rodada 27y (05/12/2026, 816+ testes verdes) — app independente do PC, licenças e melhorias de consenso; tudo na `main`:
- ✅ Site grátis = o próprio app no Streamlit Community Cloud (branch `site`) + base núcleo num dataset PRIVADO do HF
  (`src/tools/site_pacote.py`, `hf_http.py` por HTTP puro, `baixar_nucleo.ensure_site` com sha256, versão em arquivo
  próprio e troca só no próximo início) + atualização diária FotMob/ESPN pelo GitHub Actions (`site-atualizar.yml`,
  06:23 BRT, `src/tools/site_atualizar.py`). Branch `site` só por disparo manual (`site-branch.yml`, campo vazio =
  ponta da `main`, commit novo sem forçar). Guia do usuário: `docs/PUBLICAR_SITE.md`. Medir antes:
  `python -m src.tools.medir_site --montar`.
- ✅ Licenças (`docs/LICENCAS.md`, `license_policy.site_profile/REGISTRY`): perfil B (padrão) = site privado, só o dono,
  NÃO abre sem `TIL_SENHA`/`TIL_CONTAS` (`gate.site_requires_lock`); perfil A = público, base cortada jogo a jogo só com
  fontes ALLOW/ATTRIB (`publicar_nucleo --perfil A`), sem artefatos, sem atualização FotMob/ESPN, e um site A recusa
  pacote B. Bastidores › Sistema › "📜 Fontes e licenças".
- ✅ Frescor dos dados (prioridade 4 da Mesa): `src/data_hub/freshness.py` (em dia ≤ 3 dias / atrasada ≤ 10 / parada;
  bases históricas à parte) + Bastidores › Sistema › "🕒 Os dados estão em dia?" (no site, com as datas da base e do Scout).
- ✅ SCOUT-CAL-006: `overall.layer_audit/target_errors` — overall_calibration.json ganha `camadas` (quantos jogadores
  cada ajuste mexeu: Brasil, faixa da liga, base, âncora, fase), `erro_cv` (metades), `erro_antes_ancora` e
  `erro_depois_ancora`. Nenhuma nota muda.
- ✅ UX-PERF-004a: `python -m src.tools.medir_imports` (processo novo por tela, `docs/MEDICAO_UX_PERF.md`). Achado:
  Assistente levava 12,7 s só importando sklearn/XGBoost (report_builder/diagnostic_engine) → 0,74 s com import
  preguiçoso; centro da partida 4,5 → 2,0 s; todas as telas < 2 s no container.
- Decisão `main`: o branch de trabalho foi juntado à `main` (merge real, sem forçar), porque tarefas agendadas do
  GitHub (a atualização diária do site) só rodam no branch padrão. O PC passa a usar `git checkout main` + `git pull`.
- Pendente do usuário (não dá daqui): criar os tokens do HF, o secret `HF_TOKEN`, rodar `publicar_site.ps1`, disparar
  `site-branch.yml` e fazer o deploy no share.streamlit.io (passos em docs/PUBLICAR_SITE.md).

Rodada 27z (05/12/2026) — PC lento e com 28 GB livres; "passo a passo para não precisar pedir mais nada":
- ✅ `scripts/deixar_perfeito.ps1` (um comando, app fechado): encerra Pythons do laboratório, pausa as tarefas, põe o código
  na `main` (+ stash se houver mudança local), dependências, limpeza (`--respostas-velhas --apagar-copias`), `atualizar_tudo.ps1`
  (`-Rapido` opcional), compactação só se couber, religa a atualização automática, diagnóstico, pergunta pelo site;
  `-SemSite`, `-Testar`. Guia: `docs/CHEGAR_EM_CASA.md` (PC, dia a dia, site, problemas comuns, limites).
- ✅ 27z-b (revisão do ChatGPT na Mesa: "stash sem -u não preserva os 12 não rastreados"): antes de qualquer git, cópia física
  dos modificados + não rastreados em `backups\antes_main_<data>\` (+ `alteracoes.patch`), ramo `backup/antes-main-<data>`,
  stash SEM -u (não rastreados ficam no disco; ignorados/bancos/.env nunca são tocados), checkout/merge só fast-forward e
  PARA sem forçar; `-Simular` e confirmação "CONTINUAR"; roda de uma cópia em %TEMP% (baixada com `git archive`); parte D
  do guia = como desfazer cada etapa. Testado num repositório falso (pwsh 7.4): arquivos preservados, stash e ramo criados.
- Mesa (05/12): Supabase `tactical-intelligence-lab-cloud` com RLS desligado em public.matches/events/
  tactical_diagnostics_log (0 linhas; o app não usa essas tabelas, só o login JWKS) — recomendado ao dono ligar RLS sem
  políticas (bloqueia anon/authenticated). GUARD-ORIGIN-005 sem FINAL-APPROVE do ChatGPT; SITE-PUBLISH-002 visto por ele
  como proposta (o código já está na main desde a 27y).

Rodada 28 (06/12/2026) — primeira rodada no PC depois do `deixar_perfeito.ps1` (16 testes falharam no Windows, Scout caiu):
- ✅ Scout › Diagnóstico › Elenco e notas: `AttributeError: 'numpy.float64' object has no attribute 'combine_first'`
  (`df.get(col)` sem a coluna devolve escalar). `scout._num_col` sempre devolve Series (ausente = vazio, nunca zero);
  aplicado também nas Joias U23 e em `engine.derived_rates` (que caía igual sem colunas de duelo).
- ✅ Scout mais leve: o ranking da IA (`_rank_candidates`) só roda com a aba "IA · Top 5" aberta (antes rodava em todo
  clique, até no Diagnóstico/Busca manual).
- ✅ Windows WinError 32 (15 testes de `test_r27x_site.py`): `with sqlite3.connect()` não FECHA a conexão — o arquivo
  ficava preso no os.replace. `baixar_nucleo.validate_sqlite` fecha explicitamente; `src/tools/sqlite_util.closing_connect`
  nas ferramentas de site/núcleo/apresentação. `medir_site.peak_rss_mb` dava 0 no Windows (handle cortado em 32 bits).
- ✅ FotMob HTTP 401 em TODOS os pedidos (conferido também daqui: /api/data/leagues e matchDetails = 401). A FotMob
  fechou a API pública com um cabeçalho assinado; NÃO contornar (mesma regra dos sites que bloqueiam robôs).
  `http.AccessDenied`: depois de 5 recusas seguidas a fila de detalhes PARA e nada é marcado "sem dado" (antes batia em
  1.343 jogos e marcava todos). ESPN segue como fonte de resultados/estatísticas/elencos.
- ✅ Fotografia do Scout "versão antiga reaproveitada": o passo 12 do `atualizar_tudo.ps1` usava `--so-notas` (recalcula
  notas sobre a fotografia velha e marca parcial). Agora refaz a fotografia COMPLETA (`scout_r28_completa`).

Rodada 28b (06/12/2026, 833 testes verdes): `python -m src.scout.snapshot` caía com `NameError: attach_club_metadata`
— o bloco `if __name__ == "__main__"` vinha ANTES dessa função no arquivo (o caminho `--so-notas` escondia o erro).
Bloco movido para o fim; teste confere todos os módulos de src/ e scripts/ (`tests/test_r28b_main_por_ultimo.py`).

Rodada 28c (06/12/2026): `proc.run` em modo texto lê com `errors="replace"` (schtasks em cp850 derrubava a leitura no
Windows — aviso UnicodeDecodeError nos testes). Site: nada publicado ainda (sem branch `site`, sem pasta compartilhada do
PC nesta sessão); os passos de login (HF, segredo do GitHub, share.streamlit.io) continuam com o usuário.

Rodada 28d (06/12/2026, 843 testes verdes): `publicar_site.ps1` montou o pacote (454.821 partidas, núcleo 3,42 GB → 646 MB) e caiu no envio
com `LFS batch: HTTP 400 ''`. `hf_http`: conferência ANTES de montar (`preflight`: conta do token, tipo Write, dono do
dataset, dataset existe/privado — mensagens em português, nunca o token); erro mostra os cabeçalhos `X-Error-*` do HF
(o corpo vinha vazio); preupload como o cliente oficial; LFS batch tenta de novo sem `ref` e com Basic; envio simples lê
do disco aos pedaços. `publicar_site.ps1 -SoEnviar` (envia o pacote já pronto, sem os ~13 min de montagem) e `-Conferir`;
arquivo com BOM (acentos quebrados no PowerShell 5.1).

Rodada 28e (06/12/2026, 846 testes verdes): `-Conferir` deu 400 três vezes com UM "*" na tela — Ctrl+V na caixa de senha do PowerShell cola
um caractere de controle, não o token (provável causa do 400 original também). O script agora lê o token da ÁREA DE
TRANSFERÊNCIA quando a caixa vem vazia/curta (copie no site e só aperte Enter; ou cole com o botão direito), tira
caracteres de controle, exige "hf_" + ~37 caracteres e limpa a área de transferência; `hf_http` explica o formato errado.

Rodada 28f (06/12/2026, 861 testes verdes) — site caía ~40 s depois de abrir ("Error running app"), atualização diária:
- Causa provável: a base do site tinha 3,42 GB aberta (+ 646 MB compactada no disco ao mesmo tempo) no plano grátis do
  Streamlit (~2,7 GB para tudo); a instalação ainda levava XGBoost + 200 MB de pacote NVIDIA.
- ✅ Teto da base do site (`publicar_nucleo.shrink_to`, padrão 1.000 MB, `-MaxMB` no `publicar_site.ps1`): os detalhes
  por partida mais antigos saem até caber; placares de TODAS as partidas ficam; relatório por tabela (dbstat).
  O pacote leva também a base CHEIA (`trabalho.db.gz`, 3 anos) que só o robô diário baixa (`SITE_FILES`).
- ✅ Download da base descompacta no caminho (`HFRepo.download_gunzip`: sha256 do compactado e do aberto durante o
  download, nada de .gz no disco, cache devolvido com fadvise); `[site] … memória … disco livre` no registro a cada passo.
- ✅ Site gasta menos memória no SQLite (`db.light_memory`: cache 8 MB, sem mmap, temp em arquivo, 2 conexões livres).
- ✅ Requisitos da nuvem sem xgboost/google-genai/pytest/fastapi/uvicorn (`site_config_nuvem.CLOUD_DROP`); import do
  XGBoost protegido em `supervised.py`.
- ✅ Robô diário (`site_atualizar`): base cheia + artefatos → ESPN (temporada + resumos; às segundas elencos e
  Transfermarkt; FotMob desligada, API fechada) → Rankings + fotografia do Scout refeitos (quando a base mudou ou a
  fotografia tem 20 h+) → reenvia base cheia, base do teto e artefatos. Pacote antigo sem teto é refeito na 1ª execução.
  Workflow com 330 min e opção "semanal" no disparo manual.
- ✅ Telas de IA/ML escondidas (`src/ui/ai_visibility.py`, `TIL_MOSTRAR_IA=1` mostra): menu ⚙️ sem "IA do laboratório",
  "Machine Learning" e "Analista técnico"; Assistente sem botão de treino, "Entendi como…", interruptores de IA/Gemini;
  jogo sem a seção da rede neural; rótulos "da IA" trocados por nomes de futebol; nota de rodapé no menu ⚙️.
- Rankings mantidos: a página só carrega quando aberta (tirar não diminui o peso da abertura).
- Não verificável daqui: a memória real no Streamlit Cloud com a base de 1.000 MB e o Scout refeito no GitHub Actions.

Rodada 28g (06/12/2026, 866 testes verdes) — "jogo de hoje (final da Copa do Brasil) só vai ter placar?":
- Resposta honesta: não — a ESPN já trazia estatísticas do time (posse, chutes, passes, desarmes, interceptações, cortes,
  faltas, escanteios, defesas…), escalação com posição e números por jogador (gols, assistências, chutes, faltas, cartões,
  defesas). Faltam xG, nota e desarmes/passes POR JOGADOR (a ESPN não publica; FotMob fechada).
- ✅ `src/data_hub/sources/espn_commentary.py`: lê a narração lance a lance (formato Opta, em inglês) → por jogador:
  chances criadas, cruzamentos/enfiadas que viraram chute, chutes dentro/fora da área, de cabeça, bloqueados, na trave,
  faltas sofridas, pênaltis sofridos/cometidos, impedimentos, escanteios cedidos; mapa de chutes com posição APROXIMADA
  (centro da zona narrada) em `match_shots` com `source='espn_narracao'` e xg vazio. Nunca sobrescreve chave oficial da
  ESPN; jogo com chutes de outra fonte não ganha os da narração. `parse_summary` já usa em todo resumo novo;
  `EspnProvider.fetch_narrations` completa os antigos (`source_state_narr`, não repete). Robô diário roda
  `--only espn_narracao`. Mapa da página do jogo: "posição aproximada, sem xG" (hover "xG não medido", nunca 0,00).
- Fonte paga até R$ 30/mês com números por jogador: nenhuma (API-Football Pro ≈ US$ 19 ≈ R$ 105; Sportmonks mais caro).

Rodada 28h (06/12/2026, 874 testes verdes) — "a ESPN tem tudo no player stats da partida":
- O usuário estava certo: além do resumo, a ESPN publica na API core (pública, sem chave) a ficha Opta completa de cada
  jogador, as estatísticas completas do time, xG por chute com coordenadas, momentum e os lances com coordenadas.
- ✅ `espn_core.py` (conversão própria) + `EspnProvider.ingest_core/fetch_details` (cliente próprio `espn_core`, 0,35 s,
  sem cópia em disco; só ACRESCENTA o que falta — número já gravado não muda; nomes da ESPN viram os da partida;
  para depois de 5 recusas sem marcar nada). Jogo com ≥ 700 lances vira EVENTS (`service.load`: rota `espn`, nota
  sobre o acerto do passe deduzido). Escanteio = 1º passe da bandeira depois de "Corner Awarded". Momentum no formato
  da FotMob em `match_extra` (Assistente e página leem igual). Mapa de chutes "Finalizações e xG (ESPN, dados Opta)".
- ✅ Automático: `sync_recent` completa os jogos dos últimos 10 dias (até `ESPN_CORE_AUTO`=40 por vez); robô do site
  `espn_detalhes --limite 300` (`TIL_SITE_CORE`). Conferido ao vivo (Atlético-MG 0 x 2 Vasco): 1.457 lances, 96
  estatísticas novas, 28 fichas, 24 chutes com xG, 13,5 s; xG/passes batem com o oficial (acerto deduzido 82% × 88%).
- ✅ Bug da 28g: a narração gravava o nome longo do clube ("Atlético Mineiro") → o mesmo jogador em 2 linhas.
  `espn_commentary.team_resolver` (palavras em comum) + `EspnProvider.fix_narration_teams` junta o que já foi gravado.
- Sem dado na ESPN: recuperações lance a lance (só o total), pressões, dados físicos.

Rodada 28h-b (06/12/2026, 876 testes verdes; SÓ no branch de trabalho, `main` continua no 28h — regra da Mesa para a
missão do ChatGPT: revisão cruzada antes de juntar) — ASSIST-ENTITY-IDENTITY-001 (P0 da Mesa):
- Causa: `event_cleaner` encurtava o nome de registro do StatsBomb ("Damián Emiliano Martínez" → "Damián Martínez");
  o nome conhecido (`player_nickname`) fica nas ESCALAÇÕES, que não eram lidas. Agora `statsbomb.nicknames(match_id)`
  (arquivo pequeno `statsbomb_apelidos_demo.json` para os 3 jogos do pacote, cópia local ou escalação pública com
  cache) vale antes do encurtador, inclusive para lances já gravados no banco. "Dibu Martínez" (apelido) virou
  "Emiliano Martínez" (súmula da FIFA). Testes antigos esperavam o nome errado ("Damián Martínez", "Randal Muani"):
  agora "Emiliano Martínez" e "Randal Kolo" (nome publicado pelo StatsBomb). Teste novo falha no pai e passa.

Rodada 28i (07/12/2026; SÓ no branch de trabalho, revisão cruzada antes da `main`) — itens da Mesa (ChatGPT: auditoria
visual A1–A9, missão operacional, revisão da ESPN e mandato de evolução):
- ✅ SCOUT-SNAPSHOT-COMPLETENESS-001 (`src/scout/completeness.py`): idade × cobertura × estado separados; cobertura =
  jogadores com números no último ano por competição na base × no Scout (feminino/base fora, ≥ 25 jogadores, < 50% =
  faltando), medida no processo de fundo (data/processed/scout_cobertura.json); fotografia nova só substitui a atual se
  passar na validação (`snapshot.validate_candidate`, troca atômica, `meta.ultima_rejeicao`, espera 6 h); Scout com
  universo incompleto lista as competições que faltam e esconde distribuição/craques/tetos ("0 de 0" acabou).
- ✅ SIMULATION-SCOPE-001: simulação pelas chances com vitória/empate/derrota somando 100% (maiores restos), horizonte
  90 ou 120 min (sem pênaltis), "estimativa contrafactual, não é o resultado".
- ✅ ASSIST-COVERAGE-AND-INFERENCE-001: "quem criou mais perigo" em várias dimensões (`lab_ai/danger.py`: chutes, xG com
  pênalti separado, passes para chute, xA, ações e conduções na área; diz o critério e quando outro critério muda o
  líder; o que a fonte não mede fica de fora); o juiz aponta no texto o que a pergunta pediu e não foi coberto; desenho
  nominal = hipótese conferida pelos corredores do terço final.
- ✅ ESPN-CONTRACT-001: acerto de passe do time com texto em % (vinha "0.827"), porcentagem de jogador só com o próprio
  denominador (0 duelos ≠ 0%); `espn_core.repair_units` conserta o já gravado — roda SOZINHO uma vez no processo de fundo
  (`worker.run_repairs`, data/processed/reparos_feitos.json) e no início do `espn_detalhes`; contrato testado com
  respostas reais reduzidas (tests/fixtures/espn_core); cobertura competição × temporada × tipo de dado no painel de
  fontes (`espn.core_coverage`), acerto do passe dos lances marcado como INFERIDO.
- ✅ SCOUT-AFFINITY-001 (`src/scout/affinity.py`): fricção por rivalidade (direta = intensidade; já jogou no rival = 40%;
  volta ao comprador −0,15) entra na viabilidade (até −30, teto 40 com fricção ≥ 0,85) com fatores e incerteza; índice
  por regra, nunca probabilidade inventada; clube fora da tabela = "sem dado".
- ✅ P2: cartão da busca com fonte · licença · data de atualização (`license_policy.provenance_label`); Escalação diz
  adversário, data, competição, amostra e elencos (`matchday_view.fixture_context`, sem rival genérico); Rankings com
  nível da liga (aprendido × estimado), ± margem pela amostra (regra declarada) e data da avaliação.
- Não feito daqui: medição real de velocidade (só no PC), motor de nota 0–10 por função sem FotMob, fila de cobertura
  por prioridade (Brasil → Europa → América do Sul) com circuito; Rankings ficam até o Assistente ter paridade.

Rodada 28j (07/12/2026; SÓ no branch de trabalho) — revisão cruzada do ChatGPT (rev. 283, "não fazer merge ainda") e erros do PC:
- ✅ Scout caía com `NameError: votes` (Top 5/Três melhores; também na `main`) e o Comparar tinha `unit` indefinido;
  coluna "Valor" do dossiê sempre texto (avisos do Arrow). Teste estático procura nomes indefinidos nessas funções.
- ✅ Cobertura do Scout: competição com < 25 jogadores vira linha "amostra pequena" (nunca some) e impede "universo
  completo"; casamento pelo id da FotMob (`stats_json.fotmob_id` × `fotmob_id` do universo), nome só como plano B.
- ✅ Simulação: `_shares_100` devolve None com zero/NaN/infinito/negativo (antes "1% · 1% · 1%" ou erro); a linha some.
- ✅ Reparo ESPN: fração só vira porcentagem com prova pelos totais do mesmo time (certos ÷ tentados); porcentagem baixa
  legítima e linha sem totais não mudam (`sem_prova`).
- ✅ xA dos lances rotulado "xA estimado" (xG do chute que veio do passe), com nota "não é o xA oficial".
- ✅ Rivalidade: pesos documentados (docs/SCOUT_RIVALIDADE.md, escala editorial = hipótese), sem teto, desconto até 30
  pontos, nunca veto nem "Fora da realidade".
- ✅ Rankings: coluna "Faixa pela amostra (regra, não é IC)" com fórmula e "empate prático, sem teste estatístico".
- Site: a branch `site` foi montada da `main` antiga (734f36b, antes das rodadas 28f–28j) — por isso instalava xgboost/
  nvidia, sem o teto de 1 GB nem o modo de pouca memória, e o Scout caía por memória. Só se atualiza depois que o código
  chegar à `main` (aguarda a revisão cruzada) e o `site-branch.yml` for disparado de novo.

Rodada 28k (07/12/2026, 922 testes verdes) — autorização ampliada do Matheus na Mesa ("integre e publique"):
- ✅ 28h-b/28i/28j integradas na `main` pelo PR #29 (CI verde no SHA b6eb47e: scout-engine e full-regression; merge
  2ab9bd4; voltar = main em 78ebba2). Branch `site` refeita pelo `site-branch.yml` a partir de 2ab9bd4 (commit 3232009:
  requirements da nuvem sem xgboost/nvidia, modo de pouca memória, teto de 1 GB). O endereço do site no Streamlit Cloud
  não está no repositório: conferir no share.streamlit.io que ele reiniciou com o commit novo.
- ✅ Robô diário do site (06/12) trabalhou 2 h 30 e caiu no último passo com "database is locked": uma conexão do pool do
  `DataHubDB` (aberta pela recuperação dos dias perdidos) segurava a base em WAL. `db.close_pool()` +
  `site_atualizar.finalize_db` (fecha o pool, tenta de novo e, se ainda houver alguém, compacta por `VACUUM INTO` com
  conferência de integridade; diário antigo guardado à parte, nunca aplicado à cópia).
- ✅ Prova: `site-atualizar.yml` disparado à mão na main eff5f33 (run 47754247598) terminou VERDE em 2 h 32: +53 partidas,
  +73.674 linhas de estatística (ESPN temporada/resumos/narração/Opta, elencos, Transfermarkt), Rankings e Scout refeitos
  (46.381 jogadores), base e artefatos reenviados ao dataset; o fechamento da base passou de primeira.

Rodada 28l (07/12/2026, 925 testes verdes) — "o site caiu de novo na aba Scout":
- Medido no GitHub Actions com a base real do site (`site-diagnostico.yml`, manual: abre o app num navegador, mede a
  memória tela a tela e, com `passos=sim`, cada passo da preparação; não publica dado nenhum): pico de 6.257 MB contra
  ~2.700 MB do plano grátis. Causa: no site a atualização automática estava LIGADA — subia o processo de fundo
  (fotografia do Scout, Rankings, índices, sincronização) dentro do servidor da nuvem — e o pré-aquecimento carregava tudo.
- ✅ `autosync.enabled()` = False no site (`light_memory`; quem atualiza é o robô diário; `TIL_SITE_AUTO_SYNC=1` religa);
  `warmup._plan` no site só pré-carrega base + mercado do Scout (Rankings, índice e recentes abrem quando a tela pede).
  Depois: pico 2.122 MB, estável ~1,8 GB, Scout/Rankings/Assistente/Buscar/Escalação/Comparar sem erro.
- Rankings continuam no menu (a Mesa só permite tirar quando o Assistente tiver paridade).

Rodada 28m (11/12/2026, 950 testes verdes) — lista grande do usuário (reclamações com prints) + tickets P0 da Mesa:
- Sondagem na base REAL do site sem publicar dado (`scripts/sondagem_dados.py`, opção `sondagem=sim` no
  `site-diagnostico.yml`; só contagens e nomes). Escalação com Barcelona NÃO caiu no teste (11 s, 1,6 GB).
- ✅ Jogo: gols da ESPN em todas as grafias (`espn_core.norm_type`: pênalti, gol contra, "Goal - Header"…) — o gol do
  Barça × City sumia; linha do tempo canônica (`quality.canon_timeline_event`): pênalti com ⚽ e vermelho com 🟥 (era "•"
  e amarelo); Assistente junta gols de lances + linha do tempo + mapa de chutes (`reasoning.reconcile_goals`) e, com
  fonte incompleta, diz "registram só N gol(s)… não vou inventar" (era "1 gol: Raphinha 78'" num 2 × 1); "autores dos
  marcadores" = gols. Mapa de chutes: a irmã com MAIS chutes (`match_center.pick_shot_set`), aviso de mapa incompleto
  contra o total oficial e "xG não medido" no lugar de 0,00 (Grêmio × Palmeiras).
- ✅ Pré-jogo: "escancarado" só com ≥ 5 jogos de cada lado; < 3 jogos = "🔎 indício" (`matchups.sample_guard`; Cruzeiro ×
  Villa Nova com 1 jogo); previsão com 40 jogos pesados pelo tempo (o 12º vale metade, `score_probs.HALF_LIFE`); provável
  XI pela competição do próximo jogo (60% dos jogos dessa competição nos últimos 150 dias — sub-20 no Mineiro).
- ✅ Site: Rankings fora do menu (`ai_visibility.main_menu`, `TIL_MOSTRAR_RANKINGS=1` mostra), abertura sem a 2ª tela de
  carregamento, versão do site visível (arquivo `SITE_VERSION` gravado pelo `site-branch.yml`), `autosync.enabled()`
  fecha (False) no site mesmo com erro (crítica do ChatGPT), horário de Brasília em todo lugar (`src/ui/brt.py`, UTC−3,
  00:00 = "horário não confirmado").
- ✅ Competições: nomes e temporadas unificados (`src/data_hub/comp_names.py`: Champions 2004/05 = UEFA Champions League,
  "2026/2027" = "2026-27", Brazil Serie A = Brasileirão); tabela com UM jogo por confronto (`competition.league_dedupe` —
  39 jogos no Brasileirão) e o mesmo time escrito de dois jeitos numa linha; copas em "🏁 Confrontos" (ida e volta somadas,
  `knockout_ties`), formato liga/mata/misto. Painel do clube = LIGA da temporada inteira com seletor de competição
  (`team_report.team_competitions/team_ranks(comp, season)`; antes a competição do último jogo). Escudos: id oficial da
  FotMob antes da cópia local (PSG, Atleti).
- ✅ Scout: profundidade pela regra do usuário (`engine.depth_status`: profundo = 2 certezas + 1 jovem / 3 certezas / 1 + 2
  jovens; raso = 2; carente ≤ 1; todos 27+ sem jovem → prefere jovem); jovem com potencial alto vira "aposta"
  (`attributes.future_score/contract_kind`; Carrizo pot. 89 era "Não recomendado") e "nan" sumiu da ficha; clube vendedor
  na 2ª divisão +6 na viabilidade; liga do clube pelos PRÓPRIOS jogos quando o país difere (`engine._own_league`: Batioja
  no Fortaleza FC da Colômbia aparecia na Série B); apelido × nome de registro no mesmo clube com a mesma idade
  (Pedro Luccas = Pedro Morisco). Valem na próxima fotografia (robô diário refaz).
- ✅ Comparar: placar de baixo virou VEREDITO por função (`compare.compare_verdict`, pesos por família); radar explica a
  escala ao passar o mouse (`plot_config.explain_polar`, acabou o "r=100" cru); jogos do atleta = clube mostrado e maior
  fonte (`search_all.club_games`; Vitinho com 1.336 somava homônimos e fontes); clube × clube com melhor XI por posição
  REAL (`club_xi.pos_code`: G/D/M/F só no próprio setor — Kaio Jorge na lateral e Gerson na zaga acabaram) e médias de
  jogo feitas e sofridas (`compare.team_stat_means`, 24 números); encaixe por função em escala esticada (`roles.fit`).
- ✅ Fontes: subtarefas da ESPN dentro da ESPN e FotMob "🔒 fechada pela fonte" (`health.parent_source/CLOSED_SOURCES`).
- Não feito / limitação honesta: suspensão por briga e sub-20 em estadual não vêm em fonte aberta (só o vermelho e as
  escalações); Victor Hugo do Atlético-MG: o universo tem o volante de 22 anos (FotMob) e o zagueiro veterano — o de
  18 anos não aparece com clube nas fontes; desenho com e sem bola, estudo de escolas táticas e respostas mais profundas do
  Assistente ficam para a próxima rodada.

Rodada 28n (12/12/2026, 972 testes verdes) — o que faltou da lista + achados da Mesa (Issue #33):
- ✅ Mesa: FotMob FALHA FECHADA (`src/data_hub/source_flags.py`: só "1/true/sim/yes/on" liga; provider e autosync);
  robô diário com estados PUBLISHED / NO_NEW_DATA / SKIPPED_MISSING_TOKEN (saída 3, `::error::` no workflow) / FAILED
  (saída 1), resumo no GITHUB_STEP_SUMMARY e `site_estado.json` (`site_atualizar.decide_state/report_state`);
  `/healthz` diz "API respondeu (liveness)" — banco em /readyz.
- ✅ Champions 2026/27 com 0 jogos: a ESPN grava a temporada como "2026"; `comp_names.harmonize_seasons` (competição de
  ano cruzado: mês ≥ 7 = começo da temporada) na competição, busca e painel do clube.
- ✅ Jogadores com "None" (idade/país): `engine.attach_espn_identity` completa nascimento e nacionalidade pelos elencos da
  ESPN (nome + clube, só casamento único); `espn_elencos` em 31 ligas nacionais (era só Brasil/Europa principal).
  Helinho Toluca × Deportivo Toluca: "deportivo" entra em `_CITY_QUALIFIER`.
- ✅ Palacios/México: liga com poucos titulares medidos usa a colocação GLOBAL entre titulares, centrada no nível da
  própria liga (`overall.league_band`); Emirados 0,58, Catar 0,55.
- ✅ Desenho COM e SEM a bola + escolas táticas (`src/analytics/phase_structures.py`): variações do XI pelo perfil medido
  de cada titular (3-2-4-1 com lateral fixo — o mais defensivo vira 3º zagueiro, o outro ala —; saída lavolpiana
  3-1-5-1/3-1-2-3-1; lateral por dentro 2-3-5/3-2-5; meia/ponta volta à linha de 2; pontas por dentro ou 2º atacante),
  bloco sem bola (4-4-2/4-5-1/5-4-1, altura pelo PPDA aproximado), 6 escolas (posicional, gegenpressing, relacional,
  reativo, direto, atrair pressão) com assinatura nos números. Aba de identidade do time e Assistente
  (`scenarios.h_phase_shapes`: "como o X se organiza com e sem a bola?"). Tudo hipótese: sem coordenadas não há posição.
- Nota auditável (Mesa A): já existia ("De onde vem o overall" + `python -m src.tools.por_que_nota`), sem mudança.
- Não dá daqui: suspensão por briga (fonte aberta não traz), Victor Hugo de 18 anos (sem clube nas fontes), worktree do
  Codex (só no PC), testes React/celular reais.

Rodada 28o (16/12/2026, 988 testes verdes) — reclamações de 14/12 com prints (detalhe em docs/MESA_RODADA_28O.md):
- ✅ Tiro de meta contado como gol (bug da 28m: Bayern × Slavia 4 x 3, oficial 3 x 5): `quality.is_goal_text`; reparo único
  `espn_core.repair_goal_kicks` (worker `espn_tiro_de_meta_r28o` + início do `espn_detalhes`) apaga só lances/chutes
  `espn_opta` dos jogos inflados e eles são baixados de novo. Posição dos lances da ESPN pela escalação
  (`service.fill_positions_from_lineups`) — acabou "função não identificada"; `KeyError 'ofensiva'` corrigido.
- ✅ ESPN: resumo vazio guardado para sempre no cache (Cruzeiro × Internacional só com placar) → novo pedido sem cache e
  tabela `espn_summary_empty` (7 dias); fila Brasil → 5 grandes → Champions/Libertadores/Sul-Americana/Intercontinental/
  Mundial → resto, últimos 30 dias primeiro; copas nacionais, Supercopa da UEFA e Intercontinental (`fifa.intercontinental_cup`).
- ✅ Assistente: apelidos (`brain.NICKNAMES`: Dibu = Emiliano Martínez), "quem mais desarmou" = só desarmes, "quem menos
  participou defensivamente" = ações por 90, chance mais clara perdida (`h_missed_chance`), trocas num minuto
  (`h_subs_at`), perguntas longas (`lab_ai/longform.py`: relatório com itens, dois jogadores, goleiros, ranking
  defensivo por posição), xT com vírgula, rótulos variados (`clean._vary`), cartões do rival sem "Fato/Padrão".
- ✅ Escalação: Paris FC ≠ PSG (`team_alias.contradicts`), jogo já disputado fora do próximo jogo (`matchday.drop_played`),
  competições de base fora de toda consulta do time profissional (`gender.is_youth_competition` no `comp_sql`).
- ✅ Scout: verba manda (`scout.within_budget`, 120%; perfis 60/100/120%), qualidade média pesada pelos minutos
  (`squad_quality`), liga nacional vence o estadual (`engine.pick_league`). Séries A–D do ano seguinte pela tabela
  (`src/analytics/divisions.py`, página da competição). Prova fixa 232/232.
- Não feito: aba própria para a base na Escalação; idade/país da Série B depende dos elencos baixados.

Rodada 28p (18/12/2026, 1.001+ testes verdes) — o que a Mesa pediu e ainda não estava no programa:
- ✅ PR #36 do Codex integrado (casca React com /healthz, estado vazio, foco; `aggregate` do evaluation em blocos;
  CI com `web-build`); o teste novo dele falhava no CI (`KeyError: 'home'` — faltavam campos da preparação) e foi
  corrigido. CI agora testa Python 3.11 E 3.13 (o do site) e roda `npm audit` (só informa).
- ✅ Biblioteca de YAML fora de vez: `scripts/fetch_db.py` baixa pelo cliente próprio `src/tools/hf_http.py` (antes
  importava huggingface_hub, que puxa a biblioteca proibida). Se o `pip` do PC reclamar: `pip uninstall huggingface_hub`.
- ✅ Robô do site: manifesto de FRESCOR E COBERTURA em todo estado final (`site_atualizar.coverage_manifest`): por fonte
  (partidas, última) e por competição (última partida, jogos nos últimos 30 dias, quantos com estatísticas, números por
  jogador e lances), etapas ok/falhou, partidas novas, idade do Scout — no resumo do GitHub Actions e no site_estado.json.
- ✅ API: política por rota (`apps/api/policy.py` + `docs/API_POLITICA.md`); teste falha se aparecer rota sem decisão e
  confere 401 nas pesadas com `TIL_API_PRIVADA=1` (padrão continua aberto — decisão do dono).
- ✅ `docs/RECONCILIACAO_PRS.md`: cada PR aberto contra a main (#28 e #23 já estão dentro; #25/#26 só documentos e um
  workflow que não deve entrar; cadeia #2–#7 é história paralela de 17/11; #1: a validação de entrada da rede de perigo
  foi trazida — rótulo não binário, otimizador desconhecido, tamanhos diferentes). Nenhum PR fechado (decisão do dono).
- ✅ Pandas 4: `.at` em coluna nova (vira erro no pandas 4) corrigido no elenco da Escalação e no Scout; a suíte roda
  com `-W error::pandas.errors.Pandas4Warning` verde; `Timestamp.utcnow` saiu do teste; colunas do peso no tempo do Scout
  num bloco só (aviso de DataFrame fragmentado).
- ✅ Documentos: STATUS_DA_MIGRACAO reescrito (Streamlit é a referência, React é casca), COBERTURA.md e
  PLANO_PUBLICACAO.md marcados como fotografia/histórico (canônico: PUBLICAR_SITE.md), CHEGAR_EM_CASA.md com versão curta.
- Não feito: aba própria para a base na Escalação; paridade do React; RLS do Supabase (só o dono).

Rodada 28q (18/12/2026, 1.006 testes verdes) — auditoria crítica rodando o app de verdade (navegador em cada tela):
- ✅ App inteiro caía com erro cru quando o banco existia pequeno (`fetch_db.ensure_database`): agora usa o banco como
  está (nada é baixado nem trocado) e, se mesmo assim não der, a tela explica o que rodar (`context.get_service`).
- ✅ Link colado à mão sem o "v" (`/jogo?match_id=…`, `/time?name=…`) abria a tela vazia — `nav.sync_url` completa.
- ✅ Nome do time em português também no cabeçalho do jogo e na linha dos pênaltis (era "France" × placar "França").
- ✅ Painel de fontes: fonte com partidas na base e sem registro de sincronização = "📦 dados na base" (não "nunca").
- ✅ Assistente: "qual foi o xG de cada time?" (posse, escanteios, faltas, amarelos, chutes no gol, grandes chances)
  responde o número pedido na 1ª linha (`themes.direct_team_metrics`), antes da comparação geral.
- Conferido sem erro: Buscar, Escalação, Scout, Rankings, Comparar, jogo (todas as seções e lados), time, jogador,
  competição, Dados, Bastidores e 7 perguntas no Assistente (0 exceções). Base de dev pequena: Scout/Escalação sem dados.

Rodada 28r (18/12/2026, 1.020 testes verdes) — números da ESPN sumiam do Scout/Rankings/página do jogador:
- ✅ CAUSA GRANDE: os números por jogador do resumo da ESPN chegavam SEM minutos (o Scout, os Rankings e as avaliações
  filtram minutos > 0 → os atletas sumiam). `src/data_hub/minutes.py`: minutos pela súmula (titular do início até a troca
  ou vermelho; quem entra, do minuto da troca, mínimo 1; banco = 0; acréscimos não contam; 120 com prorrogação). O resumo
  novo já grava; `python -m src.data_hub.minutes` completa a base inteira (só linhas vazias, idempotente; worker
  `espn_minutos_sumula_r28r`, passo 9b do `atualizar_tudo.ps1`, robô do site). A ficha Opta (`espn_detalhes`) substitui a
  estimativa pelo minuto exato. Base de teste (Brasileirão real ESPN): Scout 112 → 484 jogadores, Rankings 326 → 618.
- ✅ Narração com nome por extenso ("Kaio Pantaleão") × escalação ("Kaio") virava 2 linhas: `espn_commentary.player_resolver`
  (candidato único; apelido não é adivinhado) no resumo novo e `repair_names` no que já está gravado (chutes junto).
- ✅ Posições da ESPN no Scout (F, CM-L, CF-R, CD, SW…) passam por `positions.classify` antes da moda — quem só tinha
  esses códigos era descartado do universo (Alan Patrick, Arthur Cabral, Andreas Pereira).
- ✅ Página do jogador: o índice só lia números por jogador da FotMob → todo atleta só com jogos ESPN abria "Jogador sem
  dados na base". Agora todas as fontes (rótulo "ESPN (estatísticas)").
- ✅ Assistente em jogo ESPN: "quem jogou melhor?" dizia "a fonte não traz números individuais" (falso) → diz que não há
  nota e mostra participação em gol/chute no alvo com o critério escrito; "pior em campo" recusa com honestidade;
  "quantos minutos o X jogou?" responde pela súmula (antes falava de finalizações).
- ✅ Escalação: FotMob fechada não dispara mais "baixando em segundo plano" eterno; Scout: verba 0 explicada como
  desconhecida (não corta por preço), "Valor do elenco" sem "Sem refer…"; painel do clube diz de quantos jogos saem os
  líderes ("4 gols em 19 jogos"); "abaixo do nível DO Brasileirão"; `atualizar_tudo.ps1` troca os passos FotMob (fechada)
  por ESPN (temporada, elencos, resumos, narração, detalhes Opta, minutos); chaves repetidas em dicionários removidas.

Rodada 28s (18/12/2026, 1.028 testes verdes) — "o app está extremamente lento e não carrega nada nunca":
- Medição com a base REAL no GitHub Actions (`site-diagnostico.yml`, ferramenta corrigida: antes esperava o menu lateral
  escondido e dava "início 728 s" e "5 s em toda tela" falsos; agora mede abrir, clicar e lista as partes lentas):
  abertura do zero 34 s (download incluso), telas 1,5–4 s, clique 0,4 s, memória 1,4–2,3 GB.
- ✅ Site: o download da base (~650 MB) rodava DENTRO da tela de quem entrou primeiro — recarregar a página interrompia
  e recomeçava do zero, e a 2ª aba achava a trava, seguia SEM base e marcava o site como pronto (app vazio até o servidor
  reiniciar). Agora é uma thread do servidor (`baixar_nucleo._boot_start`), toda aba espera a mesma, erro mostra
  "Tentar de novo"; começa já na tela de senha (`prefetch`); trava de processo morto é retomada na hora (`_Lock`).
- ✅ Site sempre acordado: `site-acordado.yml` visita a cada 6 h (`scripts/manter_site_acordado.py`, só a tela de
  entrada). Como o processo quase não reinicia mais, a versão nova do robô diário entra AO VIVO com o site parado há
  15 min (`baixar_nucleo.live_promote`: ponteiro, conexões, catálogo e caches; o arquivo antigo sai no próximo início).
- ✅ PC: o reparo da 28r (minutos pela súmula + nomes da narração) rodava a base inteira numa transação só, assim que o
  app abria — a trava de escrita ficava presa por muitos minutos e o arquivo de escrita do SQLite inchava (toda leitura
  lenta). Agora grava em lotes (`commit_every`), espera a tela parada antes e entre os lotes (`activity.wait_idle`);
  `python -m src.data_hub.minutes` também grava aos poucos.

Rodada 28t (18/12/2026, 1.103 testes verdes, prova fixa 232/232) — auditoria TIL-001…024 (missão principal; matriz completa em docs/MESA_RODADA_28T.md):
- ✅ TIL-001: tabela do PAINEL DO CLUBE com 32–34 jogos — `team_report.team_ranks` cortava as 1.500 linhas mais recentes
  antes de juntar as fontes (Brasileirão 2026 = 1.787 linhas de 5 fontes). Sem corte: 38 jogos.
- ✅ TIL-010: gols esperados entre níveis diferentes (Cruzeiro × Villa Nova, 4,48) — sem competição em comum, metade do
  desvio de cada força + aviso; backtest fora da amostra na base real (Brier 0,603 × 0,642 do ingênuo) na tela.
- ✅ TIL-011/017/019: `docs/COBERTURA.md` e `data/perf.jsonl` não são mais reescritos/versionados (o `git pull` abortava e o
  script seguia com código velho — por isso "No module minutes"); script PARA com "CÓDIGO NÃO ATUALIZADO"; etapas com
  estado COM DADOS / SEM NOVIDADES / DESATIVADO / BLOQUEADO / FALHOU.
- ✅ TIL-012: testes usam base temporária (um teste abria a base de 19 GB e esperava a trava). TIL-013: moda do Scout
  vetorizada (2×). TIL-014: cache em disco com balde de 6 h.
- ✅ TIL-006/007/008: janela com datas e "não é a temporada", disponibilidade explícita, aviso quando o XI contraria a chance
  de começar, lesão com retorno vencido sai (`src/squad/injury_status.py`).
- ✅ TIL-009/022/024: plano "Sem a bola" com o sujeito certo, sem ação coletiva como pessoa, sem instrução de pé
  desconhecido, "—" no lugar da nota inventada "40*".
- ✅ TIL-002/023: histórico do clube rotulado como histórico; posse sempre com a janela. TIL-018/020: métricas do
  classificador e validação dos Rankings explicadas (Spearman-Brown, limítrofes 35–40%).
- ✅ Carga recente (`src/squad/load.py`): minutos nos últimos 7 dias + descanso, no porquê da Escalação (estimativa).
- Aberto: TIL-003/004/005 (campinho, layout do plano, abas — decisão de produto), TIL-015/016/021 parciais.
- A Mesa (Google Doc) não pôde ser editada desta sessão (`canEdit: false`): conteúdo em docs/MESA_RODADA_28T.md.

Rodada 28u (21/12/2026, 1.121 testes verdes com os 4 PRs juntos, prova fixa 232/232) — seção 18 da Mesa (respostas às
18 perguntas em docs/MESA_RODADA_28U.md). PRs em RASCUNHO, sem merge (a Mesa exige aprovação humana):
- #45 TIL-DATA-037: cada cartão de Dados & Fontes com a SUA proveniência (`catalog.overview_kpis`; antes os 5 repetiam
  a do total); boxscore e placar em cartões separados. Prints antes/depois em docs/evidencias/r28u.
- #46 TIL-SEC-044: commit do PR #44 (senha antes do `prefetch`) + testes (ordem no código, visitante não baixa, uma
  preparação por servidor). Efeito: o robô que mantém o site acordado não baixa mais a base antes do login.
- #47 TIL-FUT-047/049/050: campo neutro na previsão (padrão na final), ida pela competição canônica, massa fora do
  0–7 avisada, pênaltis 50/50 como premissa, "Previsão-base"; painel 🔋 Carga e recuperação no pré-jogo (camada à
  parte, jogos sem minutos ditos); próximos jogos do clube em Brasília (o "CET-1" saiu).
- #48 TIL-SCOUT-058: `engine.SCOUT_WEIGHTS/score_parts` — pedaços da nota da indicação com peso e "sem dado — valor
  neutro" (qualidade 48, urgência 50), dossiê "🧮 Como a nota da indicação foi feita", `weight_sensitivity` (28v: só no código, `final_weight_sensitivity`; não aparece na tela). Ordem igual.
- Pendente: confiabilidade por liga (047b), nota 40 no melhor XI (060 — resolvido na 28v), cenários what-if (046/048), isolamento de
  cache (064), matriz de rotas (065).

Rodada 28v (22/12/2026, 1.359 testes verdes, CI verde no 6ab9e11, prova fixa 232/232, React 42/42) — seções 19 e 20 da Mesa e Issue #33,
com 8 especialistas em paralelo + revisor crítico; tudo no ramo `claude/r28v-integracao` (PR #50, rascunho, SEM merge):
- Integração: main + PRs #43–#49 num SHA só (TIL-CI-083). Relatórios por área em `docs/r28v/*.md`; resumo e matriz em
  `docs/MESA_RODADA_28V.md`.
- Pré-jogo: carga até a véspera do jogo, minutos ausentes = "inconclusivo", escopo declarado, partida canônica (mesmo jogo
  de 2 fontes conta 1; 2 jogos no mesmo dia ficam 2; apelidos do rival pela `team_alias`); fase/rodada com método e
  confiança (Champions fase de liga não vira mata-mata), ida não presumida 0 x 0 (ida informada à mão rotulada), mapa
  0–7 + chance de 8+, mando em 3 estados, data de corte e N por time.
- Scout: urgência 0 = 0, status de cada parte da nota (medido/estimado/neutro/indisponível), conta fecha com os ajustes
  (`score_ajustes`), `qualidade_desempenho` sem mercado (nota oficial intacta), SCOUT.md descreve a nota híbrida, seleção de
  base = contagem (não percentil), voto não dá nota a quem não tem; `scripts/scout_performance_only.py` (rodar no PC).
- Assistente: o verificador confere o TEXTO FINAL exibido (depois de cérebro/juiz/voz/limpeza); estados nao_aplicavel/
  sem_evidencia/conferido/parcial/degradado/falhou; falha = números saem do texto; famílias novas (%, xG/xT/xA/xGOT, nota ×
  probabilidade, por 90); API `/ai/lab/ask` devolve `n_facts: null` ("não instrumentado") em vez de 0.
- Segurança/API: `TIL_API_FONTES=todas` exige login (fail-closed; sobe recusando sem autenticação), cadastro com freio por
  origem e mensagem genérica, teste do gate REAL pelo app.py; `/matches` com cursor/`next_cursor`/`has_more`, busca `q`/
  `team`/`competition`, envelope de erro com `request_id`, `/readyz` com estados.
- Dados: ausente ≠ zero na Escalação (cartões da FotMob lidos), melhor XI sem nota 40 inventada, pesos do `lab_rating` numa
  constante, divergência que sumiu = "resolvida" (histórico mantido), Dados & Fontes com registros × partidas únicas.
- Tático (caso Barcelona × Espanyol): "medido em X de Y jogos", régua da competição, agrupamento por id/clube, mediana
  rotulada, duelo no chão só com o dado, sem "linha alta"/"volante não encurta" sem prova, composição de gols = indício,
  prioridade do sinal (não gravidade), uma ficha por jogador, campo compacto + cartões em grade (prints em
  docs/evidencias/r28v, com dados fictícios).
- React: "carregar mais" (cursor/offset), selo base pronta × servidor vivo, demonstrações só por clique, erros tipados,
  validação do JSON, atribuição e ficha completa dos modelos, Vitest no CI.
- Operação: monitor do site por rota/estado/SHA; estado dos trabalhos em JSON (reinício = "interrompido");
  `block_transition` 145× mais rápido com resultado idêntico; telemetria PostHog desligada por padrão (catálogo fechado,
  sem texto/e-mail); `docs/RUNBOOK_DEPLOY.md`, `docs/TELEMETRIA.md`.
- Site: o código publicado abre todas as telas com a base real (diagnóstico 22/12: 1,6 s por tela, pico 1,75 GB); o
  endereço responde 303 para o login do Streamlit = app PRIVADO na conta do Streamlit (decisão do dono, não defeito).
- Não atacados nesta rodada: ACCESS-087, ARCH-118, QA-120/121/122, UX-084/115/116/117; parciais: GUARD-093 (de quem é o
  número), AI-094 (fatos do cérebro), OPS-110 (checkpoint), ID-100 (núcleo de nome no Scout), 047b.

Rodada 29 (22/12/2026, 1.373 testes verdes; ramo `claude/r29-fontes` do Agente 06, SEM merge) — fontes, matriz de cobertura e tracking (relatório docs/r29/fontes.md):
- ✅ `src/data_hub/coverage_matrix.py`: Fonte × País × Competição × Temporada × Tipo (resultados, escalações, eventos,
  individuais, coletivas, tracking, físico; mercado e contratos pelo lake do Transfermarkt), completo ≥ 90% / parcial com
  % / ausente, um GROUP BY com EXISTS por índice (300 mil jogos em ~6 s, guardado por versão). Jogo só com placar conta só
  em Resultados. Aba "🗺️ Matriz de cobertura" em Dados & Fontes (filtros país/competição/fonte, legenda), monta só aberta.
- ✅ `src/data_hub/provenance.py`: classes oficial/licenciado/público/estimado/inferido/simulado/ausente/desatualizado
  (license_policy + registry.official + SIMULATED + método gravado + freshness); legenda no mapa de chutes e nos números
  por jogador.
- ✅ `src/data_hub/source_registry.py` + `docs/TIL_DATA_SOURCE_REGISTRY.md`: registro completo por fonte.
- ✅ SkillCorner Open Data (MIT, ATTRIB): `src/data_hub/sources/skillcorner.py`, `--only skillcorner` ou
  `python -m src.data_hub.sources.skillcorner --limite 10` (~90 MB por jogo, apagado depois): placar, escalação, minutos,
  físico CALCULADO do tracking (distância, alta intensidade, sprints, velocidade máx. — estimativa), posse pelos quadros,
  tabelas `match_tracking` e `match_tracking_frames` (1 quadro/s, metros). Metrica = HOLD (sem licença declarada).

Rodada 29 (22/12/2026, 1.505 testes verdes, prova fixa 232/232, React 42/42) — "missão mundial" da Mesa (6
especialistas em worktrees + auditor adversarial + integração; PR #50 juntado à `main` em c249b09; rodada no PR #51):
- ✅ Motor de contratações `src/recruitment/` (aba 🎯 Recrutamento no Scout): diagnóstico por posição e FUNÇÃO
  (`needs.py`, catálogo de `roles.py`), perfil editável, 4 dimensões independentes com confiança própria
  (`dimensions.py`), índice com decomposição, pesos por objetivo (EDITORIAIS) e sensibilidade ±25% (`decide.py`),
  preço em faixa rotulada ≠ valor de mercado, salário e aceitação "indeterminados", 5 alternativas (`alternatives.py`).
  Votos 👍/👎 NÃO mexem mais na nota nem na ordem (`engine.apply_votes` = nota humana separada).
- ✅ Validação fora da amostra `src/validation/backtest.py` (`site-diagnostico.yml` com `validacao=sim` usa a base
  CHEIA): nota do laboratório antecipa (ρ 0,29 nota futura / 0,33 produção), ganha de "só minutos"; a nota externa
  do ano anterior prevê melhor a nota futura; em contratações os minutos de antes preveem melhor quem vira titular
  (AUC 0,64 × 0,59). Resultados em docs/TIL_MODEL_VALIDATION.md §6.1. Overall NÃO mudou.
- ✅ Fontes: `coverage_matrix.py` (aba 🗺️ em Dados & Fontes), `provenance.py`, `source_registry.py`
  (docs/TIL_DATA_SOURCE_REGISTRY.md), conector SkillCorner Open Data (tracking, MIT com crédito, faixa 13B).
- ✅ Autonomia `src/ops/` (níveis 1–3: disjuntor de fonte, alertas, fila de duplicatas, selo de calibração;
  data/ops/atuacoes.jsonl), painel 🩺 em Bastidores › Sistema, vigia diário `til-vigia.yml` + `scripts/vigia.py`.
- ✅ Vitrine pública (`TIL_VITRINE=1`, padrão desligado): Início, Academia, Cobertura, Demonstração sem login; resto
  atrás do login; anônimo nunca prepara a base; lê só `public/vitrine_publica.json` (gerado na base real por
  `site-diagnostico.yml` com `vitrine=sim`). Menu por produtos (`src/ui/products.py`).
- ✅ Carga em 5 camadas (`load.readiness`), pós-jogo (`src/analytics/postmatch.py`), perfil do rival em 5 perguntas
  (`opponent_profile.py`, como reage atrás).
- ✅ Auditoria adversarial (docs/r29/auditoria.md): 7 falhas achadas e corrigidas com teste de regressão.
- Documentos: TIL_MASTER_ROADMAP, TIL_GLOBAL_AUDIT, TIL_RELEASE_READINESS, TIL_AGENT_WORKLOG, TIL_RECRUITMENT_ENGINE,
  TIL_MODEL_VALIDATION, TIL_DATA_SOURCE_REGISTRY, TIL_AUTONOMY_AND_MONITORING, TIL_SECURITY_AND_PRIVACY,
  TIL_COMMERCIAL_STRATEGY; relatórios em docs/r29/.
- Do dono: ligar a vitrine (Secrets `TIL_VITRINE="1"`) e tornar o app público no share.streamlit.io.

Rodada 30 (24/12/2026, 1.526 testes verdes, prova fixa 232/232) — menu de volta e elenco que conhece o clube
(relatório em docs/TIL_SQUAD_INTELLIGENCE.md):
- ✅ Menu do topo simples de novo: Escalação · Scout · Chat · Buscar · Comparar (`app.MENU_ORDER/MENU_LABELS`; o menu
  "por produtos" da rodada 29 saiu do topo; `src/ui/products.py` fica para a vitrine).
- ✅ Raio-X do elenco (`src/recruitment/squad_intel.py`, Scout › 🩻 Raio-X e reforços, aba padrão): situação A estrutural /
  B melhoria / C oportunidade / D sem necessidade por posição, com papéis (titular, reserva, 3ª opção, jovem), quem pode
  sair, contrato, queda nos jogos grandes (evaluations.parquet), característica-chave ausente e o que o reforço precisa ser.
- ✅ Registro de mercado com status (`src/recruitment/market_intel.py`, tabela `til_market_notes`, aba 📰 Mercado e
  contratos): oficial/confirmado/cadastro/observado/reportado/informado/rumor, histórico, finanças do clube (restrita/
  normal/forte). Notas da conversa entram como "informado por você" (Corinthians, Palmeiras, Fagner, William, Kauã
  Moraes, Jonathan Jesus, Vitinho, Arana, Joaquim, Dodô) — não conferidas em fonte, editáveis.
- ✅ Reforços por faixa (`src/recruitment/opportunities.py`): sem custo / barato / jovem / pronto / acima da verba; nunca pior
  que o atual (salvo jovem de potencial), característica "melhor" só com números dos dois lados, rival direto e ídolo de
  rival fora com o motivo, "já jogou no clube" marcado.
- ✅ Equipe de agentes (`src/intelligence/agents/`): Coordenador, Elenco, Mercado, Scout, Tático, Desempenho, Fiscalizador,
  Auditor num quadro de mensagens com evidência, vetos e divergências visíveis, impressão digital e registro em
  data/learning/agent_traces.jsonl; no Chat ("que lateral o Cruzeiro deveria contratar?", "por que?", "mais barato?") e
  na aba Raio-X. Validação na base real: `site-diagnostico.yml` com `raio_x=sim` (`scripts/raio_x_clubes.py`).
- ✅ Relatório do olheiro (`src/scout/player_report.py`, página do jogador): liga, nacionalidade+idade, mundo e evolução;
  rótulo só com prova (P90 liga/país, P75 mundo, "elite mundial" só P95 em liga de nível ≥ 0,70).
- Limites: sem fonte aberta de transferências em tempo real, salário ou vontade do atleta; "Calma Moraes" lido como Kauã Moraes.

Rodada 31 (24/12/2026, 1.540 testes verdes, prova fixa 232/232) — "por que não o X?", scout reverso, 2 vagas de zagueiro:
- ✅ Chat: "e o Vitinho?"/"por que não o X?" aplica a MESMA régua da lista a um nome (`opportunities.explain`) e diz a 1ª
  regra que barra (ídolo/rival primeiro, posição, nota, idade, preço, mercado, nível com o número que faltou, veto do
  Fiscalizador pelo nome completo) ou a faixa em que ele entraria; homônimos pela posição e pelas notas, mesma pessoa
  em duas fontes vira uma, ambíguo lista as opções (`find_named`).
- ✅ Scout reverso (`src/recruitment/reverse.py`): "onde o X encaixaria?" no Chat e "🧭 Onde ele seria reforço" na
  página do jogador — ganho na posição, patamar do elenco, rival, fluxo do mercado, dinheiro estimado pela folha de valores.
- ✅ Zagueiro com 2 vagas (`squad_intel.STARTERS`): régua = titular mais fraco que fica. Jovem já no nível do titular =
  pronto/rótulo próprio; perfil diferente (+2 e melhor em 2+ características) = pronto.
- Base real: Vitinho 78 × William 74 sem característica acima dos atuais → não passa (situação C); Dodô passa como sem
  custo; Coronel 70/Palacios 73 abaixo do 2º titular (76); Kaiki cabe em 153 clubes. Detalhe em TIL_SQUAD_INTELLIGENCE §9.

Rodada 34 (24–26/12/2026, 2.371 testes verdes, prova fixa 232/232; ramo `claude/r34-excelencia`, PR #52 em rascunho,
SEM merge; relatório docs/RODADA_34_RELATORIO.md e, com os números que valem, docs/RODADA_34_TERCEIRA_CONFERENCIA.md;
código testado em 72be1ac; 2ª revisão do ChatGPT PENDENTE — não dizer que o G10 está aprovado):
- ✅ "Equipe de agentes" virou "etapas de conferência" (regras fixas em sequência, não IAs): contrato e tempo por etapa
  (`team.STEPS`); achou 2 falhas caladas (Auditor com ganho desconhecido; varredura sem `potencial` → 0 nomes).
- ✅ Abas do Understat só com dado guardado (`src/ui/understat_tabs.py`); aba "📈 Temporada (xG)" do clube volta com o
  xG da ESPN/Opta e FotMob guardada (`club_xg_base`); `match_picker.py` removido.
- ✅ Âncora das notas 23–47× mais rápida com resultado idêntico; Raio-X 1ª pergunta 49 → 35 s em processo frio (16 s
  são o download), outros clubes ~5 s.
- ✅ Chat: "e para a lateral esquerda?/e até 3 milhões?" refaz o último pedido trocando só o filtro (`query.refine`);
  "e se eu mudar para 4-2-3-1?" refaz o raio-X no desenho (`squad_intel.formation_plan`, `xray(starters=)`,
  `team.formation_answer`); "mais de X anos" passa a valer.
- ✅ Raio-X: ♻️ redundância (`squad_intel.surplus`) e ⏳ planejamento de 3 temporadas (`succession`, titular aos 33).
- ✅ Pré-jogo: as 3 leituras do rival viram a aba "🔍 Rival" com seletor (8 → 5 abas).
- ✅ Os 4 motores do Scout (`motores=sim`, `scripts/motores_scout.py`, base CHEIA e comprador completo; as baterias até
  c772001 usavam a base reduzida e não valem): na tela 0–43 nomes em comum em ~300; com os MESMOS jogadores e filtros
  (`src/validation/engine_compare.py`) 19–53% do top 5, 3–12× o sorteio; o que sobra é critério, não erro. Núcleo canônico
  `src/recruitment/core.py` EXPERIMENTAL, só com `TIL_SCOUT_NUCLEO=1` — **continua desligado: a régua dele não supera
  "jogou mais minutos que o titular"** (contratações reais do Transfermarkt, corte na data exata, controles, 5.000 sorteios).
- ✅ Validação (`validacao=sim`, `src/validation/`): `backtest.py`, `contexts.py` (qual previsor acerta mais por função,
  idade, liga, valor, com Holm), `gates.py` (porta de entrada de cada motor em contratações reais), `minutes_check.py`
  (minutos conferidos com as aparições do Transfermarkt), `ratings_compare.py` (`sondagem=notas`: notas antes × depois).
- ✅ Uma partida, um clube e um atleta por vez (`src/data_hub/same_match.py`, `match_sides.py`): a mesma partida em duas
  fontes conta 1×, reconhecida pelos atletas; nome único do clube, da temporada e do atleta ("Andy" × "Andrew Robertson"),
  com veto se os dois nomes estão na mesma relação ou no mesmo elenco (`Lists`). NUNCA ligar atleta ao time pela grafia do clube.
- ✅ Notas mudam quando este ramo entrar: posição da ESPN lida (`engine.espn_positions`), cobertura por PARTIDA
  (`scout/measured.py`; ausente ≠ zero), por 90 só nos minutos medidos, segunda divisão com nível próprio
  (`evaluation.second_division`), homônimos sem minutos em dobro. Tamanho medido na terceira conferência, item 7.
- ✅ Empates com ordem declarada (`src/scout/ordering.py::rank_by`): sem isso a lista mudava de computador para computador.
  Jogador do próprio clube nunca é sugerido (`src/scout/ownership.py`).
- ✅ xG do clube: partidas de mesmo dia, rival, mando e placar em competições diferentes ficam separadas; "possível
  excedente"/"alerta de planejamento" no lugar de certezas sobre o elenco.
- ✅ Missão forense (docs/RODADA_34_AUDITORIA_FORENSE.md): a regressão 27→568 repetidas / 89→659 notas perdidas vinha do `91a42d9` + regra antiga de `identity_sanity`; no código final 24 / 82, e a fotografia nova é recusada se a
  identidade criar linhas demais. Os pesos trocavam sozinhos (P1-07): resolvido na missão final.
- ✅ **Missão final (26/12/2026; docs/MISSAO_FINAL_ENTREGA.md):** pesos da nota FIXOS por decisão do dono — 60% mercado, 10% desempenho, 20% notas dos
  jogos, 10% nível — em `src/scout/note_method.py` (`VERSION`; mudar exige versão nova, motivo em `HISTORY` e teste). A calibragem só audita, NUNCA troca.
  Falta de dado sai da conta (peso real por atleta em `ovr_peso_*`); painel "A nota por dentro" separa nota, campo e mercado. Fase boa não passa da
  referência do dono. Porte do clube = `clube_valor_soma_eur` (fora da nota). Sugestões mostradas ficam em data/learning/scout_sugestoes.jsonl
  (`suggestion_log`). `backup_local --conferir/--restaurar`. Fotografia v34 (`scout_v34`). Aberta só a P1-01 (piso de quem não tem valor) — decisão do dono.
- Conferido (`sondagem=34`): Ferran Torres no PSG e Álex Jiménez na Fiorentina são transferências na base (ESPN/FotMob),
  não erro.

Rodada 35 (29/12/2026; ramo `claude/r34-pesos-fixos`, SEM merge; resposta à Mesa em docs/RODADA_35_RESPOSTA.md):
- ✅ Contrato de estados do robô do site e da sincronização: códigos 0 dado · 3 sem novidades · 4 bloqueada · 5 desativada · 6 Scout recusado · 9 com erros acima de 5% dos pedidos · 1 falha
  (por comando, nunca gerais); JSON por fonte (`TIL_SYNC_ESTADO`); estados finais PUBLISHED_PARTIAL e PARTIAL; toda etapa entra no relatório.
- ✅ Versões exatas do CI e do robô em `constraints/` (o PC e o site continuam no requirements.txt).

Pendente / limitações honestas:
- Espanhol trava e páginas não traduzem inteiras (usuário pediu para deixar para depois).
- "Prováveis escalações por notícia" não existe em fonte aberta acessível: a provável vem dos últimos jogos; a oficial
  a ESPN publica ~1 h antes. Acúmulo de amarelos não é calculado (só vermelho no último jogo).
- Estaduais além de SP/RJ/MG/RS, Série D, feminino e base: fora da ESPN; avaliar football-data.org (responde daqui),
  OpenLigaDB (responde), RSSSF.
- F5/F6/F7 parciais; recalibrar `EXPECTED_PER90`; conferir no PC Understat e os experimentos B/A/C/D.

## 8. Ao final de cada sessão

Diga em poucas linhas o que mudou, quais comandos o usuário deve rodar (só os necessários) e o que ficou pendente.
Atualize a seção 6 e a seção 7 deste arquivo quando algo for baixado ou concluído.
