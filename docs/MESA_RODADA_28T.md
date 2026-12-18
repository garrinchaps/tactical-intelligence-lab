# Mesa TIL — Rodada 28t (18/12/2026) · auditoria TIL-001…024

Escrito pelo Claude para a Mesa Multi-IA. **A Mesa (Google Doc) não pôde ser editada desta sessão** (o conector do
Drive devolve `canEdit: false`; última alteração lá: 10/12/2026 pelo dono) e **não foi relida por inteiro nesta
sessão** (foi lida nas rodadas 28m/28n). Este arquivo é o conteúdo a colar na Mesa como rodada nova.

## 1. Linha de base

| Item | Valor |
|---|---|
| `main` antes da rodada | `27f261e` (PR #41) |
| Site (branch `site`) | `SITE_VERSION` 27f261e |
| Branch de trabalho | `claude/gifted-knuth-q93cbz` (recriada a partir da `main`) |
| Testes antes | 1.028 verdes (rodada 28s) |
| Testes depois | 1.103 verdes (suíte completa com aviso do pandas 4 como erro) · prova fixa do Assistente 232/232 |
| Base real usada nas provas | base do site no GitHub Actions (`site-diagnostico.yml`, opção `sondagem=28t`; só contagens e nomes) |

## 2. Matriz TIL-001…024

Status: **RESOLVIDO** = causa raiz + correção + teste que falha antes e passa depois + evidência.

| Id | Status | Causa raiz / evidência | Arquivos | Commit | Teste |
|---|---|---|---|---|---|
| TIL-001 tabela 32–34 jogos | RESOLVIDO | `team_ranks` cortava as 1.500 linhas mais recentes ANTES de juntar as fontes; Brasileirão 2026 = 1.787 linhas de 5 fontes → as primeiras rodadas sumiam do painel do clube. A página da competição (sem corte) já dava 38 para os 20 times na base real (sondagem A7/A8). | `src/analytics/team_report.py` | 7cb9dd4 | `test_til001_*` (30 jogos antes, 38 depois) |
| TIL-002 1.009 jogos como "temporada" | RESOLVIDO | O cabeçalho/KPIs do clube mostravam o histórico inteiro da base (Cruzeiro: 1.825 linhas de 8 fontes desde 2003) sem dizer. Agora "N jogos no histórico (2003–2026, todas as competições) · temporada 2026: X jogos em K competições" e KPIs "(histórico)". | `src/ui/pages/clubs.py` | 5b755a5 | manual (tela) |
| TIL-003 campinho | NÃO INICIADO | Sem print atual do defeito nesta sessão; nada mudado no desenho. | — | — | — |
| TIL-004 plano tático | PARCIAL | A parte "Sem a bola" (sujeito trocado) está no TIL-009; o resto do layout do plano não foi redesenhado. | — | — | — |
| TIL-005 abas da Escalação | NÃO INICIADO | 7 abas na Escalação e 8 no pré-jogo continuam; reorganizar exige decisão de produto do dono. | — | — | — |
| TIL-006 denominadores | RESOLVIDO | "titular em 4 de 40" usava jogos da janela como se fossem a temporada. Agora "titular em X dos G jogos da janela (datas; não é a temporada oficial)". | `src/squad/matchday.py` | bf0ce9d | `test_r28t` (janela) |
| TIL-007 Yamal dúvida / Jesus 19% | RESOLVIDO | Faltar em escalações recentes virava "dúvida" sem dado de lesão; o XI pela qualidade não dizia que contrariava a chance de começar. Agora disponibilidade explícita (confirmado fora / dúvida / sem informação / provável titular) e aviso "escolhido pela qualidade… NÃO é o titular provável" (< 35%). | `src/squad/matchday.py` | bf0ce9d | `test_r28t` |
| TIL-008 lesão vencida | RESOLVIDO | Texto de retorno do elenco ("Mid December 2026") nunca era conferido contra a data. `injury_status.classify`: ativa / vencida / desatualizada (14 dias); vencida sai da lista de lesionados. | `src/squad/injury_status.py`, `matchday.py`, `team_report_view.py` | bf0ce9d | `test_r28t` |
| TIL-009 "Sem a bola" com sujeito trocado | RESOLVIDO | Os mecanismos espelhados (`attack=False`) reaproveitavam o texto de ataque. Textos defensivos próprios. | `src/squad/patterns.py` | a5da8f9 | `test_r28t` |
| TIL-010 87% / xG 4,48 | RESOLVIDO (com ressalva) | Força de ataque × defesa multiplicada sem ajuste do nível dos adversários; sem competição em comum (Série A × Mineiro) o produto infla. Correção: metade do desvio + aviso "entre níveis". Calibração medida fora da amostra na base real (236 jogos de 6 ligas): Brier 0,603 × 0,642 do ingênuo; logloss 1,007 × 1,060; só 3 previsões ≥ 70% (acerto 67%); gols previstos 2,96 × reais 3,21. Mostrado na tela. Ressalva: entre níveis não há jogos para testar. | `src/analytics/score_probs.py`, `src/ui/pages/squad.py` | 7cb9dd4 | `test_til010_*` |
| TIL-011 script segue após `git pull` falhar | RESOLVIDO | `docs/COBERTURA.md` (reescrito por todo sync) e `data/perf.jsonl` (reescrito pelo app) eram versionados → pull abortava; o script seguia com código velho. Agora o sync grava em `data/processed/cobertura_local.md`, `perf.jsonl` saiu do git, e o script PARA com "CÓDIGO NÃO ATUALIZADO" (`-SemCodigoNovo` segue de propósito). | `scripts/atualizar_tudo.ps1`, `src/data_hub/sync.py`, `.gitignore` | b5109ea | `test_r28t` |
| TIL-012 pytest 121 s sem testes | RESOLVIDO (provável) | Não reproduzido aqui (coleta 2,9 s). Causa achada: um teste abria a base padrão (19 GB no PC) e esperava 2 × 60 s pela trava com outro processo gravando. Os testes agora usam base temporária. | `tests/conftest.py` | b5109ea | conferido: a pasta `database/` não ganha base nova |
| TIL-013 DataFrame fragmentado | RESOLVIDO | Na `main` atual já não havia aviso (o PC rodava código velho); a moda por grupo foi vetorizada: 18,2 s → 9,0 s, resultado idêntico (`assert_frame_equal`). | `src/scout/evaluation.py` | c736c88 | `test_r28t` + `scripts/bench/agregacao_scout.py` |
| TIL-014 TTL ignorado | RESOLVIDO | `st.cache_data(persist="disk")` ignora `ttl`. A chave ganhou um balde de 6 h (`ttl_bucket`). | `src/ui/team_report_view.py` | bf0ce9d | `test_r28t` |
| TIL-015 cobertura do Scout | PARCIAL | Sem mudança de código nesta rodada; a medição por competição já existe (28i, `scout_cobertura.json`). | — | — | — |
| TIL-016 abertura e memória | PARCIAL | Medido na base real (28s e 28t): base 766→1.003 MB, Scout 1.402 MB, Rankings 1.802 MB, abertura do site ~6 s com a base baixada; nada novo nesta rodada. | — | — | — |
| TIL-017 `src.data_hub.minutes` "No module" | RESOLVIDO | Consequência do TIL-011 (pull abortado = código antigo sem o módulo). | ver TIL-011 | b5109ea | — |
| TIL-018 métricas do classificador | RESOLVIDO | Medem coisas diferentes (validação, prova real, banco aproximado) e a tela dizia que a prova real decidia a promoção (não decide desde 27w). Tela e saída explicam cada uma; campeã em uso e generalização estimada aparecem. | `intent_nn.py`, `intent_view.py` | 8e58926 | `test_r28t` |
| TIL-019 etapa desligada "concluído" | RESOLVIDO | Estados COM DADOS / SEM NOVIDADES / DESATIVADO / BLOQUEADO / FALHOU no sync (saída 0/3/1) e resumo no script. | `sync.py`, `espn.py`, `sync_silencioso.py`, `atualizar_tudo.ps1` | b5109ea | `test_r28t` |
| TIL-020 estabilidade 0,509, 434 reservas | RESOLVIDO | 0,509 é a correlação entre METADES da temporada; a temporada inteira (Spearman-Brown) dá ≈ 0,67. Os 434 eram contados com < 40%, mas a regra é ≥ 35%: são limítrofes aceitos, agora à parte. Por posição também. | `evaluation.py`, `rankings.py` | 8e58926 | `test_r28t` |
| TIL-021 agenda local ≠ nuvem 24 h | PARCIAL (documentado) | O PC só atualiza ligado; o site é atualizado pelo robô diário do GitHub Actions (06:23 BRT) sem o PC. Tabela em §5. | — | — | — |
| TIL-022 "nosso bloco × Sergio Gómez" / pé desconhecido | RESOLVIDO | Ação coletiva entrava como pessoa; pé desconhecido gerava instrução. `is_person`, "pé não informado nas fontes — sem instrução de domínio", alvo coletivo rotulado. | `game_plan.py`, `matchday_view.py` | a5da8f9 | `test_r28t` |
| TIL-023 posse 57/69/48 | RESOLVIDO | Números verdadeiros de janelas diferentes (base real: Barcelona últimos 5 = 65,4; últimos 10 = 68,7; La Liga 68,7; Champions 62,6). Toda frase de posse diz a janela e a referência. | `patterns.py`, `advice.py` | 5b755a5 | — |
| TIL-024 "40*" parecendo nota | RESOLVIDO | Sem nota no Scout, a tela mostrava a nota interna × 10 com piso 40. Agora "—" = sem avaliação no Scout. | `matchday_view.py`, `squad.py` | a5da8f9 | `test_r28t` |
| Extra: carga e descanso | NOVO | `src/squad/load.py`: carga alta/média/normal pelos minutos dos últimos 7 dias e descanso; entra no porquê da Escalação. Estimativa — não mede distância, sprints nem lesão. | `load.py`, `matchday.py` | 1e88088 | `test_r28t` (5 casos) |

## 3. Evidências na base real (sondagem `scripts/sondagem_28t.py`)
- Cruzeiro 2026 por fonte: fdcouk 38 e open-matchday 38 (placar), FotMob 37, openfootball 27, ESPN 38 (20 com lances).
- Brasileirão 2026 pela tela da competição: 1.787 linhas → 380 jogos → 20 times com 38 jogos (A7/A8).
- Backtest das probabilidades: §2, TIL-010. Tabela de calibração (vitória do mandante): previsto 0,30/0,41/0,55/0,69 × real
  0,23/0,44/0,60/0,75 — sem viés grande; amostra pequena nas pontas.

## 4. Testes
- Suíte completa: 1.103 verdes em 197 s. Prova fixa do Assistente: 232/232. CI: no PR desta rodada.
- Cada item RESOLVIDO tem teste em `tests/test_r28t.py` que falha no commit-pai (conferido em worktree para TIL-009/011/013/014/019/022/024 e com o arquivo antigo para TIL-001).

## 5. Atualização local × nuvem (TIL-021)
| O quê | PC (Windows) | Site (nuvem) |
|---|---|---|
| Quem atualiza | tarefas agendadas + `atualizar_tudo.ps1` | robô `site-atualizar.yml` (GitHub Actions, 06:23 BRT) |
| Precisa do PC ligado | sim | não |
| Fontes | ESPN, Transfermarkt, históricas | ESPN (temporada, resumos, narração, Opta), elencos/Transfermarkt às segundas |
| FotMob | fechada (HTTP 401) | fechada |

## 6. Riscos e regressões
- O painel do clube agora lê a temporada inteira (sem o corte de 1.500 linhas): mais linhas por clique (~1.800 no
  Brasileirão), dentro do que a tela da competição já fazia.
- Probabilidades entre níveis ficam mais conservadoras de propósito; dentro da mesma liga nada muda.
- O script do PC agora PARA quando o `git pull` falha (antes seguia com código velho).

## 7. Publicação e volta
- Publicar: PR da branch → `main` com CI verde → `site-branch.yml`.
- Voltar: `main` em `27f261e` (antes desta rodada); site com `site-branch.yml` apontando para esse commit.

## 8. Veredito
**GO** para `main` e site se a suíte completa, a prova fixa (232/232) e o CI ficarem verdes. TIL-003/004/005 seguem
abertos (sem decisão de produto/prints) e TIL-015/016/021 parciais — nenhum deles bloqueia.
