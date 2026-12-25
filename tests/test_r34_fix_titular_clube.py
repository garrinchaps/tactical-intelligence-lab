"""Revisão do ChatGPT no PR #52, P1-1: o titular do clube novo era escolhido pelos minutos TOTAIS do jogador na janela
(todos os clubes somados) — um atleta com 2.800 min no clube anterior e 250 no atual virava o "titular" do atual."""

import pandas as pd

from src.validation import backtest as B
from tests.test_r29_validacao import TEAMS, _make_db, _name


def _state():
    # "a": 2.800 min no Clube W + 250 no Clube X (último clube = X); "b": 1.500 min, todos no Clube X.
    st = pd.DataFrame({"core": ["a", "b"], "family": ["ST", "ST"], "ultimo_time": ["Clube X", "Clube X"],
                       "minutos": [3050, 1500], "modelo": [90.0, 60.0]})
    cm = pd.DataFrame({"core": ["a", "a", "b"], "team_name": ["Clube W", "Clube X", "Clube X"],
                       "family": ["ST", "ST", "ST"], "minutos_clube": [2800, 250, 1500]})
    return {"2024-07-01": st, ("clube", "2024-07-01"): cm}


def test_titular_pelos_minutos_no_proprio_clube():
    t = B._starter_before(_state(), "2024-07-01", "Clube X", "ST", "novo", {})
    assert t == {"modelo": 60.0, "minutos": 1500.0}           # o titular real de X, não quem jogou em W


def test_minutos_so_na_funcao_dentro_do_clube():
    cache = _state()
    cache[("clube", "2024-07-01")].loc[2, "family"] = "CB"     # "b" jogou de zagueiro no X
    assert B._starter_before(cache, "2024-07-01", "Clube X", "ST", "novo", {}) == {}   # ninguém tem 450 min de ST no X


def test_tabela_de_minutos_por_clube_com_transferencia_na_janela(tmp_path):
    """Atleta 0 sai do Aurora para o Estrela no meio da janela: a tabela separa os minutos de cada clube e só conta
    jogos ANTES do corte."""
    cut = "2024-07-01"
    db, _ = _make_db(tmp_path, moves={0: ("2024-05-06", TEAMS[4])}, name="t.db")
    g, _m = B.load_games(db, "2023-01-01")
    cm = B.club_minutes_at(g, cut)
    me = cm[cm["core"] == g.loc[g["player_name"] == _name(0), "core"].iloc[0]].set_index("team_name")["minutos_clube"]
    w = g[(g["day"] < cut) & (g["day"] >= B._shift(cut, -B.LOOKBACK_DAYS)) & (g["player_name"] == _name(0))]
    assert me[TEAMS[0]] == w.loc[w["team_name"] == TEAMS[0], "minutes"].sum() > 0
    assert me[TEAMS[4]] == w.loc[w["team_name"] == TEAMS[4], "minutes"].sum() > 0
    assert me[TEAMS[4]] < me[TEAMS[0]]
    later = g[g["day"] >= cut]
    assert not later.empty and B.club_minutes_at(pd.concat([g[g["day"] < cut]]), cut).equals(cm)


def test_quem_ja_saiu_do_clube_nao_e_titular():
    cache = _state()
    cache["2024-07-01"].loc[1, "ultimo_time"] = "Clube Z"    # "b" jogou 1.500 min no X mas saiu antes do corte
    assert B._starter_before(cache, "2024-07-01", "Clube X", "ST", "novo", {}) == {}   # "a" tem só 250 no X
