"""Rodada 34 — Comparar e "Scout por 90" da página do jogador: jogo medido em que ele não teve a ação conta como zero.

A FotMob não escreve o zero. As duas telas dividiam só pelos jogos em que o atleta TINHA o número: quem finalizou em metade dos jogos saía com o dobro
de finalizações e de xG por 90. O contrário do erro dos Rankings, com a mesma causa: não perguntar se a PARTIDA mediu."""

import json

import pandas as pd
import pytest

from src.data_hub.db import DataHubDB
from src.scout import measured as M
from src.ui.pages import compare as CP
from src.ui.pages import players_search as PS

PASS = {"accurate_passes": 20, "accurate_passes_total": 25}
SHOT = {**PASS, "xg": .4, "totalShots": 2}


class Service:
    def __init__(self, db):
        self.db = db


@pytest.fixture
def db(tmp_path, monkeypatch):
    """Dez jogos: o atleta finaliza em quatro dos oito com xG; nos dois últimos a partida não tem xG para ninguém."""
    base = DataHubDB(tmp_path / "x.db")
    with base.connect() as c:
        for i in range(10):
            day = str((pd.Timestamp.today() - pd.Timedelta(days=7 * (i + 1))).date())
            c.execute("INSERT INTO matches (match_id, match_date, competition_name, season_name, home_team_name, away_team_name, home_score, away_score, "
                      "data_level, data_source) VALUES (?,?,'Liga X','2026','Azul','Verde',1,0,'BOXSCORE','fotmob')", (100 + i, day))
            rows = [("Fulano", SHOT if i < 4 else PASS), ("Beltrano", SHOT if i < 8 else PASS), ("Goleiro", {**PASS, "saves": 3})]
            for name, stats in rows:
                c.execute("INSERT INTO match_player_stats (match_id, team_name, player_name, minutes, rating, stats_json) VALUES (?,'Azul',?,90,7.0,?)",
                          (100 + i, name, json.dumps({"fotmob_id": len(name), "minutes": 90, **stats})))
    import src.ui.context as C

    monkeypatch.setattr(C, "get_service", lambda: Service(base))
    monkeypatch.setattr(CP, "_NAME_VARIANTS", {})
    return base


def test_o_que_cada_partida_mediu_na_linha_e_no_gol(db):
    seen = M.seen_in(db, [100, 109])
    assert "xg" in seen[(100, False)] and "xg" not in seen[(109, False)] and "saves" not in seen[(100, False)] and "saves" in seen[(100, True)]
    assert M.with_zeros(PASS, 100, seen) == {**PASS, "xg": 0.0, "totalShots": 0.0} and M.with_zeros(PASS, 109, seen) == PASS
    with db.connect() as c:
        c.execute("UPDATE match_player_stats SET stats_json = '{quebrado' WHERE match_id = 109 AND player_name = 'Beltrano'")
    assert "accurate_passes" in M.seen_in(db, [109])[(109, False)]                    # texto quebrado de um não derruba a leitura
    assert M.with_zeros({}, 100, seen) == {} and M.seen_in(db, []) == {}              # linha vazia: nada foi medido para ele


def test_comparar_conta_os_jogos_medidos_em_que_ele_nao_finalizou(db):
    CP._fotmob_player.clear()
    r = CP._fotmob_player(("Fulano",), 40, "v", "Azul")
    assert r["per90"]["xg"] == pytest.approx(.2) and r["per90"]["totalShots"] == pytest.approx(1)      # antes 0,4 e 2
    assert r["jogos_por_numero"]["xg"] == 8 and r["minutos_por_numero"]["xg"] == 720 and r["totais"]["xg"] == pytest.approx(1.6)
    assert r["per90"]["accurate_passes"] == pytest.approx(20) and "saves" not in r["per90"]


def test_pagina_do_jogador_usa_a_mesma_conta(db):
    PS._box_games.clear()
    g = PS._box_games(("Fulano",), "Azul", "v")
    assert g["xg"].notna().sum() == 8 and g["xg"].sum() == pytest.approx(1.6) and g["totalShots"].sum() == 8
    rows = PS._per90_rows(g).set_index("Indicador")
    assert rows.at["xG", "Por 90"] == .2 and rows.at["xG", "Jogos medidos"] == 8
