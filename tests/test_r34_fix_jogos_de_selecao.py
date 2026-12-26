"""Rodada 34 — os jogos pela seleção principal: a mesma partida em duas fontes conta uma vez, e dois atletas de mesmo nome não se somam.

A Copa do Mundo, a Liga das Nações e as eliminatórias estão na ESPN e na FotMob. `senior_caps` contava `match_id` diferentes: um jogo virava
dois, e o piso do potencial do convocado de até 23 anos (80 + 1,5 por jogo na seleção de elite) subia com partida repetida."""

import json
from datetime import date, timedelta

import pandas as pd
import pytest

from src.scout import engine as E

FIRST = ["Abelardo", "Benicio", "Caetano", "Damiao", "Eliseu", "Fausto", "Genaro", "Horacio", "Inacio", "Justino", "Leonel"]
BRA, ARG = [f"{f} Alves" for f in FIRST], [f"{f} Quiroga" for f in FIRST]
DAY = lambda n: (date.today() - timedelta(days=n)).isoformat()


def game(mid, src, home="Brazil", away="Argentina", days=30, comp="Copa do Mundo", hx=BRA, ax=ARG, score=(2, 1), ids=False, stats=True):
    return dict(mid=mid, src=src, teams=(home, away), day=DAY(days), comp=comp, xi=(hx, ax), score=score, ids=ids, stats=stats)


def base(tmp_path, *games):
    from src.data_hub.db import DataHubDB

    db = DataHubDB(db_path=tmp_path / "t.db", schema_path="database/schema.sql")
    with db.connect() as conn:
        for m in games:
            conn.execute("INSERT INTO matches (match_id, match_date, competition_name, season_name, home_team_name, away_team_name, home_score, away_score,"
                         " data_level, data_source) VALUES (?,?,?,'2026',?,?,?,?,'BOXSCORE',?)", (m["mid"], m["day"], m["comp"], *m["teams"], *m["score"], m["src"]))
            for side, (team, names) in enumerate(zip(m["teams"], m["xi"])):
                for i, name in enumerate(names):
                    conn.execute("INSERT INTO match_lineups (match_id, team_name, player_name, position, is_starter) VALUES (?,?,?,'CB',1)", (m["mid"], team, name))
                    if m["stats"]:
                        extra = {"fotmob_id": 1000 + 100 * side + i} if m["ids"] else {}
                        conn.execute("INSERT INTO match_player_stats (match_id, team_name, player_name, minutes, stats_json) VALUES (?,?,?,90,?)",
                                     (m["mid"], team, name, json.dumps({"totalShots": 1, **extra})))
    return db


def caps(db, name="abelardo alves"):
    c = E.senior_caps(db)
    return c[c["core"].eq(name)]


def test_a_mesma_partida_em_duas_fontes_conta_uma_vez(tmp_path):
    c = caps(base(tmp_path, game(1, "fotmob", ids=True), game(2, "espn", home="Brasil")))
    assert c["selecao_principal_jogos"].tolist() == [1] and c["selecao_principal_min"].tolist() == [90.0]
    assert c["fotmob_id"].tolist() == [1000]


def test_vale_tambem_quando_uma_fonte_so_tem_a_escalacao(tmp_path):
    c = caps(base(tmp_path, game(1, "fotmob", ids=True), game(2, "espn", stats=False)))
    assert c["selecao_principal_jogos"].tolist() == [1] and c["selecao_principal_min"].tolist() == [90.0]


def test_o_atleta_com_duas_grafias_tem_uma_conta_so(tmp_path):
    other = ["Abelardo Henrique Alves", *BRA[1:]]
    c = E.senior_caps(base(tmp_path, game(1, "fotmob", ids=True), game(2, "espn", hx=other), game(3, "fotmob", days=60, ids=True), game(4, "espn", days=60, hx=other)))
    c = c[c["core"].str.startswith("abelardo") & c["core"].str.endswith("alves")]
    assert c["selecao_principal_jogos"].tolist() == [2]


def test_partidas_diferentes_continuam_somando(tmp_path):
    c = caps(base(tmp_path, game(1, "fotmob", ids=True), game(2, "espn", days=34), game(3, "fotmob", days=60, comp="Amistosos internacionais", ids=True)))
    assert c["selecao_principal_jogos"].tolist() == [3] and c["selecao_principal_min"].tolist() == [270.0]


def test_dois_atletas_de_mesmo_nome_em_duas_selecoes_nao_se_somam(tmp_path):
    db = base(tmp_path, game(1, "fotmob"), game(2, "fotmob", days=60), game(3, "fotmob", home="Portugal", away="Uruguay", days=45, hx=["Abelardo Alves", *[f"{f} Lopes" for f in FIRST[1:]]],
                                                                          ax=[f"{f} Suarez" for f in FIRST]))
    u = pd.DataFrame([{"nome": "Abelardo Alves", "_core": "abelardo alves", "clube": "Santos", "nacionalidade": n} for n in ("Brazil",)])
    for land, games in (("Brazil", 2), ("Portugal", 1)):
        assert E.merge_senior(u.assign(nacionalidade=land), E.senior_caps(db))["selecao_principal_jogos"].tolist() == [games]
    for land in ("Chile", None):                                                    # outro país, ou país desconhecido com dois candidatos: lacuna
        assert E.merge_senior(u.assign(nacionalidade=land), E.senior_caps(db))["selecao_principal_jogos"].isna().all()


def test_sem_pais_no_cadastro_vale_o_nome_de_uma_selecao_so(tmp_path):
    u = pd.DataFrame([{"nome": "Abelardo Alves", "_core": "abelardo alves", "clube": "Santos", "nacionalidade": None}])
    assert E.merge_senior(u, E.senior_caps(base(tmp_path, game(1, "fotmob"))))["selecao_principal_jogos"].tolist() == [1]


@pytest.mark.parametrize("comp,games", [("Eurocopa", 1), ("Eliminatórias da Eurocopa", 1), ("Eurocopa Sub-21", 0), ("Copa do Mundo Feminina", 0), ("Copa do Mundo Sub-17", 0)])
def test_quais_competicoes_contam_como_selecao_principal(tmp_path, comp, games):
    c = E.senior_caps(base(tmp_path, game(1, "fotmob", home="Spain", away="Portugal", comp=comp)))
    assert (0 if c.empty else c["selecao_principal_jogos"].max()) == games
