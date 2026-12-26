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


def test_formacao_citada():
    assert Q.formation_of("e se eu mudar para 4-2-3-1?") == "4-2-3-1"
    assert Q.formation_of("jogando no 3 - 5 - 2") == "3-5-2"
    assert Q.formation_of("e se jogar no 9-9-9?") is None and Q.formation_of("ganhou de 2-1") is None


def test_raio_x_no_novo_desenho(tmp_path, monkeypatch):
    from src.intelligence.agents.team import formation_answer
    from src.recruitment import squad_intel as SI

    plan = SI.formation_plan("4-4-2")
    assert plan["titulares"]["ST"] == 2 and plan["titulares"]["CB"] == 2
    prov = _provider()
    r = formation_answer("Cruzeiro", "4-4-2", prov)
    assert r["ok"] and "Cruzeiro no 4-4-2" in r["texto"] and "centroavante 2" in r["texto"]
    st_new = next(g for g in r["depois"]["grupos"] if g["chave"] == "ST") if any(
        g["chave"] == "ST" for g in r["depois"]["grupos"]) else None
    if st_new is not None:                              # 2 titulares: a régua é o 2º centroavante
        tit = [p for p in st_new["jogadores"] if p["papel_no_elenco"] == "titular"]
        assert len(tit) <= 2
    r2 = formation_answer("Cruzeiro", "4-2-3-1", prov)
    pri = r2["texto"].split("Prioridade no 4-2-3-1:")[-1].split("\n")[0]
    assert "Meia central" not in pri                     # o 4-2-3-1 não tem meia central: nunca é prioridade
    assert not formation_answer("Cruzeiro", "9-9", prov)["ok"]
    from src.intelligence.agents.provider import FrameProvider
    import pandas as pd

    assert not formation_answer("Vazio", "4-4-2", FrameProvider(prov.universe(), {"Vazio": pd.DataFrame()}, [], {}))["ok"]


def test_raio_x_padrao_nao_muda():
    """Sem formação, o raio-X é o mesmo de antes (titulares padrão: só zagueiro com 2)."""
    from src.recruitment import squad_intel as SI

    prov = _provider()
    roster, aliases, used = prov.roster("Cruzeiro")
    a = SI.xray(roster, prov.universe(), prov.notes(), None, club="Cruzeiro", club_aliases=aliases, used_roles=used)
    b = SI.xray(roster, prov.universe(), prov.notes(), None, club="Cruzeiro", club_aliases=aliases, used_roles=used,
                starters={"CB": 2})
    assert [(g["chave"], g["situacao"]) for g in a["grupos"]] == [(g["chave"], g["situacao"]) for g in b["grupos"]]
