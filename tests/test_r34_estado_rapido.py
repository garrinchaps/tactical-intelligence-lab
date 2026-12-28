"""3ª conferência do PR #52 — o estado de uma data ficou mais rápido para o corte EXATO valer em todas as contratações.
Nenhum número muda: cada atalho é comparado com a versão antiga, escrita aqui."""

import re

import numpy as np
import pandas as pd
import pytest

from src.scout import evaluation as EV


def _old_prior(comp):
    c = EV._fold(comp)
    for pat, v in EV.TIERS:
        if re.search(EV._fold(pat), c):
            return v
    return .6


def _old_factors(players):
    comps = sorted(players["comp"].dropna().unique())
    prior = {c: _old_prior(c) for c in comps}
    p = players[(players["minutes"] >= 270) & players["rating"].notna()]
    pairs = {c: [] for c in comps}
    for _core, x in p.groupby("core"):
        if x["comp"].nunique() < 2:
            continue
        xs = x.groupby("comp")["rating"].mean()
        for c, v in xs.items():
            pairs[c].append(float(v - xs.mean()))
    rows = []
    for c in comps:
        d, n = pairs[c], len(pairs[c])
        est = prior[c] - 0.25 * float(np.mean(d)) if n else prior[c]
        w = n / (n + 20)
        rows.append({"comp": c, "nivel": round(float(np.clip((1 - w) * prior[c] + w * est, .25, 1.0)), 3),
                     "nivel_previo": prior[c], "pares": n, "base": "estimativa prévia" if n == 0 else
                     f"prévia + {n} jogador(es) em duas competições"})
    return pd.DataFrame(rows)


def _players(n=900, seed=4):
    rng = np.random.default_rng(seed)
    comps = np.array(["Premier League", "Serie B", "Brasileirão Série A", "Liga X", "Copa do Brasil", "MLS"])
    return pd.DataFrame({"core": [f"p{i}" for i in rng.integers(0, 500, n)], "comp": comps[rng.integers(0, 6, n)],
                         "minutes": rng.integers(0, 3000, n).astype(float),
                         "rating": np.where(rng.random(n) < .9, rng.normal(6.9, .4, n), np.nan)})


def test_nivel_previo_igual_e_calculado_uma_vez():
    for c in ["premier-league", "Brasileirão Série B", "Süper Lig", "Liga Inexistente", "", None, float("nan"), "MLS"]:
        assert EV.prior_level(c) == _old_prior(c), c
    EV.prior_level.cache_clear()
    for _ in range(50):
        EV.prior_level("La Liga")
    assert EV.prior_level.cache_info().misses == 1


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_nivel_das_ligas_igual(seed):
    p = _players(seed=seed)
    pd.testing.assert_frame_equal(EV.league_factors(p), _old_factors(p), check_exact=True)
    assert EV.league_factors(p)["pares"].sum() > 0
    one = p.drop_duplicates("core")                              # ninguém em duas competições
    pd.testing.assert_frame_equal(EV.league_factors(one), _old_factors(one), check_exact=True)


def test_ultimo_jogo_igual_ao_maximo_do_texto():
    rng = np.random.default_rng(5)
    n = 600
    g = pd.DataFrame({"core": [f"p{i}" for i in rng.integers(0, 60, n)], "comp": "Liga X", "season": "2025",
                      "team_name": [f"T{i}" for i in rng.integers(0, 4, n)], "player_name": "A", "match_id": range(n),
                      "day": pd.Series([f"2025-{m:02d}-{d:02d}" for m, d in zip(rng.integers(1, 13, n),
                                                                                 rng.integers(1, 29, n))]),
                      "minutes": 90.0, "rating": 7.0, "starter": 1.0, "role": "ST", "team_poss": 50.0, "home": True,
                      "opponent": "Z", "src": "fotmob"})
    for m in EV.METRICS:
        g[m] = rng.poisson(1, n).astype(float)
    g.loc[g["core"] == "p1", "day"] = None                        # sem data: lacuna, não erro
    out = EV.aggregate(g, {})
    want = [max(x["day"].dropna()) if x["day"].notna().any() else None
            for _k, x in g.groupby(["core", "comp", "season", "team_name"], sort=False)]
    got = [None if pd.isna(v) else str(v) for v in out["last_game"]]
    assert got == want and len(got) > 100 and None in got
