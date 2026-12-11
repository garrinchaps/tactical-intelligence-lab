"""Rodada 28m — sonda a base REAL do site (no GitHub Actions) para os casos que o usuário reportou com prints.

    cd app && python ../tool/scripts/sondagem_dados.py

Só imprime contagens, nomes de times/jogadores, fontes e níveis (fatos públicos) — nunca estatísticas em volume, chaves
ou caminhos privados. Serve para achar a CAUSA de cada problema antes de corrigir.
"""
from __future__ import annotations

import logging
import os
import sys

sys.path.insert(0, os.getcwd())


def q(conn, sql, params=()):
    try:
        return [tuple(r) for r in conn.execute(sql, params).fetchall()]   # sqlite3.Row não imprime os valores
    except Exception as exc:                          # noqa: BLE001
        return [("ERRO", type(exc).__name__, str(exc)[:120])]


def show(title, rows, limit=40):
    print(f"\n### {title}")
    for r in rows[:limit]:
        print("  ", r)
    if len(rows) > limit:
        print(f"   … +{len(rows) - limit}")


def main() -> int:
    logging.disable(logging.WARNING)
    from src.tools import baixar_nucleo as B

    B.ensure_site()
    from src.data_hub.db import DataHubDB

    db = DataHubDB()
    with db.connect() as c:
        M = "match_id, match_date, home_team_name, away_team_name, home_score, away_score, competition_name, season_name, data_source, data_level"
        bar = q(c, f"SELECT {M} FROM matches WHERE match_date LIKE '2026-12-0%' AND home_team_name LIKE '%Barcelona%' "
                   "AND (away_team_name LIKE '%Man%City%' OR away_team_name LIKE '%Manchester City%')")
        show("A. Barcelona x Man City (dez/2026)", bar)
        for r in bar:
            mid = r[0]
            show(f"A{mid} eventos: tipos com gol / chutes com outcome Goal",
                 q(c, "SELECT type_name, shot_outcome_name, team_name, player_name, minute FROM events WHERE match_id=? "
                      "AND (type_name LIKE '%oal%' OR shot_outcome_name='Goal')", (mid,)))
            show(f"A{mid} total de eventos", q(c, "SELECT count(*) FROM events WHERE match_id=?", (mid,)))
            show(f"A{mid} timeline gols", q(c, "SELECT minute, team_name, player_name, event_type, detail FROM match_timeline "
                                              "WHERE match_id=? AND event_type LIKE '%oal%'", (mid,)))
            show(f"A{mid} chutes gol", q(c, "SELECT minute, team_name, player_name, outcome, situation, source FROM match_shots "
                                            "WHERE match_id=? AND outcome LIKE '%oal%'", (mid,)))
            show(f"A{mid} tipos de linha do tempo", q(c, "SELECT event_type, count(*) FROM match_timeline WHERE match_id=? "
                                                        "GROUP BY 1", (mid,)))
        show("B. Cruzeiro x Internacional 2026-12-0x (todas as fontes)",
             q(c, f"SELECT {M} FROM matches WHERE match_date BETWEEN '2026-12-01' AND '2026-12-05' AND "
                  "((home_team_name LIKE '%Cruzeiro%' AND away_team_name LIKE '%Internacional%') OR "
                  "(home_team_name LIKE '%Internacional%' AND away_team_name LIKE '%Cruzeiro%'))"))
        show("C. Brasileirão 2026: jogos do Flamengo por fonte",
             q(c, "SELECT data_source, competition_name, count(*) FROM matches WHERE match_date >= '2026-01-01' AND "
                  "(home_team_name LIKE 'Flamengo%' OR away_team_name LIKE 'Flamengo%') AND "
                  "(competition_name LIKE '%Brasileir%' OR competition_name LIKE '%Serie A%' OR competition_name LIKE '%Série A%') "
                  "GROUP BY 1,2"))
        show("C2. Flamengo 2026 liga: datas com 2+ jogos (±0) ou adversário repetido no mesmo mês",
             q(c, "SELECT a.match_date, a.home_team_name, a.away_team_name, a.data_source, b.match_date, b.home_team_name, "
                  "b.away_team_name, b.data_source FROM matches a JOIN matches b ON a.match_id < b.match_id AND "
                  "abs(julianday(a.match_date) - julianday(b.match_date)) <= 3 AND "
                  "((a.home_team_name=b.home_team_name AND a.away_team_name=b.away_team_name) OR "
                  " (a.home_team_name=b.away_team_name AND a.away_team_name=b.home_team_name)) "
                  "WHERE a.match_date >= '2026-01-01' AND a.competition_name LIKE '%Brasileir%' AND "
                  "b.competition_name LIKE '%Brasileir%' AND (a.home_team_name LIKE 'Flamengo%' OR a.away_team_name LIKE 'Flamengo%')"))
        show("C3. Nomes de competição do Brasileirão 2026",
             q(c, "SELECT competition_name, season_name, data_source, count(*) FROM matches WHERE match_date >= '2026-01-01' "
                  "AND competition_name LIKE '%rasileir%' GROUP BY 1,2,3"))
        show("D. Vitinho: linhas por time (escalações / números)",
             q(c, "SELECT team_name, count(*) FROM match_lineups WHERE player_name='Vitinho' GROUP BY 1 ORDER BY 2 DESC LIMIT 15")
             + q(c, "SELECT 'pstats', team_name, count(*) FROM match_player_stats WHERE player_name='Vitinho' GROUP BY 2 ORDER BY 3 DESC LIMIT 15"))
        show("E. Victor/Vitor Hugo no Atlético",
             q(c, "SELECT player_name, team_name, position, count(*), min(m.match_date), max(m.match_date) FROM match_player_stats p "
                  "JOIN matches m USING(match_id) WHERE (player_name LIKE 'Vi_tor Hugo%') AND team_name LIKE 'Atl%' "
                  "GROUP BY 1,2,3"))
        show("F. Andy Batioja: times", q(c, "SELECT team_name, count(*) FROM match_player_stats WHERE player_name LIKE 'Andy Batioja%' GROUP BY 1"))
        show("G. Palmeiras no Mundial de Clubes",
             q(c, f"SELECT {M} FROM matches WHERE (competition_name LIKE '%Club World%' OR competition_name LIKE '%Mundial%') "
                  "AND (home_team_name LIKE '%Palmeiras%' OR away_team_name LIKE '%Palmeiras%')"))
        show("G2. Competições tipo Mundial", q(c, "SELECT competition_name, season_name, data_source, count(*) FROM matches "
                                                 "WHERE competition_name LIKE '%Club World%' OR competition_name LIKE '%Mundial%' GROUP BY 1,2,3"))
        show("H. Nomes da Champions", q(c, "SELECT competition_name, data_source, data_level, count(*), min(match_date), max(match_date) "
                                          "FROM matches WHERE competition_name LIKE '%Champions%' AND competition_name NOT LIKE '%Women%' "
                                          "AND competition_name NOT LIKE '%Asia%' AND competition_name NOT LIKE '%CAF%' "
                                          "AND competition_name NOT LIKE '%CONCACAF%' GROUP BY 1,2,3"))
        gp = q(c, f"SELECT {M} FROM matches WHERE match_date LIKE '2026-12-0%' AND home_team_name LIKE 'Gr%mio%' AND away_team_name LIKE 'Palmeiras%'")
        show("I. Grêmio x Palmeiras", gp)
        for r in gp:
            show(f"I{r[0]} chutes por fonte", q(c, "SELECT source, team_name, count(*), sum(xg) FROM match_shots WHERE match_id=? GROUP BY 1,2", (r[0],)))
            show(f"I{r[0]} xg do time", q(c, "SELECT team_name, stat_key, value FROM match_team_stats WHERE match_id=? AND stat_key IN "
                                            "('xg','expected_goals','total_shots','shots_total')", (r[0],)))
            show(f"I{r[0]} eventos", q(c, "SELECT count(*) FROM events WHERE match_id=?", (r[0],)))
            show(f"I{r[0]} timeline tipos", q(c, "SELECT event_type, count(*) FROM match_timeline WHERE match_id=? GROUP BY 1", (r[0],)))
        show("J. Tabelas no banco", q(c, "SELECT name FROM sqlite_master WHERE type='table' ORDER BY 1"), 120)
    try:
        from src.scout import snapshot as S

        u = S.cached_universe()
        if u is not None:
            cols = [c for c in ("nome", "clube", "posicao", "funcao", "idade", "qualidade", "potencial", "minutos", "minutos_ano",
                                "liga", "clube_liga", "nacionalidade", "valor_eur", "fotmob_id", "pid", "origem") if c in u.columns]
            print("\n### K. Colunas do universo:", len(u), "linhas;", cols, "| todas:", len(u.columns))
            print("   colunas com 'idade|min|liga|valor|pos':", [c for c in u.columns if any(k in c for k in ("idade", "min", "liga", "valor", "pos"))][:40])
            import re

            def find(pat, club=None):
                m = u["nome"].astype(str).str.contains(pat, case=False, regex=True)
                if club:
                    m &= u["clube"].astype(str).str.contains(club, case=False, regex=True)
                return u.loc[m, cols].head(12).to_string()

            for pat, club in (("Ot[aá]vio", "Cruzeiro"), ("Everson|Natanael|Alan Franco|Renan Lodi|Kevin Casta|Hulk|Bernard", None),
                              ("Vi[ct]+or Hugo", None), ("Pedrinho", "Zenit"), ("Mauro Coronel", None), ("Andy Batioja", None),
                              ("Morisco|Pedro Luccas", None), ("Melk", None), ("Lorenzo", "Cuiab"), ("Vitinho", "Botafogo"),
                              ("Matheus Pereira", "Cruzeiro"), ("Kaio Jorge", None)):
                print(f"\n-- {pat} / {club}\n{find(pat, club)}")
            for col in ("clube",):
                vc = u[col].astype(str)
                print("\n-- clubes com 'Atl' e 'Mineiro|MG':", sorted(set(vc[vc.str.contains("Atl", case=False) &
                                                                           vc.str.contains("Mineiro|MG", case=False)]))[:20])
            # L. nomes da ÚLTIMA escalação que o campinho não acha no Scout (vira "63*")
            from src.data_lake.ids import player_core
            from src.scout import snapshot as S
            with db.connect() as c2:
                for like in ("%Cruzeiro%", "%Atl%tico%Mineiro%", "%Atl%tico-MG%"):
                    last = q(c2, "SELECT l.match_id, l.team_name, m.match_date, m.data_source FROM match_lineups l JOIN matches m "
                                 "ON m.match_id=l.match_id WHERE l.team_name LIKE ? ORDER BY m.match_date DESC LIMIT 1", (like,))
                    if not last or last[0][0] == "ERRO":
                        print(f"\n### L {like}: sem escalação"); continue
                    mid, tname, dt, src = last[0]
                    names = [r[0] for r in q(c2, "SELECT player_name FROM match_lineups WHERE match_id=? AND team_name=?", (mid, tname))]
                    miss = []
                    for n in names:
                        r = S.find_player(player_core(str(n)), [str(n)], tname)
                        if not r or r.get("qualidade") != r.get("qualidade"):
                            miss.append(n)
                    print(f"\n### L {tname} ({dt[:10]}, {src}): {len(names)} nomes, sem nota no Scout: {miss}")
        else:
            print("\n### K. universo do Scout indisponível")
    except Exception as exc:                          # noqa: BLE001
        print("\n### K. erro no Scout:", type(exc).__name__, str(exc)[:200])
    return 0


if __name__ == "__main__":
    sys.exit(main())
