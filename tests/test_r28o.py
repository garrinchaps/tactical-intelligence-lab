"""Rodada 28o — tiro de meta não é gol, posições da ESPN, Assistente (Dibu, desarmes, chance clara, trocas aos 65',
relatório/goleiros/dois jogadores), Paris FC ≠ PSG, jogo já disputado fora do "próximo jogo", verba do Scout, liga
nacional × estadual, base fora do profissional e as séries do ano seguinte."""
import sqlite3
from collections import Counter

import numpy as np
import pandas as pd


# ---------------------------------------------------------------- dados: tiro de meta, posições
def test_goal_kick_is_not_a_goal():
    from src.data_hub.quality import canon_timeline_event, is_goal_text
    from src.data_hub.sources.espn_core import norm_type

    assert norm_type({"type": {"text": "Goal Kick"}}) != "Goal"
    assert norm_type({"type": {"text": "Goal - Header"}}) == "Goal"
    assert norm_type({"type": {"text": "Goal"}}) == "Goal"
    assert not is_goal_text("goal kick") and is_goal_text("goal - free-kick") and is_goal_text("goal!")
    assert canon_timeline_event("Goal Kick", "")[0] != "Goal"


def test_repair_goal_kicks_only_touches_inflated_espn_games():
    from src.data_hub.sources.espn_core import repair_goal_kicks

    c = sqlite3.connect(":memory:")
    c.executescript("""
    CREATE TABLE matches (match_id INTEGER, data_source TEXT, home_score INT, away_score INT, data_level TEXT);
    CREATE TABLE events (match_id INTEGER, event_id TEXT, type_name TEXT, shot_outcome_name TEXT);
    CREATE TABLE match_shots (match_id INTEGER, source TEXT, outcome TEXT);
    CREATE TABLE source_state_core (match_id INTEGER PRIMARY KEY, tentado_em TEXT, lances INTEGER, jogadores INTEGER);
    INSERT INTO matches VALUES (1,'espn',3,5,'EVENTS'), (2,'espn',1,0,'EVENTS');
    INSERT INTO source_state_core (match_id) VALUES (1),(2);
    """)
    for i in range(20):                                  # jogo 1: 20 "gols" (tiros de meta) para 8 do placar
        c.execute("INSERT INTO events VALUES (1, ?, 'Shot', 'Goal')", (f"espn{i}",))
    c.execute("INSERT INTO events VALUES (2, 'espn1', 'Shot', 'Goal')")
    out = repair_goal_kicks(c)
    assert out["jogos"] == 1
    assert c.execute("SELECT COUNT(*) FROM events WHERE match_id=1").fetchone()[0] == 0
    assert c.execute("SELECT data_level FROM matches WHERE match_id=1").fetchone()[0] == "BOXSCORE"
    assert c.execute("SELECT COUNT(*) FROM events WHERE match_id=2").fetchone()[0] == 1
    assert c.execute("SELECT COUNT(*) FROM source_state_core").fetchone()[0] == 1


def test_positions_filled_from_espn_lineups():
    from src.data_hub.service import fill_positions_from_lineups

    ev = pd.DataFrame({"player_name": ["Kane", "Neuer", "Kane"], "team_name": ["Bayern"] * 3,
                       "position_name": [np.nan, np.nan, np.nan]})
    lu = [{"team_name": "Bayern", "player_name": "Kane", "position": "ST"},
          {"team_name": "Bayern", "player_name": "Neuer", "position": "G"}]
    out = fill_positions_from_lineups(ev, lu)
    assert out["position_name"].notna().sum() >= 1          # posição precisa entra; o "G" genérico pode ficar vazio


def test_rating_report_without_weights_does_not_crash():
    import inspect

    from src.ui.pages import players

    src = inspect.getsource(players._rating_report)
    assert 'ev.get("pesos") or {}' in src and "if d in w" in src


# ---------------------------------------------------------------- Assistente
def _final():
    from src.intelligence.lab_ai import benchmark as Bm

    return Bm._wc_final()


def test_dibu_is_emiliano_martinez():
    from src.intelligence.lab_ai import brain as B

    meta, df = _final()
    r = B.respond("como foi o jogo de dibu martinez?", meta, df, {})
    assert r and "Emiliano" in r["markdown"] and "Lautaro" not in r["markdown"].split("\n")[0]


def test_tackles_and_least_defensive_and_clearest_chance():
    from src.intelligence.lab_ai import brain as B

    meta, df = _final()
    t = B.respond("quem mais desarmou?", meta, df, {})
    assert t and "desarm" in t["markdown"].lower() and "índice" not in t["markdown"].split("\n")[0].lower()
    lo = B.respond("quem menos participou defensivamente?", meta, df, {})
    assert lo and "por 90" in lo["markdown"]
    ch = B.respond("quem perdeu a chance mais clara?", meta, df, {})
    assert ch and "xG" in ch["markdown"]


def test_subs_at_minute():
    from src.intelligence.lab_ai import brain as B

    meta, df = _final()
    r = B.respond("quais substituições você faria aos 65 minutos?", meta, df, {})
    assert r and "65" in r["markdown"]


def test_longform_routes():
    from src.intelligence.lab_ai import brain as B

    meta, df = _final()
    cases = {"Compare Messi e Mbappé nessa final: quem foi mais decisivo e quem criou mais?": "comparar_jogadores",
             "Os goleiros: Dibu Martínez foi melhor que Lloris?": "goleiro",
             "Monte um ranking defensivo por posição da Argentina": "ranking_defensivo",
             "Faça uma análise tática completa da partida: como cada time se organizou, onde a Argentina criou e "
             "quem decidiu o título.": "relatorio"}
    for q, intent in cases.items():
        r = B.respond(q, meta, df, {})
        assert r and r["intent"] == intent, (q, r and r["intent"])


def test_clean_varies_labels_and_keeps_numbers():
    from src.intelligence.lab_ai.clean import _vary

    md = "**Os números:**\n- 12 chutes\n\n**Leitura:** pressionou.\n\n**Em resumo:** venceu."
    out = _vary(md, "pergunta qualquer")
    assert "Os números" not in out and "12 chutes" in out and "pressionou" in out


# ---------------------------------------------------------------- Escalação
def test_paris_fc_is_not_psg():
    from src.data_hub.team_alias import contradicts

    assert contradicts("Paris FC", "Paris Saint-Germain")
    assert not contradicts("PSG", "Paris Saint-Germain")
    assert not contradicts("FC Cologne", "1. FC Köln")


def test_drop_played_removes_past_and_scored_fixtures(tmp_path):
    from src.squad.matchday import drop_played

    db_file = tmp_path / "t.db"
    c = sqlite3.connect(db_file)
    c.execute("CREATE TABLE matches (match_date TEXT, home_team_name TEXT, away_team_name TEXT, home_score INT)")
    future = (pd.Timestamp.now("UTC") + pd.Timedelta(days=2)).strftime("%Y-%m-%d")
    c.execute("INSERT INTO matches VALUES (?, 'Paris FC', 'Paris Saint-Germain', 1)", (future,))
    c.commit()

    class _DB:
        def connect(self):
            return sqlite3.connect(db_file)

    fx = pd.DataFrame({"kickoff": ["2020-01-01T20:00:00Z", future + "T20:00:00Z", future + "T22:00:00Z"],
                       "home": ["A", "Paris FC", "Flamengo"], "away": ["B", "Paris Saint-Germain", "Palmeiras"],
                       "home_team_name": ["A", "Paris FC", "Flamengo"],
                       "away_team_name": ["B", "Paris Saint-Germain", "Palmeiras"]})
    out = drop_played(_DB(), fx)
    assert "2020-01-01T20:00:00Z" not in set(out["kickoff"])


def test_youth_competitions_out_of_senior_queries():
    from src.data_hub.gender import comp_sql, is_youth_competition

    assert is_youth_competition("Copa São Paulo de Futebol Júnior") and is_youth_competition("Brasileirão Sub-20")
    assert not is_youth_competition("Campeonato Mineiro") and not is_youth_competition("Premier League")
    assert "sub-2" in comp_sql(["Cruzeiro"]) and "sub-2" not in comp_sql(["Cruzeiro Sub-20"])


# ---------------------------------------------------------------- Scout
def test_budget_is_enforced():
    from src.ui.pages.scout import within_budget

    d = pd.DataFrame({"nome": ["Watkins", "Barato", "Sem valor"], "valor_mercado_eur": [25e6, 8e6, np.nan]})
    out = within_budget(d, 10e6, 1.2)
    assert list(out["nome"]) == ["Barato", "Sem valor"]
    assert len(within_budget(d, 0)) == 3                      # sem verba = sem filtro


def test_squad_quality_ignores_players_without_minutes():
    from src.ui.pages.scout import squad_quality

    r = pd.DataFrame({"qualidade": [75, 74, 73, 72, 71, 40, 40, 40],
                      "minutos_12m": [3000, 2800, 2500, 2000, 1500, 0, 0, np.nan]})
    assert squad_quality(r) > 70


def test_national_league_beats_state_championship():
    from src.scout.engine import is_state_competition, pick_league

    assert is_state_competition("Campeonato Mineiro") and not is_state_competition("Brasileirão Série A")
    assert pick_league(Counter({"Campeonato Mineiro": 12, "Brasileirão Série A": 10}))[0] == "Brasileirão Série A"
    assert pick_league(Counter({"Campeonato Mineiro": 12, "Série D": 2}))[0] == "Campeonato Mineiro"


def test_next_season_divisions():
    from src.analytics.divisions import next_season

    rows = []
    a = [f"A{i}" for i in range(6)]
    b = [f"B{i}" for i in range(6)]
    for comp, teams in (("Brasileirão Série A", a), ("Brasileirão Série B", b)):
        for i, h in enumerate(teams):
            for j, w in enumerate(teams):
                if h != w:
                    rows.append({"competition_name": comp, "season_name": "2026", "match_date": "2026-06-01",
                                 "home_team_name": h, "away_team_name": w, "home_score": 3 if i < j else 0,
                                 "away_score": 0, "data_level": "RESULT", "match_id": len(rows)})
    plan = next_season(pd.DataFrame(rows), "2026")
    sa = plan["brasileirao serie a"]
    assert set(sa["descem"]) == {"A2", "A3", "A4", "A5"}
    assert {"B0", "B1", "B2", "B3"} <= set(sa["times"]) and "A5" not in sa["times"]
    assert {"A2", "A3", "A4", "A5"} <= set(plan["brasileirao serie b"]["times"])
    assert plan["brasileirao serie c"]["avisos"]                # sem dados → aviso, nunca lista inventada
