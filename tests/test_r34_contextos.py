"""3ª conferência do PR #52 — "qual é mais preciso em cada contexto": mesmas linhas para todos, diferença pareada e
correção para muitas comparações; a cobertura fecha a conta."""

import numpy as np
import pandas as pd
import pytest
from scipy.stats import spearmanr

from src.validation import backtest as B
from src.validation import contexts as CX


def test_medidas_iguais_as_de_referencia():
    rng = np.random.default_rng(1)
    P, y = rng.integers(0, 9, (200, 3)).astype(float), rng.integers(0, 6, 200).astype(float)
    assert np.allclose(CX._score(P, y, "spearman"), [spearmanr(P[:, j], y).statistic for j in range(3)])
    s = (y > 2).astype(float)
    assert np.allclose(CX._score(P, s, "auc"), [B._auc(P[:, j], s) for j in range(3)])
    assert np.isnan(CX._score(np.ones((10, 1)), np.arange(10.0), "spearman")).all()


def test_holm():
    got = CX.holm([.01, .04, .03, None])
    assert got[:3] == pytest.approx([.03, .06, .06]) and got[3] is None and CX.holm([]) == []


def _rows(n=2400, seed=2):
    """Nos jovens quem prevê é a nota do laboratório; nos veteranos, os minutos. Valor falta em 1 a cada 6."""
    rng = np.random.default_rng(seed)
    idade = rng.choice([19.0, 31.0, np.nan], n, p=[.45, .45, .1])
    mod, mins, ext, val = rng.normal(60, 6, n), rng.uniform(900, 3400, n), rng.normal(6.8, .2, n), rng.normal(14, 1, n)
    y = np.where(idade < 25, (mod - 60) / 6, (mins - 2150) / 720) + rng.normal(0, .8, n)
    val[rng.random(n) < 1 / 6] = np.nan
    return pd.DataFrame({"core": [f"p{i}" for i in range(n)], "family": rng.choice(["ST", "CB", ""], n),
                         "comp": rng.choice(["Premier League", "Brasileirão Série B", "Liga Sem Tabela", None], n),
                         "modelo": mod, "minutos": mins, "nota_anterior": ext, "valor": val, "idade": idade, "nota": y})


def test_cada_contexto_com_o_seu_vencedor_e_conta_fechada():
    d = _rows()
    t = CX.compare(d, "nota", CX.labels(d, "family", "comp"), n_boot=120)
    by = {(r["contexto"], r["grupo"]): r for r in t["linhas"]}
    young, old = by[("idade na época", "até 21")], by[("idade na época", "30 ou mais")]
    assert young["melhor"] == "modelo" and young["laboratorio_menos"]["minutos"]["veredito"] == "laboratório melhor"
    assert old["melhor"] == "minutos" and old["laboratorio_menos"]["minutos"]["veredito"] == "minutos melhor"
    for ctx in {r["contexto"] for r in t["linhas"]}:                   # nenhum contexto perde ou inventa linha
        part = [r for r in t["linhas"] if r["contexto"] == ctx]
        assert sum(r["n"] + r["sem_algum_previsor"] for r in part) == len(d), ctx
    assert ("idade na época", "sem idade") in by and ("nível da liga de origem", "sem liga") in by
    assert ("função", "sem função medida") in by
    assert by[("valor de mercado na época", CX.NO_VALUE)]["n"] == 0    # sem valor: fora da comparação, contado
    assert by[("nível da liga de origem", "elite (≥ 0,90)")]["n"] > 100
    md = "\n".join(CX.compare_md(t, "nota"))
    assert "correção de Holm" in md and "fora por faltar um previsor" in md


def test_sem_sinal_a_correcao_nao_deixa_passar_acaso():
    rng = np.random.default_rng(9)
    d = _rows(seed=9)
    d["nota"] = rng.normal(size=len(d))
    t = CX.compare(d, "nota", CX.labels(d, "family", "comp"), n_boot=120)
    assert t["comparacoes"] >= 40 and t["sobrevivem_a_correcao"] == 0


def test_cobertura_fecha_a_conta():
    rng = np.random.default_rng(3)
    n = 900
    g = pd.DataFrame({"core": [f"p{i}" for i in rng.integers(0, 80, n)], "match_id": rng.integers(0, 60, n),
                      "comp": [f"Liga {i}" for i in rng.integers(0, 9, n)], "day": rng.choice(["2024-06-30", "2024-07-01",
                                                                                            "2025-06-30"], n),
                      "rating": np.where(rng.random(n) < .7, 7.0, np.nan), "role": rng.choice(["ST", "GK", ""], n),
                      "minutes": 90.0})
    c = CX.coverage(g, top=4)
    for key in ("por_temporada", "por_funcao", "por_competicao"):
        assert sum(r["atuacoes"] for r in c[key]) == c["atuacoes"] == n, key
    assert [r["temporada"] for r in c["por_temporada"]] == ["jul/2023 a jun/2024", "jul/2024 a jun/2025"]
    assert c["por_competicao"][-1]["comp"] == "outras 5" and len(c["por_competicao"]) == 5
    assert {r["funcao"] for r in c["por_funcao"]} == {"centroavante", "goleiro", "sem função medida"}


def test_a_contagem_sem_correcao_inclui_o_p_que_arredonda_para_zero():
    """Execução 51711593410: "22 com p < 0,05 sem correção, 40 depois dela" — impossível. Um p de 0,0000 virava 1."""
    t = CX.compare(_rows(), "nota", CX.labels(_rows(), "family", "comp"), n_boot=120)
    assert any(c["p"] == 0.0 for r in t["linhas"] for c in r.get("laboratorio_menos", {}).values())
    assert t["com_ic_fora_do_zero"] >= t["sobrevivem_a_correcao"] > 0
