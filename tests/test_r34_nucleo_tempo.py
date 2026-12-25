"""Rodada 34 — a régua do núcleo ("só entra quem é melhor que o titular") testada no tempo, sem vazamento."""

import numpy as np
import pandas as pd

from src.validation import backtest as B
from tests.test_r29_validacao import TEAMS, _make_db, _name


def test_regra_do_titular_nas_contratacoes(tmp_path):
    moves = {0: ("2024-07-01", TEAMS[3]), 6: ("2024-07-01", TEAMS[4]), 13: ("2024-07-01", TEAMS[0])}
    db, _ = _make_db(tmp_path, moves=moves, name="n.db")
    trf = pd.DataFrame({"nome": [_name(i) for i in moves], "data": ["2024-07-01"] * 3,
                        "de_clube": [TEAMS[0], TEAMS[0], TEAMS[1]], "para_clube": [TEAMS[3], TEAMS[4], TEAMS[0]]})
    g, m = B.load_games(db, "2023-01-01")
    res = B.transfers_backtest(g, m, B.config(), transfers=trf, n_boot=50)
    rt = res["regra_do_titular"]
    assert rt["n"] + rt["sem_titular_medido"] == res["n"] == 3
    assert rt["n"] >= 1                                     # o clube novo tem titular medido na função
    r0 = rt["resultado"]["margem_+0"]
    assert r0["passa"] + r0["barrado"] == rt["n"]
    assert r0["status"].startswith("inconclusivo")          # 3 contratações: amostra pequena, dito
    md = "\n".join(B._starter_md(res))
    assert "Régua do núcleo no tempo" in md


def test_titular_vem_so_de_antes_da_data(tmp_path):
    """O titular é procurado no ESTADO do trimestre (só jogos < início do trimestre): jogos de depois não mudam nada."""
    st = pd.DataFrame({"core": ["a", "b", "c"], "family": ["ST", "ST", "CB"], "ultimo_time": ["Clube X"] * 3,
                       "minutos": [2000, 600, 3000], "modelo": [70.0, 80.0, 90.0]})
    cm = st.rename(columns={"ultimo_time": "team_name", "minutos": "minutos_clube"})[
        ["core", "team_name", "family", "minutos_clube"]]
    cache = {"2024-07-01": st, ("clube", "2024-07-01"): cm}
    memo = {}
    t = B._starter_before(cache, "2024-07-01", "Clube X", "ST", "novo", memo)
    assert t == {"modelo": 70.0, "minutos": 2000.0}       # quem MAIS jogou na função, não o de nota maior
    assert B._starter_before(cache, "2024-07-01", "Clube X", "GK", "novo", memo) == {}
    assert B._starter_before(cache, "2024-07-01", "Clube X", "ST", "a", memo)["modelo"] == 80.0
    assert B._starter_before({}, "2024-07-01", "Clube X", "ST", "x", {}) == {}


def test_regra_separa_quando_ha_sinal():
    rng = np.random.default_rng(4)
    n = 300
    mod = rng.normal(60, 10, n)
    tit = rng.normal(60, 10, n)
    suc = (mod - tit + rng.normal(0, 6, n)) > 0          # quem é melhor que o titular joga mais
    D = pd.DataFrame({"core": [f"p{i}" for i in range(n)], "modelo": mod, "titular_modelo": tit, "sucesso": suc,
                      "minutos_novo": np.where(suc, 1500, 300), "nota_novo": np.where(suc, 7.0, np.nan)})
    r = B.starter_rule(D, n_boot=100)
    assert r["resultado"]["margem_+0"]["status"] == "a régua separa (IC acima de 0)"
    D["sucesso"] = rng.random(n) < .5                       # sem sinal
    r2 = B.starter_rule(D, n_boot=100)
    assert "sem diferença clara" in r2["resultado"]["margem_+0"]["status"]
    assert B.starter_rule(D.assign(titular_modelo=np.nan))["status"].startswith("inconclusivo")
