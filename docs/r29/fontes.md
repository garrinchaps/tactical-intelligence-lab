# Rodada 29 — Fontes, matriz de cobertura e tracking (Agente 06)

## 1. Matriz de cobertura real — `src/data_hub/coverage_matrix.py`

- Linha = fonte × país × competição × temporada; colunas = tipo de dado com contagem, % e estado.
- **completo** ≥ 90% dos jogos do recorte · **parcial** (com % e "n/total") · **ausente** (lacuna, nunca zero).
- Cada tipo só conta quando a linha existe na tabela própria:
  resultados = placar gravado · escalações = `match_lineups` · eventos = lances em `events` OU nível EVENTS declarado
  pelo conector (StatsBomb/Wyscout/OpenPlay leem os lances do arquivo ao abrir; `n_eventos_em_disco` separa) ·
  individuais = `match_player_stats` · coletivas = estatística de equipe de verdade em `match_team_stats` (mesma lista
  de `db.MAIN_STATS`; gol não conta) · tracking = `match_tracking` · físico = distância/sprints/velocidade gravados.
- **Jogo só com placar conta apenas em Resultados** — o nível BOXSCORE declarado sem estatística também não conta
  (testado).
- Mercado e contratos (Transfermarkt, lake parquet): denominador = jogadores do cadastro do clube por liga; mercado = com
  valor > 0; contratos = com data de fim. Lake ausente = tabela vazia, dita como lacuna.
- Velocidade: um `GROUP BY` com `EXISTS` por índice de `match_id` (nenhum laço por jogo em Python). Base sintética de
  300 mil jogos + 1,8 milhão de linhas por jogador: ~6 s; a tela guarda pela versão estável do catálogo e só monta com a
  aba aberta. País vazio no banco é completado pelo nome da competição (`gender.comp_country`).
- Tela: Dados & Fontes › "🗺️ Matriz de cobertura" (filtros país/competição/fonte, "só recortes com lacuna", legenda,
  resumo por fonte, tabela por competição/temporada, mercado/contratos). CLI: `python -m src.data_hub.coverage_matrix
  [--pais BRA] [--fonte espn]`.

## 2. Proveniência por registro — `src/data_hub/provenance.py`

Classes (a primeira que se aplica vence): simulado → ausente → desatualizado → inferido → estimado → licenciado →
oficial → público. Mapeamento do que já existia: nível SIMULATED; valor ausente; `freshness` (fonte diária sem jogo novo
há mais de 10 dias); métodos gravados (`espn_narracao` = posição aproximada → estimado; acerto do passe deduzido →
inferido; físico do tracking → estimado; minutos pela súmula, xA dos lances → estimado); `license_policy` ALLOW/ATTRIB →
licenciado; `registry.SOURCES[...].official` → oficial; resto → público (ESPN, FotMob, Understat…).
Na tela: legenda de proveniência no mapa de chutes (narração ESPN e ESPN Opta/FotMob) e nos números por jogador da
partida (com linha extra quando o físico vem do tracking). Uma linha de `st.caption`, sem mexer no layout.

## 3. Registro de fontes — `src/data_hub/source_registry.py` + `docs/TIL_DATA_SOURCE_REGISTRY.md`

Estende `license_policy.REGISTRY` (não duplica): responsável, termos, licença, acesso, frequência, cobertura, histórico,
tipos, limitações, custo, status operacional; nível de publicação sempre de `license_policy.level`. Teste garante que
nenhum registro fica com campo vazio e que o documento cita todas as fontes.

### Licenças encontradas (conferidas em 22/12/2026)

| Fonte | Licença | Decisão |
|---|---|---|
| SkillCorner Open Data | MIT, "Copyright (c) 2020 SkillCorner" (arquivo LICENSE); README pede crédito | integrada, ALLOW_WITH_ATTRIBUTION |
| Metrica Sports sample-data | nenhuma (GitHub `license: null`); README pede uso responsável e reconhecimento | HOLD, não integrada (e os jogos são anônimos) |
| kloppy | BSD-3-Clause (biblioteca, não traz dado) | não adotada — leitura própria basta, sem dependência nova |
| football-data.org | termos do serviço; redistribuição: falar com o autor; grátis 12 competições/10 por min; €12–€199/mês, estatísticas +€15 | conector já existe (chave); HOLD |
| OpenLigaDB | ODbL 1.0 (openligadb.de/lizenz) | registrada, não integrada (compartilhar-igual na base derivada publicada) |
| StatsBomb 360 | Public Data User Agreement do StatsBomb (LICENSE.pdf, crédito + logo) | já lido pelo conector StatsBomb; HOLD para publicação |

## 4. Conector de tracking — `src/data_hub/sources/skillcorner.py`

- 10 jogos da A-League 2024/25, tracking 10 quadros/s (jogadores + bola), em Git LFS (~90 MB por jogo).
- Faixa de id **13B** (`13_000_000_000 + id`), `registry.SOURCES["skillcorner"]`, `--only skillcorner` no sync ou CLI
  própria (`--limite`, `--pasta` para clone local, `--manter`). O arquivo baixado é apagado depois do processamento.
- Grava: partida (BOXSCORE: há posse), escalação (titular = entrou em 00:00:00), minutos da fonte, físico CALCULADO por
  nós (amostra 1 s: distância, distância > 19,8 km/h, sprints ≥ 25,2 km/h, velocidade máx.; > 38 km/h = ruído
  descartado) com `metodo_fisico = tracking_fisico`, posse = % dos quadros com posse marcada, distância do time,
  `match_tracking` (resumo, método, crédito) e `match_tracking_frames` (1 quadro/s, metros, como a fonte publica).
- Validado com o arquivo real do jogo 2017461 (Melbourne Victory 0 x 1 Auckland): 4.043 quadros amostrados, 32
  jogadores, ~7,3–9,9 km por titular, posse 61% × 39%, 51% das posições detectadas (resto extrapolado), ~3 s.
- Os testes usam fixture mínima (recorte do `match.json` real + tracking SINTÉTICO no formato real), sem rede.

## 5. Testes

`tests/test_r29_fontes.py` (14 testes): só placar nunca vira completo; BOXSCORE sem estatística não conta; gol não é
estatística coletiva; % parcial e corte de 90%; filtro por país; mercado/contratos do lake e lake ausente; classes de
proveniência; físico do tracking detectado; registro completo e coerente com a política; documento cita todas as
fontes; faixa de id; conector SkillCorner com fixture (física, ruído, reserva sem minutos, posse, quadros fora da
amostra). `tests/test_r27y_site_licenses.py` atualizado: o conjunto público agora inclui `skillcorner`.

## 6. Limitações e o que não foi feito

- Coordenadas do tracking ficam em metros (centro = 0,0) como a fonte publica; a conversão para 120×80 StatsBomb não
  foi feita porque o sentido do eixo y não foi conferido (lacuna declarada). Os eventos dinâmicos/fases da SkillCorner
  não foram lidos.
- Velocidade máxima com amostra de 1 s subestima picos curtos; o físico é estimativa, não dado oficial.
- Os nomes dos times vêm como a SkillCorner publica ("Melbourne Victory Football Club"); a junção com a mesma partida da
  ESPN depende do `_same`/apelidos (não conferida com a base do PC).
- A matriz não lê o lake para `tm_valores` por temporada (usa o cadastro atual); contratos = data de fim no cadastro.
- Metrica, OpenLigaDB e football-data.org não foram integrados (licença ausente / fora do escopo / chave).
