"""Rodada 34 — núcleo canônico do Scout: uma régua para todas as abas (experimental, desligado por padrão)."""

from __future__ import annotations

import pandas as pd

from src.intelligence.agents.team import Coordenador
from src.recruitment import core as C
from tests.test_r30_elenco_agentes import _provider


def _nucleo(prov):
    u = prov.universe()
    roster, aliases, used = prov.roster("Cruzeiro")
    return C.Nucleo("Cruzeiro", u, roster, aliases=aliases, buyer=prov.buyer("Cruzeiro", roster), notes=prov.notes(),
                    used_roles=used)


def test_desligado_por_padrao(monkeypatch):
    monkeypatch.delenv("TIL_SCOUT_NUCLEO", raising=False)
    assert not C.enabled()
    for v in ("0", "nao", "", "talvez"):
        monkeypatch.setenv("TIL_SCOUT_NUCLEO", v)
        assert not C.enabled()
    monkeypatch.setenv("TIL_SCOUT_NUCLEO", "1")
    assert C.enabled()


def test_nucleo_concorda_com_a_lista_do_raio_x(tmp_path, monkeypatch):
    """Todo nome que o Raio-X recomenda passa na régua do núcleo, na MESMA faixa."""
    monkeypatch.setenv("TIL_AGENTS_DIR", str(tmp_path))
    prov = _provider()
    res = Coordenador().run("Qual lateral-direito o Cruzeiro deveria contratar?", prov)
    assert res["recomendados"]
    n = _nucleo(prov)
    u = prov.universe()
    for c in res["recomendados"]:
        idx = u.index[u["nome"] == c["nome"]][0]
        v = n.verdict(c["nome"], "RB", row_index=idx)
        assert v["status"] == "entra", (c["nome"], v)


def test_nome_abaixo_do_titular_e_barrado_com_motivo(tmp_path, monkeypatch):
    monkeypatch.setenv("TIL_AGENTS_DIR", str(tmp_path))
    prov = _provider()
    u = prov.universe()
    rb = u[u["papel"] == "RB"].sort_values("qualidade")
    worst = rb.index[0]
    v = _nucleo(prov).verdict(str(u.at[worst, "nome"]), "RB", row_index=worst)
    assert v["status"] == "barrado" and v["motivo"]
    assert "⚠️" in C.badge(v)


def test_annotate_nao_muda_ordem_nem_linhas(tmp_path, monkeypatch):
    monkeypatch.setenv("TIL_AGENTS_DIR", str(tmp_path))
    prov = _provider()
    u = prov.universe()
    rows = u[u["papel"].isin(["RB", "CB"])].head(12)
    out = _nucleo(prov).annotate(rows)
    assert list(out.index) == list(rows.index) and list(out["nome"]) == list(rows["nome"])
    assert set(out["nucleo_status"]) <= {"entra", "barrado", "sem_grupo", "ambiguo", "nao_encontrado", "sem_mercado"}
    pd.testing.assert_frame_equal(out[rows.columns], rows)


def test_posicao_fora_do_raio_x():
    assert C.group_key("RWB") == "RB" and C.group_key("LM") == "LW" and C.group_key("XX") is None
    assert C.badge({"status": "sem_grupo"}).startswith("—")


def test_agreement():
    a = C.agreement({"B": ["x", "y", "z"]}, {"B": {"x": "entra", "y": "barrado"}})
    assert a["B"] == {"nomes": 3, "entra": 1, "barrado": 1, "outros": 1}
