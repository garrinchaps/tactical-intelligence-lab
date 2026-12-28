"""Rodada 34 — aproveitamento (%): certos e tentados têm de vir das MESMAS partidas.

Na base real a ESPN publica dribles tentados em 70,5% das atuações e certos em 43,1% (sondagem 51809583197). Somando cada um onde aparece, quem
acerta metade dos dribles saía com 25%: tentativa sem o certo contava como erro. Com a FotMob fechada, a parte da ESPN na conta só cresce."""

import numpy as np
import pandas as pd
import pytest

from src.scout import engine as E
from src.scout import evaluation as EV
from tests.test_r34_fix_cobertura_partida import one, season
from tests.test_r34_fix_por90_medido import _pasta, athlete, base  # noqa: F401  (fixture)

BOTH = {"accurate_passes": 30, "accurate_passes_total": 40, "successful_dribbles": 2, "dribbles_succeeded_total": 4, "duel_won": 6, "duel_lost": 4}
TRIED = {"accurate_passes": 30, "accurate_passes_total": 40, "dribbles_succeeded_total": 4, "duel_lost": 4}


def test_scout_tentativa_sem_o_certo_medido_nao_conta_como_erro(tmp_path):
    games = [("espn", "Liga", BOTH, BOTH, BOTH)] * 4 + [("espn", "Copa", TRIED, TRIED, TRIED)] * 4
    r = athlete(E.load_player_history(base(tmp_path, games), days=1825))
    assert r["dribble_pct"] == 50 and r["dribble_pct_w"] == 50                       # antes 25
    assert r["duel_rate_pct"] == 60 and r["duel_rate_pct_w"] == 60                   # antes 42,9: derrotas de oito jogos, vitórias de quatro
    assert r["pass_rate_pct"] == 75 and r["dribbles_tot"] == 32                      # o total continua sendo tudo o que foi contado


def test_scout_zero_certo_num_jogo_medido_continua_sendo_erro(tmp_path):
    """O companheiro acertou, então a partida mediu: quem não acertou nenhum tem 0 de 4 naquele jogo."""
    missed = {k: v for k, v in BOTH.items() if k != "successful_dribbles"}
    games = [("fotmob", "Liga", BOTH, BOTH, BOTH)] * 2 + [("fotmob", "Liga", missed, BOTH, BOTH)] * 2
    assert athlete(E.load_player_history(base(tmp_path, games), days=1825))["dribble_pct"] == 25


def test_scout_sem_nenhum_jogo_com_os_dois_numeros_e_lacuna(tmp_path):
    r = athlete(E.load_player_history(base(tmp_path, [("espn", "Liga", TRIED, TRIED, TRIED)] * 6), days=1825))
    assert pd.isna(r["dribble_pct"]) and pd.isna(r["duel_rate_pct"]) and pd.isna(r["dribble_pct_w"])


def test_rankings_usam_as_mesmas_partidas_nos_dois_lados_da_conta():
    g = season(rounds=10)
    half = g["match_id"] < 500
    g.loc[~half, "drb"] = np.nan                                                     # cinco rodadas só com as tentativas
    g.loc[~half, "duel_w"] = np.nan
    a, b = one(EV.aggregate(g, {}), "Liga X T1 J4"), one(EV.aggregate(g[half], {}), "Liga X T1 J4")
    assert a["drb_pct"] == pytest.approx(b["drb_pct"]) and a["duel_pct"] == pytest.approx(b["duel_pct"]) and pd.notna(a["drb_pct"])


def test_rankings_pouco_medido_dos_dois_lados_e_lacuna():
    g = season(rounds=10)
    g.loc[g["match_id"] >= 200, "drb"] = np.nan                                      # certos em 2 de 10 jogos
    assert pd.isna(one(EV.aggregate(g, {}), "Liga X T1 J4")["drb_pct"])


def test_com_tudo_medido_o_resultado_e_o_de_antes():
    g = season(rounds=10)
    out = one(EV.aggregate(g, {}), "Liga X T1 J4")
    mine = g[g["player_name"] == "Liga X T1 J4"]
    assert out["drb_pct"] == pytest.approx(100 * mine["drb"].sum() / mine["drb_t"].sum())
    assert out["duel_pct"] == pytest.approx(100 * mine["duel_w"].sum() / (mine["duel_w"].sum() + mine["duel_l"].sum()))
