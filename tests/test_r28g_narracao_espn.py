"""Rodada 28g — números por jogador e mapa de chutes tirados da narração lance a lance da ESPN (a FotMob fechou)."""
import json
import sqlite3

from src.data_hub.sources import espn_commentary as N


def _c(text, disp="10'", period=1):
    return {"text": text, "time": {"displayValue": disp}, "play": {"period": {"number": period}}}


COMM = [
    _c("Attempt saved. Kaio Jorge (Cruzeiro) right footed shot from the centre of the box is saved in the bottom left "
       "corner. Assisted by Matheus Pereira with a cross.", "12'"),
    _c("Attempt missed. Gabigol (Flamengo) header from very close range misses to the left. Assisted by Arrascaeta "
       "with a cross following a corner.", "20'"),
    _c("Kaio Jorge (Cruzeiro) hits the right post with a left footed shot from outside the box.", "33'"),
    _c("Attempt blocked. Arrascaeta (Flamengo) left footed shot from outside the box is blocked. Assisted by "
       "Gabigol with a through ball.", "40'"),
    _c("Goal! Cruzeiro 1, Flamengo 0. Kaio Jorge (Cruzeiro) converts the penalty with a right footed shot to the "
       "bottom right corner.", "55'", 2),
    _c("Foul by Léo Pereira (Flamengo).", "54'", 2),
    _c("Matheus Pereira (Cruzeiro) wins a free kick in the attacking half.", "60'", 2),
    _c("Offside, Flamengo. Arrascaeta tries a through ball, but Gabigol is caught offside.", "62'", 2),
    _c("Corner, Flamengo. Conceded by Villalba.", "70'", 2),
    _c("Own Goal by Villalba (Cruzeiro), Flamengo 1, Cruzeiro 1.", "90'+2", 2),
]


def test_parse_shot_outcomes_body_zone_and_assist():
    s = N.parse_shot(COMM[0]["text"])
    assert (s["player"], s["team"], s["outcome"], s["body"], s["inside"]) == ("Kaio Jorge", "Cruzeiro", "Saved",
                                                                             "RightFoot", True)
    assert s["assist"] == "Matheus Pereira" and s["assist_how"] == "cross"
    assert N.parse_shot(COMM[2]["text"])["outcome"] == "Post"
    pen = N.parse_shot(COMM[4]["text"])
    assert pen["outcome"] == "Goal" and pen["situation"] == "Penalty"
    assert N.parse_shot(COMM[1]["text"])["situation"] == "FromCorner"
    assert N.parse_shot("Foul by X (Y).") is None


def test_parse_counts_per_player_and_builds_shot_map_without_xg():
    out = N.parse(COMM, ("Cruzeiro", "Flamengo"))
    p = out["players"]
    kj = p[("Cruzeiro", "Kaio Jorge")]
    assert kj["shots_inside_box"] == 2 and kj["shots_outside_box"] == 1 and kj["hit_woodwork"] == 1
    assert p[("Cruzeiro", "Matheus Pereira")]["chances_created"] == 1
    assert p[("Cruzeiro", "Matheus Pereira")]["crosses_to_shot"] == 1
    assert p[("Cruzeiro", "Matheus Pereira")]["was_fouled"] == 1
    assert p[("Flamengo", "Gabigol")]["headed_shots"] == 1 and p[("Flamengo", "Gabigol")]["offsides"] == 1
    assert p[("Flamengo", "Gabigol")]["through_balls_to_shot"] == 1
    assert p[("Flamengo", "Arrascaeta")]["shots_blocked"] == 1
    assert p[("Cruzeiro", "Villalba")]["corners_conceded"] == 1          # escanteio do rival → zagueiro do Cruzeiro
    shots = out["shots"]
    assert len(shots) == 6 and all(s["xg"] is None and s["source"] == N.SOURCE for s in shots)
    og = [s for s in shots if s["own_goal"]][0]
    assert og["team_name"] == "Flamengo" and og["minute"] == 92
    assert all(s["x"] is None or 80 <= s["x"] <= 120 for s in shots)


def test_merge_never_overwrites_official_keys():
    rows = [{"team_name": "Cruzeiro", "player_name": "Kaio Jorge", "stats": {"shots_inside_box": 9, "goals": 1}}]
    out = N.merge_player_stats(rows, {("Cruzeiro", "Kaio Jorge"): {"shots_inside_box": 2, "hit_woodwork": 1},
                                      ("Cruzeiro", "Novo"): {"was_fouled": 1}})
    assert out[0]["stats"] == {"shots_inside_box": 9, "goals": 1, "hit_woodwork": 1}
    assert out[1]["player_name"] == "Novo" and out[1]["stats"] == {"was_fouled": 1}


def test_save_shots_never_duplicates_another_source():
    c = sqlite3.connect(":memory:")
    shots = N.parse(COMM, ("Cruzeiro", "Flamengo"))["shots"]
    assert N.save_shots(c, 7, shots) == 6
    assert N.save_shots(c, 7, shots) == 6                                   # refazer substitui, não soma
    assert c.execute("SELECT COUNT(*) FROM match_shots WHERE match_id = 7").fetchone()[0] == 6
    c.execute("INSERT INTO match_shots (match_id, source) VALUES (8, 'fotmob')")
    assert N.save_shots(c, 8, shots) == 0
    assert c.execute("SELECT COUNT(*) FROM match_shots WHERE match_id = 8").fetchone()[0] == 1


def test_fetch_narrations_backfills_old_espn_matches(tmp_path, monkeypatch):
    from src.data_hub.db import DataHubDB
    from src.data_hub.sources import espn as E

    db = DataHubDB(tmp_path / "t.db")
    mid = 500_000_000 + 123
    with db.connect() as c:
        c.execute("INSERT INTO matches (match_id, data_source, competition_name, season_name, match_date, home_team_name, "
                  "away_team_name, home_score, away_score, extra_json) VALUES (?, 'espn', 'Copa do Brasil', '2026', "
                  "'2026-12-05', 'Cruzeiro', 'Flamengo', 1, 1, ?)",
                  (mid, json.dumps({"espn_league": "bra.copa_do_brazil"})))
        c.execute("INSERT INTO match_team_stats (match_id, team_name, stat_key) VALUES (?, 'Cruzeiro', 'possession')", (mid,))
        c.execute("INSERT INTO match_player_stats VALUES (?,?,?,?,?,?,?)",
                  (mid, "Cruzeiro", "Kaio Jorge", "F", 90, None, json.dumps({"goals": 1, "shots_inside_box": 7})))
        c.commit()
    prov = E.EspnProvider.__new__(E.EspnProvider)
    prov.db = db
    asked = []
    prov._get = lambda url, params, max_age_s=None: asked.append(params["event"]) or {"commentary": COMM}
    r = prov.fetch_narrations(limit=10, since="2026-01-01")
    assert asked == [123] and r["narracoes"] == 1 and r["errors"] == 0
    with db.connect() as c:
        st = json.loads(c.execute("SELECT stats_json FROM match_player_stats WHERE player_name='Kaio Jorge'").fetchone()[0])
        assert st["goals"] == 1 and st["shots_inside_box"] == 7 and st["hit_woodwork"] == 1   # oficial intocado
        assert c.execute("SELECT COUNT(*) FROM match_shots WHERE match_id = ?", (mid,)).fetchone()[0] == 6
    assert prov.fetch_narrations(limit=10, since="2026-01-01")["narracoes"] == 0 and asked == [123]  # não repete
