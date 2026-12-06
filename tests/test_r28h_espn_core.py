"""Rodada 28h — API core da ESPN: números Opta dos times e dos jogadores, chutes com xG e posição exata, momentum e
lances com coordenadas (nível EVENTS). Tudo com dados fictícios pequenos (os testes não acessam a rede)."""
import json

import pytest

from src.data_hub.sources import espn_core as C


def _stats(**cats):
    return {"splits": {"categories": [{"name": n, "stats": [{"name": k, "value": v} for k, v in d.items()]}
                                      for n, d in cats.items()]}}


TEAMS = {"10": "Cruzeiro", "20": "Flamengo"}
ATH = {"1": "Cássio", "2": "Kaio Jorge", "3": "Matheus Pereira", "4": "Rossi", "5": "Arrascaeta", "6": "Gabriel Veron"}
GK = {"1"}


def _play(i, t, team, ath, x=50, y=50, x2=None, y2=None, clock=None, period=1, **kw):
    d = {"id": str(1000 + i), "type": {"text": t}, "team": {"$ref": f"http://x/teams/{team}?lang=en"},
         "participants": [{"athlete": {"$ref": f"http://x/athletes/{ath}?lang=en"}}] if ath else [],
         "period": {"number": period}, "clock": {"value": clock if clock is not None else 10 * i},
         "fieldPositionX": x, "fieldPositionY": y}
    if x2 is not None:
        d.update(fieldPosition2X=x2, fieldPosition2Y=y2)
    d.update(kw)
    return d


def _plays():
    return [
        _play(1, "Pass", "10", "3", 40, 50, 60, 40),            # certo: a próxima ação é do Cruzeiro
        _play(2, "Pass", "10", "2", 60, 40, 80, 30),            # errado: a próxima ação é do Flamengo
        _play(3, "Interception", "20", "5", 25, 70),
        _play(4, "Corner Awarded", "10", None, 95, 70),
        _play(5, "Pass", "10", "3", 99.5, 0.5, 94, 50),         # cobrança do escanteio (bandeira)
        _play(6, "Shot On Target", "10", "2", 94, 50, clock=70, expectedGoals=0.31, expectedGoalsOnTarget=0.45,
              contactType={"text": "Head"}, shotInfo={"text": "From Corner"}),
        _play(7, "Assists Shot", "10", "3", 99.5, 0.5),
        _play(8, "Save", "20", "4", 2, 50),
        _play(9, "Goal", "10", "2", 88, 40, clock=2700 + 600, period=2, expectedGoals=0.12),
        {**_play(10, "Substitution", "20", None, period=2, clock=3600),
         "participants": [{"athlete": {"$ref": "http://x/athletes/6"}, "type": "subbed-in"},
                          {"athlete": {"$ref": "http://x/athletes/4"}, "type": "subbed-out"}]},
        {**_play(11, "Foul", "20", None, 30, 50, period=2, clock=3700),
         "participants": [{"athlete": {"$ref": "http://x/athletes/5"}, "type": "fouler",
                           "team": {"$ref": "http://x/teams/20"}},
                          {"athlete": {"$ref": "http://x/athletes/3"}, "type": "fouled",
                           "team": {"$ref": "http://x/teams/10"}}]},
    ]


def test_team_stats_new_keys_with_labels():
    js = _stats(offensive={"expectedGoals": 1.42, "expectedGoalsOnTarget": 0.9, "penAreaEntries": 12},
                defensive={"ppda": 10.7, "ballRecovery": 46, "effectiveTackles": 8})
    rows = {r["stat_key"]: r for r in C.team_stat_rows(js, "Cruzeiro")}
    assert rows["xg"]["value"] == 1.42 and rows["ppda"]["value"] == 10.7 and rows["recoveries"]["value"] == 46
    assert all(r["team_name"] == "Cruzeiro" and r.get("stat_label") for r in rows.values())


def test_player_stats_ignore_team_goalkeeping_for_outfield():
    js = _stats(defensive={"effectiveTackles": 3, "interceptions": 2},
                offensive={"expectedGoals": 0.4, "attemptsInBox": 9},           # chutes do time em campo: ruído
                goalKeeping={"saves": 5}, general={"minutes": 90})
    out = C.player_stat_dict(js, is_gk=False)
    assert out["tackles"] == 3 and out["matchstats.headers.tackles"] == 3 and out["interceptions"] == 2
    assert out["xg"] == 0.4 and "saves" not in out and "attemptsInBox" not in out
    assert C.player_stat_dict(js, is_gk=True).get("saves") == 5


def test_plays_to_events_coordinates_inferred_passes_corner_and_subs():
    ev = C.to_events(_plays(), 500_000_007, TEAMS, ATH, GK,
                     {"home_team_name": "Cruzeiro", "away_team_name": "Flamengo", "home_score": 1, "away_score": 0})
    p = ev[ev["type_name"] == "Pass"].reset_index(drop=True)
    assert p.loc[0, "pass_outcome_name"] is None or str(p.loc[0, "pass_outcome_name"]) in ("nan", "None")
    assert str(p.loc[1, "pass_outcome_name"]) not in ("nan", "None")          # o Flamengo ficou com a bola
    assert (p["pass_type_name"] == "Corner").sum() == 1
    assert p.loc[0, "x"] == pytest.approx(48) and p.loc[0, "y"] == pytest.approx(40)   # Opta 40×50 → 40×1,2 · (100−50)×0,8
    sh = ev[ev["type_name"] == "Shot"]
    assert len(sh) == 2 and set(sh["shot_outcome_name"]) >= {"Goal"}
    assert sh["shot_statsbomb_xg"].round(2).tolist() == [0.31, 0.12]
    assert (ev["type_name"] == "Substitution").sum() == 1
    assert {"Foul Committed", "Foul Won"} <= set(ev["type_name"])
    assert ev["event_id"].astype(str).str.startswith("espn").all()


def test_shot_rows_exact_position_and_save_replaces_narration_not_fotmob():
    import sqlite3

    from src.data_hub.sources import espn_commentary as N

    shots = C.shots_rows(_plays(), TEAMS, ATH)
    assert len(shots) == 2 and shots[0]["x"] == pytest.approx(112.8) and shots[0]["y"] == pytest.approx(40.0)
    assert shots[0]["xg"] == 0.31 and shots[0]["shot_type"] == "Head" and shots[0]["source"] == "espn_opta"
    c = sqlite3.connect(":memory:")
    c.execute(N._SHOTS_DDL)
    c.execute("INSERT INTO match_shots (match_id, source) VALUES (1, 'espn_narracao')")
    assert C.save_shots(c, 1, shots) == 2
    assert c.execute("SELECT GROUP_CONCAT(DISTINCT source) FROM match_shots WHERE match_id = 1").fetchone()[0] == "espn_opta"
    c.execute("INSERT INTO match_shots (match_id, source) VALUES (2, 'fotmob')")
    assert C.save_shots(c, 2, shots) == 0


def test_momentum_same_format_as_fotmob():
    rows = C.momentum_rows([{"clock": 60, "period": 1, "probability": 0.02, "competitor": {"$ref": "x/competitors/10?a"}},
                            {"clock": 120, "period": 1, "probability": 0.04, "competitor": {"$ref": "x/competitors/20?a"}}],
                           TEAMS)
    assert C.momentum_series(rows, "Cruzeiro") == [[1, 50.0], [2, -100.0]]


def test_ingest_core_saves_everything_and_opens_as_events(tmp_path, monkeypatch):
    from src.data_hub.db import DataHubDB
    from src.data_hub.service import MatchDataService
    from src.data_hub.sources import espn as E

    monkeypatch.setattr(C, "FULL_PLAYS", 5)
    db = DataHubDB(tmp_path / "t.db")
    mid = 500_000_000 + 77
    with db.connect() as c:
        c.execute("INSERT INTO matches (match_id, data_source, competition_name, season_name, match_date, home_team_name, "
                  "away_team_name, home_score, away_score, data_level, extra_json) VALUES (?, 'espn', 'Série A', '2026', "
                  "'2026-12-01', 'Cruzeiro', 'Flamengo', 1, 0, 'BOXSCORE', ?)", (mid, json.dumps({"espn_league": "bra.1"})))
        c.execute("INSERT INTO match_team_stats VALUES (?, 'Cruzeiro', 'possession', 'Posse', 55, '55')", (mid,))
        c.execute("INSERT INTO match_player_stats VALUES (?,?,?,?,?,?,?)",
                  (mid, "Cruzeiro", "Kaio Jorge", "F", 90, None, json.dumps({"totalGoals": 1, "tackles": 9})))
        c.commit()
    summary = {"header": {"competitions": [{"competitors": [
        {"id": "10", "homeAway": "home", "team": {"displayName": "Cruzeiro EC"}},
        {"id": "20", "homeAway": "away", "team": {"displayName": "Flamengo"}}]}]},
        "rosters": [{"team": {"id": "10", "displayName": "Cruzeiro EC"},
                     "roster": [{"athlete": {"id": "2", "displayName": "Kaio Jorge"}, "starter": True,
                                 "position": {"abbreviation": "F"}},
                                {"athlete": {"id": "1", "displayName": "Cássio"}, "starter": True,
                                 "position": {"abbreviation": "G"}}]},
                    {"team": {"id": "20", "displayName": "Flamengo"},
                     "roster": [{"athlete": {"id": "5", "displayName": "Arrascaeta"}, "starter": True,
                                 "position": {"abbreviation": "M"}}]}]}
    asked = []

    def fake(url, params):
        asked.append(url.split("/competitions/")[1])
        if url.endswith("/plays"):
            return {"items": _plays(), "pageCount": 1}
        if url.endswith("/momentum"):
            return {"items": [{"clock": 60, "period": 1, "probability": 0.03, "competitor": {"$ref": "x/competitors/10"}}]}
        if "/roster/" in url:
            return _stats(defensive={"effectiveTackles": 2, "interceptions": 1}, offensive={"expectedGoals": 0.43},
                          general={"minutes": 90})
        return _stats(offensive={"expectedGoals": 1.2, "penAreaEntries": 7}, general={"possessionPct": 40})

    prov = E.EspnProvider(db)
    prov._get_core = fake
    r = prov.ingest_core(mid, summary=summary)
    assert r["eventos"] and r["chutes"] == 2 and r["jogadores"] == 3
    with db.connect() as c:
        st = json.loads(c.execute("SELECT stats_json FROM match_player_stats WHERE player_name = 'Kaio Jorge'").fetchone()[0])
        assert st["tackles"] == 9 and st["totalGoals"] == 1 and st["xg"] == 0.43 and st["interceptions"] == 1
        teams = {t for (t,) in c.execute("SELECT DISTINCT team_name FROM match_team_stats WHERE match_id = ?", (mid,))}
        assert teams == {"Cruzeiro", "Flamengo"}                                # "Cruzeiro EC" virou o nome da partida
        poss = c.execute("SELECT value FROM match_team_stats WHERE match_id = ? AND team_name = 'Cruzeiro' AND "
                         "stat_key = 'possession'", (mid,)).fetchone()[0]
        assert poss == 55                                                        # número já gravado não muda
        assert c.execute("SELECT COUNT(*) FROM match_team_stats WHERE match_id = ? AND stat_key = 'box_entries'",
                         (mid,)).fetchone()[0] == 2
        ex = json.loads(c.execute("SELECT extra_json FROM match_extra WHERE match_id = ?", (mid,)).fetchone()[0])
        assert ex["momentum"] == [[1, 100.0]] and ex["times"] == ["Cruzeiro", "Flamengo"]
    b = MatchDataService(db).load(mid)
    assert b.level == "EVENTS" and b.source == "espn" and not b.events.empty and b.notes
    assert not b.boxscore["team_stats"].empty
    # continua de onde parou: o mesmo jogo não é pedido de novo
    n = len(asked)
    assert prov.fetch_details(limit=10, since="2026-01-01")["jogos"] == 0 and len(asked) == n


def test_fetch_details_stops_after_repeated_refusals(tmp_path):
    from src.data_hub.db import DataHubDB
    from src.data_hub.http import AccessDenied
    from src.data_hub.sources import espn as E

    db = DataHubDB(tmp_path / "t.db")
    with db.connect() as c:
        for k in range(8):
            mid = 500_000_100 + k
            c.execute("INSERT INTO matches (match_id, data_source, competition_name, season_name, match_date, "
                      "home_team_name, away_team_name, home_score, away_score, extra_json) VALUES (?, 'espn', 'Série A', "
                      "'2026', '2026-11-0' || ?, 'A', 'B', 0, 0, ?)", (mid, k + 1, json.dumps({"espn_league": "bra.1"})))
            c.execute("INSERT INTO match_team_stats (match_id, team_name, stat_key) VALUES (?, 'A', 'possession')", (mid,))
        c.commit()
    prov = E.EspnProvider(db)
    calls = []

    def refuse(mid, with_players=True):
        calls.append(mid)
        raise AccessDenied(401, "fechada")

    prov.ingest_core = refuse
    r = prov.fetch_details(limit=50, since="2026-01-01")
    assert len(calls) == 5 and r["jogos"] == 0
    with db.connect() as c:
        E.EspnProvider._core_table(c)
        assert c.execute("SELECT COUNT(*) FROM source_state_core").fetchone()[0] == 0   # nada marcado como "sem dado"


def test_narration_long_club_name_goes_to_match_team(tmp_path):
    from src.data_hub.db import DataHubDB
    from src.data_hub.sources import espn as E
    from src.data_hub.sources import espn_commentary as N

    res = N.team_resolver(("Atlético-MG", "Vasco da Gama"))
    assert res("Atlético Mineiro") == "Atlético-MG" and res("Vasco") == "Vasco da Gama" and res("Fortaleza") == "Fortaleza"
    out = N.parse([{"text": "Fred (Atlético Mineiro) wins a free kick in the attacking half.", "time": {"displayValue": "5'"}},
                   {"text": "Corner, Atlético Mineiro. Conceded by Lucas Freitas.", "time": {"displayValue": "9'"}}],
                  ("Atlético-MG", "Vasco da Gama"))
    assert set(out["players"]) == {("Atlético-MG", "Fred"), ("Vasco da Gama", "Lucas Freitas")}
    # o que a 28g já gravou com o nome longo é juntado na linha certa
    db = DataHubDB(tmp_path / "t.db")
    mid = 500_000_000 + 9
    with db.connect() as c:
        c.execute("INSERT INTO matches (match_id, data_source, competition_name, season_name, match_date, home_team_name, "
                  "away_team_name, home_score, away_score) VALUES (?, 'espn', 'Série A', '2026', '2026-12-01', "
                  "'Atlético-MG', 'Vasco da Gama', 0, 2)", (mid,))
        c.execute("INSERT INTO match_player_stats VALUES (?,?,?,?,?,?,?)",
                  (mid, "Atlético-MG", "Fred", "AM", 90, None, json.dumps({"totalShots": 3})))
        c.execute("INSERT INTO match_player_stats VALUES (?,?,?,?,?,?,?)",
                  (mid, "Atlético Mineiro", "Fred", "", None, None, json.dumps({"was_fouled": 2, "totalShots": 9})))
        c.commit()
    assert E.EspnProvider(db).fix_narration_teams() == 1
    with db.connect() as c:
        rows = c.execute("SELECT team_name, stats_json FROM match_player_stats WHERE match_id = ?", (mid,)).fetchall()
    assert len(rows) == 1 and rows[0][0] == "Atlético-MG"
    assert json.loads(rows[0][1]) == {"totalShots": 3, "was_fouled": 2}          # oficial intocado
