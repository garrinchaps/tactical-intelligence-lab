"""Revisão do ChatGPT no PR #52, P1-4: "68,9% × 60,2%" é associação. Os controles medem se o sinal sobra depois de
comparar com réguas simples (minutos, nota externa) e de controlar função, minutos antes e nível do clube novo."""

import numpy as np
import pandas as pd

from src.validation import backtest as B


def _base(n=600, seed=7):
    rng = np.random.default_rng(seed)
    mins = rng.uniform(300, 3000, n)
    fam = rng.choice(["ST", "CB", "CM"], n)
    tit = rng.normal(60, 6, n)
    return rng, mins, fam, tit


def _frame(mod, tit, mins, fam, suc, rng):
    n = len(mod)
    return pd.DataFrame({"core": [f"p{i}" for i in range(n)], "modelo": mod, "titular_modelo": tit,
                         "minutos": mins, "titular_minutos_total": rng.uniform(300, 3000, n),
                         "nota_anterior": 6.5 + (mod - 60) / 30, "titular_nota_anterior": 6.5 + (tit - 60) / 30,
                         "familia": fam, "sucesso": suc, "minutos_novo": np.where(suc, 1500, 300),
                         "nota_novo": np.nan})


def test_sinal_que_vem_so_dos_minutos_nao_sobrevive():
    """Confusão: virar jogador depende SÓ dos minutos antes; a nota do laboratório anda junto com os minutos.
    Bruto, a régua "separa"; dentro dos grupos e na regressão o sinal some → exploratório."""
    rng, mins, fam, tit = _base()
    mod = tit + (mins - 1650) / 60 + rng.normal(0, 3, len(mins))       # nota maior para quem jogou mais
    suc = rng.random(len(mins)) < (mins / 3000) ** 2
    r = B.starter_rule(_frame(mod, tit, mins, fam, suc, rng), n_boot=200)
    assert r["resultado"]["margem_+0"]["status"] == B.ASSOC_POS             # o bruto engana
    c = r["controles"]
    lo_s, lo_a = c["estratificada"]["diferenca_ic95"][0], c["ajustada"]["efeito_ic95"][0]
    assert lo_s <= 0 or lo_a <= 0                                         # com controles, o sinal não se sustenta
    assert "NÃO se sustenta" in r["conclusao"] and "Não prova" in r["conclusao"]


def test_regua_simples_que_separa_mais_aparece():
    """Virar jogador depende de ter jogado mais que o titular: a régua "só minutos" separa mais que a do núcleo."""
    rng, mins, fam, tit = _base(seed=9)
    D = _frame(rng.normal(60, 6, len(mins)), tit, mins, fam, np.zeros(len(mins), bool), rng)
    D["sucesso"] = (D["minutos"] - D["titular_minutos_total"] + rng.normal(0, 300, len(D))) > 0
    c = B.starter_rule(D, n_boot=100)["controles"]["reguas_simples"]
    assert c["regua_por_minutos"]["diferenca_pontos"] > c["regua_do_nucleo"]["diferenca_pontos"] + 20


def test_sinal_proprio_da_regua_sobrevive_aos_controles():
    """Virar jogador depende de ser melhor que o titular, independentemente dos minutos: o sinal resiste."""
    rng, mins, fam, tit = _base(seed=8)
    mod = rng.normal(60, 6, len(mins))
    suc = (mod - tit + rng.normal(0, 4, len(mins))) > 0
    r = B.starter_rule(_frame(mod, tit, mins, fam, suc, rng), n_boot=200)
    c = r["controles"]
    assert c["estratificada"]["diferenca_ic95"][0] > 0 and c["ajustada"]["efeito_ic95"][0] > 0
    assert "resiste aos controles" in r["conclusao"] and "Associação retrospectiva" in r["conclusao"]
    md = "\n".join(B._starter_md({"regra_do_titular": r}))
    assert "réguas simples" in md and "Conclusão" in md


def test_controles_sem_colunas_ou_amostra_pequena():
    D = pd.DataFrame({"core": ["a", "b"], "modelo": [70, 50], "titular_modelo": [60, 60], "sucesso": [True, False],
                      "minutos_novo": [1500, 100], "nota_novo": [np.nan, np.nan]})
    r = B.starter_rule(D, n_boot=10)
    assert r["controles"]["reguas_simples"]["regua_por_minutos"]["status"] == "indisponível"
    assert r["conclusao"].startswith("inconclusivo")
