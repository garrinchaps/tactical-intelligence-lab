"""Rodada 27s — leituras novas do Assistente (gol sofrido, defesa, troca hipotética, time de fora, preço do ponto forte,
escanteio, finalização, rede neural), interpretação escolhida pelo usuário, Paulinho lesionado, índice novo."""
import pandas as pd
import pytest


def _box_game():
    from src.intelligence.lab_ai.reasoning import Game

    players = pd.DataFrame({
        "team": ["Azul"] * 6 + ["Rubro"] * 6,
        "player": ["Goleiro A", "Zagueiro A", "Lateral A", "Volante A", "Meia A", "Atacante A",
                   "Goleiro R", "Zagueiro R", "Lateral R", "Volante R", "Gerson", "Atacante R"],
        "minutes": [90, 90, 90, 90, 70, 90, 90, 90, 90, 90, 30, 90],
        "rating": [6.0, 7.5, 6.8, 6.2, 6.5, 7.0, 5.9, 6.1, 6.0, 7.2, 6.3, 6.6],
        "matchstats.headers.tackles": [0, 4, 2, 5, 1, 0, 0, 1, 2, 3, 0, 0],
        "interceptions": [0, 3, 1, 2, 0, 0, 0, 1, 0, 2, 0, 0],
        "clearances": [1, 8, 2, 1, 0, 0, 2, 5, 1, 0, 0, 0],
        "dribbled_past": [0, 0, 1, 1, 0, 0, 0, 3, 2, 0, 0, 0],
        "duel_lost": [0, 1, 2, 3, 1, 2, 0, 6, 4, 1, 1, 2],
        "aerials_won": [0, 6, 1, 2, 0, 3, 0, 2, 0, 1, 0, 1],
        "totalShots": [0, 0, 0, 1, 2, 5, 0, 0, 0, 1, 1, 6],
    })
    lu = pd.DataFrame({"team_name": players["team"], "player_name": players["player"],
                       "position": ["GK", "CB", "RB", "DM", "AM", "ST"] * 2,
                       "is_starter": [1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 0, 1]})
    shots = pd.DataFrame({
        "team_name": ["Azul", "Azul", "Rubro", "Rubro", "Rubro", "Rubro", "Rubro"],
        "player_name": ["Atacante A", "Meia A", "Atacante R", "Atacante R", "Gerson", "Volante R", "Atacante R"],
        "minute": [20, 60, 10, 30, 70, 80, 85], "x": [110, 104, 90, 95, 88, 92, 116],
        "y": [20, 45, 40, 30, 50, 40, 35], "xg": [.3, .15, .03, .04, .02, .03, .2],
        "xgot": [.5, .4, 0, .02, 0, 0, .1],
        "outcome": ["Goal", "Goal", "Miss", "AttemptSaved", "Miss", "Miss", "AttemptSaved"],
        "situation": ["FastBreak", "RegularPlay", "RegularPlay", "RegularPlay", "RegularPlay", "FromCorner", "RegularPlay"],
        "shot_type": ["RightFoot", "Header", "RightFoot", "LeftFoot", "RightFoot", "Header", "Header"]})
    T = {"possession_pct": {"Azul": 38, "Rubro": 62}, "shots_total": {"Azul": 2, "Rubro": 5},
         "xg": {"Azul": .45, "Rubro": .32}, "tackles_won": {"Azul": 14, "Rubro": 6}, "interceptions": {"Azul": 8, "Rubro": 3},
         "fouls": {"Azul": 16, "Rubro": 9}, "aerials_won": {"Azul": 20, "Rubro": 10}, "corners": {"Azul": 2, "Rubro": 7},
         "touches_opp_box": {"Azul": 12, "Rubro": 14}, "shots_on_target": {"Azul": 2, "Rubro": 2}}
    tl = [{"minute": 20, "team": "Azul", "player": "Atacante A", "related": "Meia A", "type": "Goal"},
          {"minute": 60, "team": "Azul", "player": "Meia A", "related": "", "type": "Goal"}]
    return Game(home="Azul", away="Rubro", hs=2, as_=0, meta={"data_source": "fotmob"}, T=T, players=players,
                timeline=tl, shots=shots, lineups=lu)


def test_routes_pick_the_new_readings():
    from src.intelligence.lab_ai import scenarios as SC

    first = lambda q: (SC.routes(q) or [("",)])[0][0]  # noqa: E731
    assert first("onde ficou o buraco do time do rubro que permitiu o azul fazer o gol?") == "h_goal_hole"
    assert first("quem foi o jogador que foi mais influente defensivamente?") == "h_def_influence"
    assert first("se o arroyo fosse titular seria melhor que o gerson?") == "h_hypo_swap"
    assert first("O que o Internacional precisa fazer para vencer o cruzeiro?") == "h_outside_team"
    assert first("O que o fluminense faz bem, mas acaba deixando de fazer outras coisas importantes?") == "h_tradeoff"
    assert first("Qual equipe deveria explorar mais as cobranças de escanteio?") == "h_corner_rec"
    assert first("como aumentar a probabilidade de finalizar em situações difíceis para o goleiro") == "h_finish_hard"
    assert first("a rede neural analisou esse jogo?") == "h_neural"
    assert SC.routes("quem fez os gols?") == []


def test_goal_hole_and_defense_on_box_game():
    from src.intelligence.lab_ai import situations as ST

    g = _box_game()
    md = ST.h_goal_hole(g, "onde ficou o buraco do rubro que permitiu o azul fazer o gol?", "Rubro", {})
    assert "20'" in md and "contra-ataque" in md and "TRANSIÇÃO" in md and "de cabeça" in md
    assert ST.h_goal_hole(g, "quais erros viraram gol?", "Rubro", {}) is None
    md = ST.h_def_influence(g, "quem foi o mais influente defensivamente?", "Rubro", {})
    assert "Zagueiro A" in md.split("**Os números:**")[0] and "Goleiro" not in md


def test_outside_team_tradeoff_corner_finish_neural():
    from src.intelligence.lab_ai import situations as ST

    g = _box_game()
    assert ST.outside_team(g, "O que o Internacional precisa fazer para vencer o rubro?") == ("Internacional", "Rubro")
    assert ST.outside_team(g, "O que o azul precisa fazer para vencer o rubro?") is None
    md = ST.h_tradeoff(g, "o que o azul faz bem mas deixa de fazer?", "Azul", {})
    assert "faz falta" in md
    md = ST.h_corner_rec(g, "qual equipe deveria explorar mais os escanteios?", "Azul", {})
    assert "**Azul**" in md.split("**Os números:**")[0]
    md = ST.h_finish_hard(g, "como o rubro pode dificultar para o goleiro?", "Rubro", {})
    assert "de fora" in md and "Chegar mais perto" in md
    md = ST.h_neural(g, "a rede neural analisou esse jogo?", "Azul", {})
    assert md.startswith("**Resposta direta:** não") and "LANCES" in md


def test_hypo_swap_uses_season_numbers(monkeypatch):
    from src.intelligence.lab_ai import situations as ST

    g = _box_game()
    rows = {"Gerson": {"nome": "Gerson", "qualidade": 70, "posicao": "AM", "line_breaking_p90": 2.0,
                       "final_third_passes_p90": 3.0, "chances_created_p90": 1.0, "xa_p90": .1, "tackles_p90": 1.0,
                       "recoveries_p90": 4.0, "dispossessed_p90": 1.0},
            "Arroyo": {"nome": "Arroyo", "qualidade": 76, "posicao": "AM", "line_breaking_p90": 3.0,
                       "final_third_passes_p90": 5.0, "chances_created_p90": 2.0, "xa_p90": .2, "tackles_p90": 1.5,
                       "recoveries_p90": 5.0, "dispossessed_p90": .8}}
    monkeypatch.setattr(ST, "_season_row", lambda name, club: rows.get(name))
    md = ST.h_hypo_swap(g, "se o arroyo fosse titular seria melhor que o gerson?", "Rubro", {})
    assert "**Arroyo**" in md and "temporada" in md and "Arroyo 76 × Gerson 70" in md


def test_forced_intent_and_free_text_reuse_the_game():
    from src.intelligence.lab_ai import brain as B

    g = _box_game()
    r = B.respond("explica o jogo", g.meta, None, {}, force_intent="explorar", _game=g)
    assert r and r["intent"] == "explorar" and r["confianca"] == 1.0


def test_returning_from_injury_cap():
    from src.scout.overall import minutes_cap

    u = pd.DataFrame({"minutos_12m": [193, 193], "minutos_temporada_anterior": [3000, 0], "idade": [24, 24]})
    cap = minutes_cap(u)
    assert cap[0] > cap[1]                                  # Paulinho: lesão longa não derruba o teto como estreante


def test_lineup_cover_index_listed():
    from src.data_hub.db import SPEED_INDEXES

    assert any(n == "idx_lineups_player_team" for n, _ in SPEED_INDEXES)


def test_moved_elsewhere_memo(monkeypatch):
    from src.squad import data as D

    calls = []
    monkeypatch.setattr(D, "_moved_query", lambda db, names, last, teams: calls.append(1) or {"X"})
    D._MOVED_MEMO.clear()
    db = type("DB", (), {"path": "x.db"})()
    assert D.moved_elsewhere(db, {"X": "2026-01-01"}, ["Azul"]) == {"X"}
    assert D.moved_elsewhere(db, {"X": "2026-01-01"}, ["Azul"]) == {"X"}
    assert len(calls) == 1
