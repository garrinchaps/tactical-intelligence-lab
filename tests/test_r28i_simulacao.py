"""SIMULATION-SCOPE-001: a simulação pelas chances mostra os três estados, soma 100% e diz o horizonte."""
import re

import pandas as pd

from src.intelligence.lab_ai import reasoning as R


def _game(hs, as_, shots, events=None):
    g = R.Game("Argentina", "França", hs, as_, {}, T={"xg": {"Argentina": 3.3, "França": 2.3}})
    g.shots = pd.DataFrame(shots)
    g.events = events
    return g


SHOTS = ([{"team_name": "Argentina", "xg": .45, "minute": m} for m in (10, 23, 36, 80, 108)]
         + [{"team_name": "França", "xg": .4, "minute": m} for m in (71, 80, 81, 118)])


def _nums(txt):
    return [int(x) for x in re.findall(r"(\d+)%", txt)]


def test_empate_mostra_tres_estados_somando_100():
    g = _game(3, 3, SHOTS)
    line = R.wp_line(g, R.win_probabilities(g))
    vals = _nums(line)
    assert len(vals) == 3 and sum(vals) == 100
    assert "empate" in line and "contrafactual" in line and "não é o resultado" in line


def test_resposta_de_merecimento_em_jogo_empatado_traz_o_empate():
    g = _game(3, 3, SHOTS)
    txt = R.r_deserved(g, "quem mereceu?", "")
    direct = txt.split("**Os números:**")[0]
    assert "empate" in direct and sum(_nums(direct)) == 100


def test_horizonte_120_com_prorrogacao_sem_pênaltis():
    ev = pd.DataFrame({"period": [1, 2, 3, 4, 5], "type_name": ["Pass"] * 5})
    g = _game(3, 3, SHOTS, events=ev)
    wp = R.win_probabilities(g)
    assert wp["horizonte"] == 120
    assert "120 min com prorrogação, sem a disputa de pênaltis" in R.wp_line(g, wp)


def test_horizonte_90_em_jogo_normal():
    shots = [s for s in SHOTS if s["minute"] <= 90]
    g = _game(2, 1, shots)
    wp = R.win_probabilities(g)
    assert wp["horizonte"] == 90 and "90 min" in R.wp_line(g, wp)


def test_arredondamento_soma_100():
    for vals in ([.333, .333, .334], [.475, .245, .28], [1.0, 0, 0], [.005, .99, .005]):
        assert sum(R._shares_100(vals)) == 100


def test_r28j_arredondamento_com_valores_invalidos():
    import math
    from src.intelligence.lab_ai import reasoning as R

    for bad in ([0, 0, 0], [math.nan, .5, .5], [math.inf, .2, .1], [-0.1, .6, .5], [None, .5, .5], [], ["x", 1, 1]):
        assert R._shares_100(bad) is None, bad
    assert R._shares_100([1.0, 0, 0]) == [100, 0, 0]          # zero legítimo em um dos estados
    assert R._shares_100([1 / 3, 1 / 3, 1 / 3]) == [34, 33, 33]
    assert sum(R._shares_100([0.004, 0.003, 0.993])) == 100
    # a linha do Assistente some (não inventa) quando a simulação não devolveu números válidos
    assert R.wp_line(None, {"home": math.nan, "draw": 0.3, "away": 0.3}) is None
    assert R.wp_line(None, {"home": 0, "draw": 0, "away": 0}) is None
