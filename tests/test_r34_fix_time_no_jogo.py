"""Rodada 34 — o mesmo time escrito de dois jeitos no MESMO jogo não apaga a escalação do atleta.

Sondagem 51717089700 na base real: em 450.045 atuações da FotMob (22.063 partidas, 1 em cada 3) a fonte escreve o time de um
jeito na escalação e de outro nos números do jogador. `player_games` ligava as duas tabelas pelo nome do time: o atleta ficava
sem posição, "titular" virava palpite pelos minutos e a posse do time não entrava. Agora a ligação é pelo LADO do jogo
(mandante ou visitante); nome que não dá para situar continua como lacuna, nunca vira visitante por falta de opção."""

import json

import pandas as pd
import pytest

from src.scout import evaluation as EV

XI = {"GK": "GK", "RB": "RB", "CB1": "CB", "CB2": "CB", "LB": "LB", "DM": "DM", "CM": "CM", "AM": "AM", "RW": "RW", "LW": "LW", "ST": "ST"}
NAMES = ["Abelardo", "Benicio", "Caetano", "Damiao", "Eliseu", "Fausto", "Genaro", "Horacio", "Inacio", "Justino", "Leonel"]


def _db(tmp_path, home=("Man Utd",) * 4, away=("Leeds",) * 4, players=None, poss=(60.0, 40.0), src="fotmob", score=(2, 0), form="4-3-3"):
    """Um jogo. `home`/`away` = como o time está escrito em (partida, estatística do time, escalação, números do atleta).
    `players`: {lado: [(nome, posição na escalação ou None, titular, minutos)]}."""
    from src.data_hub.db import DataHubDB

    players = players or {s: [(f"{p} {n}", pos, 1, 90) for n, pos in zip(NAMES, XI.values())] for s, p in (("h", "Joao"), ("a", "Pedro"))}
    db = DataHubDB(db_path=tmp_path / "t.db", schema_path="database/schema.sql")
    with db.connect() as conn:
        conn.execute("INSERT INTO matches (match_id, match_date, competition_name, season_name, home_team_name, away_team_name, home_score,"
                     " away_score, data_level, data_source) VALUES (1,'2026-03-01','Liga','2026',?,?,?,?,'BOXSCORE',?)",
                     (home[0], away[0], *score, src))
        for names, side, pc in ((home, "h", poss[0]), (away, "a", poss[1])):
            conn.execute("INSERT INTO match_team_stats (match_id, team_name, stat_key, value) VALUES (1,?,'possession_pct',?)", (names[1], pc))
            for name, pos, starter, minutes in players[side]:
                if pos is not None:
                    conn.execute("INSERT INTO match_lineups (match_id, team_name, player_name, position, is_starter, formation) "
                                 "VALUES (1,?,?,?,?,?)", (names[2], name, pos, starter, form))
                conn.execute("INSERT INTO match_player_stats (match_id, team_name, player_name, position, minutes, stats_json) "
                             "VALUES (1,?,?,?,?,?)", (names[3], name, "GK" if pos == "GK" else "", minutes, json.dumps({"totalGoals": 0})))
    return db


def games(db):
    return EV.player_games(db, since="2026-01-01").set_index(["team_name", "player_name"]).sort_index()


SPELLINGS = {
    "escalação com o nome longo": ("Man Utd", "Man Utd", "Manchester United", "Man Utd"),
    "números com o nome longo": ("Man Utd", "Man Utd", "Man Utd", "Manchester United"),
    "um jeito em cada tabela": ("Atletico Goianiense", "Atlético-GO", "Atlético Goianiense", "AC Goianiense"),
}


@pytest.mark.parametrize("case", sorted(SPELLINGS))
def test_posicao_titular_posse_e_adversario_com_o_time_escrito_de_outro_jeito(tmp_path, case):
    home = SPELLINGS[case]
    g = games(_db(tmp_path, home=home))
    h, a = g.loc[home[3]], g.loc["Leeds"]
    assert h["role"].tolist() == a["role"].tolist() == [XI[k] for k in XI]             # nomes em ordem alfabética = ordem do XI
    assert (h["team_poss"] == 60).all() and (a["team_poss"] == 40).all()
    assert h["home"].all() and not a["home"].any()
    assert (h["opponent"] == "Leeds").all() and (a["opponent"] == home[0]).all()
    assert (h["result"] == "V").all() and (a["result"] == "D").all()


def test_titular_vem_da_escalacao_e_nao_dos_minutos(tmp_path):
    """Titular que saiu aos 40' e reserva que entrou aos 20': a regra dos 60 minutos troca os dois."""
    pl = {"h": [("Joao Abelardo", "ST", 1, 40), ("Joao Benicio", "SUB", 0, 70)], "a": [("Pedro Abelardo", "ST", 1, 90)]}
    g = games(_db(tmp_path, home=("Man Utd", "Man Utd", "Manchester United", "Man Utd"), players=pl))
    assert g.loc[("Man Utd", "Joao Abelardo"), "starter"] == 1 and g.loc[("Man Utd", "Joao Benicio"), "starter"] == 0


def test_homonimos_nos_dois_times_ficam_cada_um_com_a_sua_escalacao(tmp_path):
    pl = {"h": [("Rodrigo Silva", "CB", 1, 90)], "a": [("Rodrigo Silva", "ST", 1, 90)]}
    g = games(_db(tmp_path, home=("Man Utd", "Man Utd", "Manchester United", "Man Utd"), away=("Leeds", "Leeds", "Leeds United", "Leeds"), players=pl))
    assert g.loc[("Man Utd", "Rodrigo Silva"), "role"] == "CB" and g.loc[("Leeds", "Rodrigo Silva"), "role"] == "ST"


def test_um_time_reconhecido_basta_para_situar_o_outro(tmp_path):
    """"Milan" e "AC Milan" se parecem; "Internazionale" não se parece com "Inter": quem sobra é o outro lado."""
    g = games(_db(tmp_path, home=("Inter",) * 2 + ("Internazionale Milano", "FC Internazionale"), away=("Milan", "Milan", "AC Milan", "Milan")))
    assert set(g.loc["FC Internazionale", "opponent"]) == {"Milan"} and g.loc["FC Internazionale", "home"].all()
    assert set(g.loc["FC Internazionale", "role"]) == set(XI.values())


def test_os_atletas_dizem_de_que_time_e_o_nome_desconhecido(tmp_path):
    """Nenhum dos dois nomes se parece com os do jogo, mas os onze de "Zeta" são os escalados por "Alfa"."""
    g = games(_db(tmp_path, home=("Alfa", "Alfa", "Alfa", "Zeta"), away=("Beta", "Beta", "Beta", "Omega")))
    assert (g.loc["Zeta", "opponent"] == "Beta").all() and (g.loc["Omega", "result"] == "D").all() and (g.loc["Zeta", "team_poss"] == 60).all()


def test_nome_que_nao_da_para_situar_vira_lacuna_e_nao_visitante(tmp_path):
    g = games(_db(tmp_path, home=("Alfa", "Alfa", "Zeta", "Zeta"), away=("Beta", "Beta", "Omega", "Omega")))
    assert g["opponent"].isna().all() and g["result"].isna().all() and g["home"].isna().all() and g["team_poss"].isna().all()
    ag = EV.aggregate(g.reset_index(), {})
    assert (ag["games_home"] == 0).all() and (ag["games_away"] == 0).all() and (ag["games"] == 1).all()
    assert set(g["role"]) == set(XI.values())                          # o nome do atleta é único no jogo: a posição é dele


def test_sem_escalacao_continua_a_regra_dos_minutos(tmp_path):
    pl = {"h": [("Joao Abelardo", None, None, 75), ("Joao Benicio", None, None, 30)], "a": [("Pedro Abelardo", "ST", 1, 90)]}
    g = games(_db(tmp_path, players=pl))
    assert g.loc[("Man Utd", "Joao Abelardo"), "starter"] == 1 and g.loc[("Man Utd", "Joao Benicio"), "starter"] == 0
    assert g.loc[("Man Utd", "Joao Abelardo"), "role"] == ""


def test_desenho_da_espn_tambem_e_ligado_pelo_lado(tmp_path):
    """O volante do 4-2-3-1 ("LM"/"RM" na ESPN) só é lido certo com o desenho do próprio time."""
    codes = ["G", "RB", "CD-R", "CD-L", "LB", "RM", "LM", "AM-R", "AM", "AM-L", "F"]
    pl = {s: [(f"{p} {n}", c, 1, 90) for n, c in zip(NAMES, codes)] for s, p in (("h", "Joao"), ("a", "Pedro"))}
    g = games(_db(tmp_path, home=("Atlético-MG", "Atlético-MG", "Atlético-MG", "Atlético Mineiro"), players=pl, src="espn", form="4-2-3-1"))
    assert g.loc[("Atlético Mineiro", "Joao Fausto"), "role"] == g.loc[("Leeds", "Pedro Fausto"), "role"] == "DM"


def test_o_mesmo_nome_em_todas_as_tabelas_nao_muda_nada(tmp_path):
    g = games(_db(tmp_path))
    assert g["role"].tolist() == 2 * list(XI.values()) and g["starter"].eq(1).all() and set(g["team_poss"]) == {60.0, 40.0}
    assert pd.api.types.is_bool_dtype(g["home"].dropna().astype(bool))
