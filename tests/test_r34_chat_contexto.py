"""Rodada 34 — Chat com contexto: "e para a lateral esquerda?" mantém o clube e os filtros; "mais de X anos" deixa de
ser ignorado. Cenário sintético (a base real não está nos testes)."""

from __future__ import annotations

from src.intelligence.agents import query as Q
from src.intelligence.agents.team import Coordenador, refine_note
from tests.test_r30_elenco_agentes import _provider

CLUBS = ["Cruzeiro", "Palmeiras"]


def _last(q="Qual lateral-direito com até 26 anos o Cruzeiro deveria contratar?"):
    return Q.parse(q, CLUBS)


def test_troca_so_a_posicao_e_mantem_clube_e_filtros():
    r = Q.refine("e para a lateral esquerda?", _last(), CLUBS)
    assert r["clube"] == "Cruzeiro" and r["posicao"] == "LB" and r["idade_max"] == 26.0
    assert r["refinado_de"] == {"posicao": "RB"}


def test_lateral_esquerdo_nao_vira_nome_de_jogador():
    """Antes, "e o lateral esquerdo?" casava a regra "e o fulano?" e era procurado como jogador."""
    r = Q.refine("e o lateral esquerdo?", _last(), CLUBS)
    assert r is not None and r["posicao"] == "LB"


def test_preco_idade_e_flags():
    assert Q.refine("e até 3 milhões?", _last(), CLUBS)["preco_max_eur"] == 3e6
    assert Q.refine("e com até 22 anos?", _last(), CLUBS)["idade_max"] == 22.0
    assert Q.refine("e de graça?", _last(), CLUBS)["gratis"] is True


def test_nao_e_refinamento():
    last = _last()
    for q in ["e o Vitinho?", "e o Palmeiras, que zagueiro precisa?", "Quem ganhou a Copa de 2022?",
              "por que você recomendou o X?", "Qual lateral-direito com até 26 anos o Cruzeiro deveria contratar?"]:
        assert Q.refine(q, last, CLUBS) is None, q
    assert Q.refine("e para a lateral esquerda?", None, CLUBS) is None
    assert Q.refine("e para a lateral esquerda?", {"clube": None}, CLUBS) is None


def test_resposta_refinada_diz_o_que_mudou(tmp_path, monkeypatch):
    monkeypatch.setenv("TIL_AGENTS_DIR", str(tmp_path))
    prov = _provider()
    last = Coordenador().run("Qual lateral-direito o Cruzeiro deveria contratar?", prov)
    ped = Q.refine("e zagueiro?", last["pedido"], prov.clubs())
    res = Coordenador().run("e zagueiro?", prov, pedido=ped)
    assert res["pedido"]["clube"] == "Cruzeiro" and res["pedido"]["posicao"] == "CB"
    assert res["recomendados"]
    assert {c["nome"].split()[0] for c in res["recomendados"]} == {"CB"}     # nomes do mercado sintético: "CB Mercado N"
    note = refine_note(ped).lower()
    assert "cruzeiro" in note and "posição" in note and "zagueiro" in note and "lateral" in note


def test_idade_minima_passa_a_valer(tmp_path, monkeypatch):
    monkeypatch.setenv("TIL_AGENTS_DIR", str(tmp_path))
    res = Coordenador().run("Qual lateral-direito com mais de 28 anos o Cruzeiro deveria contratar?", _provider())
    assert res["pedido"]["idade_min"] == 28.0
    assert all(c["idade"] >= 28 for c in res["recomendados"])
    assert any("abaixo do mínimo pedido" in "; ".join(v) for v in res["vetos"].values())
