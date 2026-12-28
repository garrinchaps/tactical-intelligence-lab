"""Rodada 34 — nível da competição desconhecido, com a liga conhecida, é o da liga; não 0,45.

Comparação das notas antes × depois na base real (execução 51801964341): vários atletas passavam a ter exatamente 54,5 de nível. A avaliação dos
Rankings não é ligada a quem tem homônimo no mercado (certo: não se chuta), e com ela ia embora o nível da competição. O cálculo da nota punha
0,45 no lugar e fazia média com o nível da liga: (0,45 + 0,64)/2 = 54,5 na Série B, 72,5 na Premier League. Ter um homônimo baixava a nota."""

import numpy as np
import pandas as pd
import pytest

from src.scout import overall as O, potential as PT, rating_engine as RE
from src.scout.evaluation import prior_level


def market(level, league="Premier League", n=24):
    rng = np.random.default_rng(7)
    return pd.DataFrame({"nome": [f"Atleta {i}" for i in range(n)], "papel": ["CM", "ST"] * (n // 2), "idade": [20.0] * n, "valor_mercado_eur": np.linspace(1e6, 6e7, n),
                         "clube_liga": league, "nivel_competicao_principal": level, "_perf_raw": rng.uniform(30, 90, n), "_conf": .7, "qualidade": 70.0,
                         "minutos_12m": 2000.0, "minutos": 5000.0, "rating_12m": rng.uniform(6.5, 7.6, n)})


@pytest.mark.parametrize("league", ["Premier League", "Brasileirão Série B", "Championship"])
def test_sem_o_nivel_medido_vale_o_da_liga_conhecida(league):
    t = prior_level(league)
    got = O.components(market(np.nan, league))
    want = O.components(market(t, league))
    assert got["L"].eq(round(100 * t, 1)).all()
    pd.testing.assert_series_equal(got["_rating_adj"], want["_rating_adj"])
    pd.testing.assert_series_equal(got["_perf_adj"], want["_perf_adj"])


def test_o_nivel_medido_continua_dividido_com_o_da_tabela():
    assert O.components(market(.7))["L"].eq(round(50 * (.7 + prior_level("Premier League")), 1)).all()


@pytest.mark.parametrize("league", ["", None])
def test_sem_nivel_e_sem_liga_fica_o_valor_declarado(league):
    assert O.components(market(np.nan, league))["L"].eq(45.0).all()


def test_o_potencial_e_os_atributos_usam_a_mesma_regra():
    t = prior_level("Premier League")
    a, b = (PT.signals(u, pd.Series("MID", index=u.index)) for u in (market(np.nan), market(t)))
    pd.testing.assert_series_equal(a["minutos_nivel"], b["minutos_nivel"])
    ra, rb = (RE.attributes(market(x))["dificuldade_ajuste"] for x in (np.nan, t))
    pd.testing.assert_series_equal(ra, rb)
