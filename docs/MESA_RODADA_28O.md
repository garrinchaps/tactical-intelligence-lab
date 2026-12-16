# Mesa — rodada 28o (16/12/2026)

Diagnóstico pedido pela Mesa, com a lista de reclamações do usuário de 14/12 (prints). Cada item diz a causa achada,
o arquivo e o que mudou. O que não foi possível daqui está marcado.

## 1. Preservar (funciona e não deve mudar)
- Prova fixa do Assistente: 232/232 (Atlético-MG × Boca + prova ampla nos 3 tipos de jogo) — igual antes e depois.
- Verificador de números (4 estados), licenças por rota, frescor dos dados, site sem processo de fundo (28l).
- Lista mundial de notas (topo) — nenhuma nota foi recalculada nesta rodada.

## 2. Funcionava em parte (corrigido)
| Reclamação | Causa | Correção |
|---|---|---|
| Bayern × Slavia aparecia 4 x 3 (oficial 3 x 5) | o conversor da ESPN (28m) contava **tiro de meta** ("Goal Kick") como gol | `quality.is_goal_text`, `espn_core.norm_type`; reparo único `repair_goal_kicks` apaga só os lances/chutes `espn_opta` dos jogos inflados e eles são baixados de novo (`worker.REPAIRS`, também no início do `espn_detalhes`) |
| "Posição não identificada", ninguém com nota | lances da ESPN vêm sem posição | `service.fill_positions_from_lineups` (posição precisa da escalação do mesmo jogo) |
| `KeyError: 'ofensiva'` (players.py:238) | jogador sem função = pesos vazios | `players._rating_report` mostra "Sem nota: motivo" |
| Cruzeiro × Internacional (03/12) só com placar | resumo VAZIO da ESPN guardado para sempre no cache | `ingest_event` pede de novo sem cache quando o resumo não é de jogo encerrado ou vem sem estatísticas/escalações; vazio de verdade vai para `espn_summary_empty` (tenta de novo em 7 dias) |
| Ordem da cobertura | a fila misturava ligas | `SUMMARY_PRIORITY`: Brasil → 5 grandes → Champions/Libertadores/Sul-Americana/Intercontinental/Mundial → as demais; últimos 30 dias primeiro |
| Assistente: "Dibu" virava Lautaro | o apelido não era conhecido | `brain.NICKNAMES` + desempate pela palavra vizinha (`players_in`, `find_player`) |
| "quem mais desarmou" → índice de influência; "quem menos participou defensivamente" → toques | rota genérica | `situations._single_def_rank` (só o número pedido) e `_least_defensive` (ações por 90, 30+ min, por setor) |
| "chance mais clara perdida" → erros que viraram chute | não havia leitura própria | `situations.h_missed_chance` (maior xG sem gol, sem disputa de pênaltis) |
| "substituições aos 65" → lista de impactos | não havia leitura por minuto | `analyst_plus.h_subs_at` (placar no minuto, trocas restantes, banco por setor, o que o técnico fez depois) |
| xT "3.268" | formato com ponto | vírgula e 2 casas (`dynamic_analyst`, `tactical_writers`, `match_story`) |
| Rótulos engessados (Fato/Padrão/Interpretação…) | texto fixo | `clean._vary` (rótulos variados pela pergunta, conteúdo igual) e cartões do rival sem os rótulos |
| PSG: "próximo jogo" já disputado; Hakimi/Pacho/Marquinhos no Paris FC | apelido aprendido Paris FC = PSG; calendário não era limpo | `team_alias.contradicts` (nunca vira apelido) e `matchday.drop_played` |
| Scout: sugestões acima da verba (Watkins € 25 mi com verba de € 10 mi) | "Outras opções da IA" sem filtro de verba; tetos largos | `scout.within_budget` (120% da verba) e perfis 60%/100%/120% |
| "Qualidade média 55" | média de todos, inclusive quem não joga | `scout.squad_quality`: média pesada pelos minutos de 12 meses |
| Clubes grandes na liga "Mineiro" | o estadual dominava a janela de jogos | `engine.pick_league`/`is_state_competition`: a liga nacional vence com ≥ 5 jogos |

## 3. Ampliar
- Perguntas longas (relatório completo com itens, dois jogadores, goleiros, ranking defensivo por posição):
  `lab_ai/longform.py`. Pergunta de vários pedidos SEM lista continua na pergunta composta (27u).
- Base separada do profissional em TODAS as consultas por time (`gender.comp_sql` + `is_youth_competition`), como já era o feminino.
- Copas nacionais e Intercontinental na ESPN (FA Cup, Copa del Rey, Coppa Italia, DFB-Pokal, Coupe de France, Supercopa da UEFA, Intercontinental).

## 4. Novo
- Séries A/B/C/D do ano seguinte pela tabela da base (`src/analytics/divisions.py`, expander na página da competição,
  `python -m src.analytics.divisions 2026`). Regra declarada (4 sobem/4 descem); Série C e D com aviso (2ª fase/mata-mata).

## 5. Validar (no PC/site — não dá daqui)
- Depois do robô diário: Bayern 3 x 5 Slavia nos lances e o Cruzeiro × Internacional com estatísticas.
- Série B sem idade/país: depende dos elencos ESPN/Transfermarkt baixados (`python -m src.tools.sem_dados --liga "Série B"`).
- Aba própria para a base na Escalação: não feita — hoje a base só sai do profissional.

## Divergências registradas
- Ritmo "4 horas sem parar até ficar perfeito": a sessão aqui roda enquanto a conversa está aberta; o que dá para
  deixar contínuo é o robô diário do site e a prova fixa no CI. Analistas críticos automáticos = a prova fixa do
  Assistente + os testes (cada reclamação virou teste em `tests/test_r28o.py`).
