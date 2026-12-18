"""Rodada 28r: minutos pela súmula da ESPN, nomes da narração ligados à escalação e posições da ESPN no Scout."""
import json
import sqlite3

from src.data_hub import minutes as MIN
from src.data_hub.sources import espn_commentary as NARR


def test_played_titular_reserva_vermelho_e_banco():
    out = MIN.played({"A", "B", "C"}, {"D", "E"}, {"D": 67}, {"A": 67}, {"B": 80}, 90)
    assert out == {"A": 67, "B": 80, "C": 90, "D": 23, "E": 0}


def test_played_entrou_no_fim_tem_ao_menos_um_minuto_e_prorrogacao():
    assert MIN.played(set(), {"X"}, {"X": 90}, {}, {}, 90)["X"] == 1
    assert MIN.played({"Y"}, set(), {}, {}, {}, 120)["Y"] == 120
    assert MIN.match_end("FT-Pens") == 120 and MIN.match_end("FT") == 90


def test_clock_minute_ignora_acrescimo():
    assert MIN.clock_minute("67'") == 67
    assert MIN.clock_minute("45'+2'") == 45
    assert MIN.clock_minute("") is None


def test_from_espn_roster():
    roster = [
        {"athlete": {"displayName": "Victor Hugo"}, "starter": True, "subbedOut": True,
         "plays": [{"clock": {"displayValue": "67'"}, "substitution": True}]},
        {"athlete": {"displayName": "Dudu"}, "starter": False, "subbedIn": True,
         "plays": [{"clock": {"displayValue": "67'"}, "substitution": True}]},
        {"athlete": {"displayName": "Bernard"}, "starter": True,
         "plays": [{"clock": {"displayValue": "86'"}, "redCard": True}]},
        {"athlete": {"displayName": "Reserva"}, "starter": False},
    ]
    assert MIN.from_espn_roster(roster) == {"Victor Hugo": 67, "Dudu": 23, "Bernard": 86, "Reserva": 0}


def _base():
    c = sqlite3.connect(":memory:")
    c.executescript("""
        CREATE TABLE matches (match_id INTEGER PRIMARY KEY, match_date TEXT, data_source TEXT);
        CREATE TABLE match_lineups (match_id INTEGER, team_name TEXT, player_name TEXT, shirt_number TEXT,
            position TEXT, is_starter INTEGER, formation TEXT, coach TEXT);
        CREATE TABLE match_timeline (id INTEGER PRIMARY KEY, match_id INTEGER, minute INTEGER, extra_minute INTEGER,
            team_name TEXT, player_name TEXT, related_player TEXT, event_type TEXT, detail TEXT);
        CREATE TABLE match_player_stats (match_id INTEGER, team_name TEXT, player_name TEXT, position TEXT,
            minutes INTEGER, rating REAL, stats_json TEXT);
        CREATE TABLE match_shots (match_id INTEGER, team_name TEXT, player_name TEXT, minute INTEGER, x REAL, y REAL,
            xg REAL, xgot REAL, outcome TEXT, situation TEXT, shot_type TEXT, period TEXT, on_target INTEGER,
            own_goal INTEGER, source TEXT);
    """)
    c.execute("INSERT INTO matches VALUES (901, '2026-12-03', 'espn')")
    for name, st in (("Kaio", 1), ("Wálter Kannemann", 1), ("Dudu", 0), ("Huguinho", 1)):
        c.execute("INSERT INTO match_lineups VALUES (901,'Grêmio',?, '', 'CD', ?, '', '')", (name, st))
    c.execute("INSERT INTO match_timeline (match_id, minute, team_name, player_name, related_player, event_type) "
              "VALUES (901, 70, 'Grêmio', 'Dudu', 'Kaio', 'Substitution')")
    return c


def test_fill_from_timeline_so_completa_vazio_e_e_idempotente():
    c = _base()
    for name, mins in (("Kaio", None), ("Dudu", None), ("Wálter Kannemann", 77), ("Huguinho", None)):
        c.execute("INSERT INTO match_player_stats VALUES (901,'Grêmio',?, '', ?, NULL, '{}')", (name, mins))
    res = MIN.fill_from_timeline(c)
    got = dict(c.execute("SELECT player_name, minutes FROM match_player_stats"))
    assert got == {"Kaio": 70, "Dudu": 20, "Wálter Kannemann": 77, "Huguinho": 90}  # 77 já gravado não muda
    assert res["linhas"] == 3
    assert MIN.fill_from_timeline(c)["linhas"] == 0


def test_player_resolver_candidato_unico_sem_adivinhar_apelido():
    res = NARR.player_resolver(["Kaio", "Wálter Kannemann", "Huguinho", "Gabriel", "Gabriel Mec"])
    assert res("Kaio Pantaleão") == "Kaio"
    assert res("Walter Kannemann") == "Wálter Kannemann"
    assert res("Victor Hugo") == "Victor Hugo"          # apelido não é adivinhado
    assert res("Gabriel Silva") == "Gabriel"            # só "Gabriel" está contido em "Gabriel Silva"


def test_repair_names_junta_sem_sobrescrever_e_renomeia_chutes():
    c = _base()
    c.execute("INSERT INTO match_player_stats VALUES (901,'Grêmio','Kaio','',90,NULL,?)",
              (json.dumps({"shots": 2}),))
    c.execute("INSERT INTO match_player_stats VALUES (901,'Grêmio','Kaio Pantaleão','',NULL,NULL,?)",
              (json.dumps({"shots": 9, "chances_created": 1}),))
    c.execute("INSERT INTO match_player_stats VALUES (901,'Grêmio','Walter Kannemann','',NULL,NULL,'{}')")
    c.execute("INSERT INTO match_shots (match_id, team_name, player_name, source) VALUES "
              "(901,'Grêmio','Kaio Pantaleão',?)", (NARR.SOURCE,))
    out = NARR.repair_names(c)
    assert out["linhas"] == 2 and out["chutes"] == 1
    rows = {n: json.loads(js) for n, js in c.execute("SELECT player_name, stats_json FROM match_player_stats")}
    assert set(rows) == {"Kaio", "Wálter Kannemann"}
    assert rows["Kaio"] == {"shots": 2, "chances_created": 1}       # o oficial (2) fica
    assert c.execute("SELECT player_name FROM match_shots").fetchone()[0] == "Kaio"
    assert NARR.repair_names(c) == {"linhas": 0, "chutes": 0}


def test_merge_player_stats_usa_nome_da_escalacao():
    rows = [{"team_name": "Grêmio", "player_name": "Kaio", "minutes": 90, "stats": {"shots": 1}}]
    out = NARR.merge_player_stats(rows, {("Grêmio", "Kaio Pantaleão"): {"shots": 5, "fouls_won": 2}})
    assert len(out) == 1 and out[0]["stats"] == {"shots": 1, "fouls_won": 2}


def test_parse_summary_preenche_minutos():
    from src.data_hub.sources.espn import EspnProvider

    summary = {
        "header": {"competitions": [{"date": "2026-12-03T22:00Z", "status": {"type": {"detail": "FT", "completed": True}},
                                     "competitors": [
                                         {"homeAway": "home", "score": "1", "team": {"displayName": "Bahia"}},
                                         {"homeAway": "away", "score": "0", "team": {"displayName": "Vitória"}}]}]},
        "rosters": [{"team": {"displayName": "Bahia"}, "roster": [
            {"athlete": {"displayName": "Victor Hugo"}, "starter": True, "subbedOut": True,
             "position": {"abbreviation": "CM"},
             "plays": [{"clock": {"displayValue": "67'"}, "substitution": True}],
             "stats": [{"name": "totalGoals", "value": 1}]},
            {"athlete": {"displayName": "Dudu"}, "starter": False, "subbedIn": True,
             "position": {"abbreviation": "SUB"},
             "plays": [{"clock": {"displayValue": "67'"}, "substitution": True}],
             "stats": [{"name": "totalGoals", "value": 0}]},
        ]}],
    }
    _, box = EspnProvider.parse_summary(summary, "bra.1", 123)
    rows = {r["player_name"]: r["minutes"] for r in box.get("player_stats") or []}
    assert rows.get("Victor Hugo") == 67 and rows.get("Dudu") == 23


def test_scout_mapeia_codigos_de_posicao_da_espn():
    from src.squad.positions import classify

    for code, want in (("F", "ST"), ("CD-L", "CB"), ("CM-R", "CM"), ("CF-L", "ST")):
        role, precise = classify(code, "espn")
        assert precise and role == want, (code, role)


def test_nivel_da_liga_com_artigo_certo():
    from src.scout import attributes as AT

    assert AT.level_label(60, 70, "Brasileirão Série A") == "abaixo do nível do Brasileirão Série A"
    assert AT.level_label(72, 70, "Série B") == "bom para a Série B"


def test_indice_de_jogadores_inclui_estatisticas_da_espn(tmp_path, monkeypatch):
    from src.data_hub.db import DataHubDB
    from src.ui.pages import players_search as PS

    db = DataHubDB(str(tmp_path / "t.db"))
    with db.connect() as c:
        c.execute("INSERT INTO matches (match_id, match_date, competition_name, season_name, home_team_name, "
                  "away_team_name, data_source) VALUES (901841148, '2026-12-03', 'Brasileirão Série A', '2026', "
                  "'Internacional', 'Bahia', 'espn')")
        c.execute("INSERT INTO match_player_stats (match_id, team_name, player_name, minutes, stats_json) "
                  "VALUES (901841148, 'Internacional', 'Alan Patrick', 90, '{}')")
    idx = PS.build_player_index(db)
    row = idx[idx["nome"] == "Alan Patrick"]
    assert len(row) == 1 and row.iloc[0]["fonte"] == "ESPN (estatísticas)"


def test_assistente_minutos_do_jogador_pela_sumula():
    from src.intelligence.lab_ai import brain as B
    from src.intelligence.lab_ai.benchmark import atletico_boca

    g = atletico_boca()
    md = B.h_player_minutes(g, "quantos minutos o Reserva ATL entrou jogou?")
    assert md and "25 min" in md and "entrou aos 65'" in md
    md = B.h_player_minutes(g, "quanto tempo o Merentiel ficou em campo?")
    assert md and "64 min" in md and "saiu aos 64'" in md
    assert B.h_player_minutes(g, "quem finalizou mais?") is None


def test_melhor_em_campo_sem_nota_usa_participacao_com_criterio():
    import pandas as pd

    from src.intelligence.lab_ai import router as RT

    ps = pd.DataFrame([
        {"team_name": "Bahia", "player_name": "Dudu", "position": "F", "minutes": 23,
         "stats": {"totalGoals": 1, "shotsOnTarget": 1}},
        {"team_name": "Bahia", "player_name": "Reserva", "position": "M", "minutes": 0, "stats": {}},
        {"team_name": "Atlético-MG", "player_name": "Éverson", "position": "G", "minutes": 90, "stats": {"saves": 4}},
    ])

    class C:
        box = {"player_stats": ps}
        pt = staticmethod(lambda x: x)

        def named_team(self, q):
            return None
    md = RT._best_by_contribution("quem jogou melhor?", C(), worst=False)
    assert "não publica nota" in md and "**Dudu**" in md and "não é nota" in md
    assert "não traz números individuais" not in md
    assert "não dá para apontar o pior" in RT._best_by_contribution("quem foi o pior?", C(), worst=True)
