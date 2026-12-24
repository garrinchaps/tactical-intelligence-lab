"""Rodada 31 — "por que não o X?" (mesma régua da lista), faixa certa para jovem já titular e scout reverso
("onde o X encaixaria?"). Dados SINTÉTICOS."""
import pandas as pd

from src.intelligence.agents import query as Q
from src.intelligence.agents.team import Coordenador, followup, why_not
from src.recruitment import market_intel as MI
from src.recruitment import opportunities as OP
from src.recruitment import reverse as RV
from src.recruitment import squad_intel as SI

from tests.test_r30_elenco_agentes import TODAY, _group, _market, _provider, _roster


def test_entende_por_que_nao_e_reverso():
    assert Q.followup_kind("por que não o Vitinho?") == "porque_nao"
    assert Q.named_player("por que não o Vitinho?") == "vitinho"
    assert Q.named_player("E o Vitinho do Botafogo?") == "vitinho do botafogo"
    assert Q.is_reverse("onde o Kaiki encaixaria?") and Q.named_player("onde o Kaiki encaixaria?") == "kaiki"
    assert Q.followup_kind("por que você recomendou o Giay?") == "porque"
    assert not Q.is_reverse("Que lateral o Cruzeiro deveria contratar?")


def _run(tmp_path, monkeypatch, u, rb):
    monkeypatch.setenv("TIL_AGENTS_DIR", str(tmp_path))
    pr = _provider(u=u, rb=rb)
    res = Coordenador().run("Qual lateral direito o Cruzeiro deveria contratar?", pr)
    last = {k: v for k, v in res.items() if k != "board"}
    return last, pr


def test_por_que_nao_diz_a_regra_que_barrou(tmp_path, monkeypatch):
    u = _market()
    rb = u.index[u["papel"] == "RB"]
    u.loc[rb[0], ["nome", "qualidade"]] = ["Fraquinho Silva", 50.0]
    u.loc[rb[1], ["nome", "clube", "qualidade"]] = ["Arana Teste", "Atlético-MG", 80.0]
    u.loc[rb[2], ["nome", "papel"]] = ["Zagueiro Puro", "CB"]
    roster = [{"nome": "William", "pid": "wi", "papel": "RB", "idade": 30.0, "qualidade": 64.0, "potencial": 64.0,
               "minutos_12m": 2400.0}]
    last, pr = _run(tmp_path, monkeypatch, u, roster)
    t = why_not("por que não o Fraquinho Silva?", last, pr.universe())
    assert "⛔" in t and "50" in t
    t = why_not("e o Arana Teste?", last, pr.universe())
    assert "⛔" in t and "rival" in t.lower()
    t = why_not("e o Zagueiro Puro?", last, pr.universe())
    assert "⛔" in t and "não de" in t
    t = why_not("por que não o Ninguém Existe?", last, pr.universe())
    assert "não está no mercado" in t                       # nunca inventa
    assert why_not("e o Clube 3?", last, pr.universe()) == ""   # nome de clube = pedido novo
    rec = last["recomendados"][0]["nome"]
    assert "já está na lista" in why_not(f"e o {rec}?", last, pr.universe())


def test_por_que_nao_passa_quem_entra_e_explica(tmp_path, monkeypatch):
    u = _market()
    roster = [{"nome": "William", "pid": "wi", "papel": "RB", "idade": 30.0, "qualidade": 60.0, "potencial": 60.0,
               "minutos_12m": 2400.0}]
    last, pr = _run(tmp_path, monkeypatch, u, roster)
    shown = {r["nome"] for r in last["recomendados"]}
    rbs = u[(u["papel"] == "RB") & (u["qualidade"] >= 72) & (u["idade"] <= 30)
            & (u["valor_mercado_eur"] <= 1e7) & ~u["nome"].isin(shown)]
    if not rbs.empty:
        t = why_not(f"e o {rbs.iloc[0]['nome']}?", last, pr.universe())
        assert t.startswith("✅") or "⛔" in t                 # sempre uma resposta pela mesma régua


def test_jovem_que_ja_e_do_nivel_de_titular_e_pronto():
    u = _market()
    rb = u.index[u["papel"] == "RB"]
    u.loc[rb[0], ["nome", "idade", "qualidade", "potencial", "valor_mercado_eur"]] = ["Jovem Pronto", 20.0, 78.0, 88.0, 5e6]
    roster = _roster([{"nome": "William", "pid": "wi", "papel": "RB", "idade": 30.0, "qualidade": 64.0,
                       "potencial": 64.0, "minutos_12m": 2400.0}])
    x = SI.xray(roster, u, [], club="Cruzeiro", today=TODAY)
    r = OP.scan(u, _group(x, "RB"), "Cruzeiro", MI.club_finance("Cruzeiro", {"orcamento_proxy_eur": 2e7}, []), [],
                today=TODAY, per_band=50)
    band = next(k for k, v in r["faixas"].items() for c in v if c["nome"] == "Jovem Pronto")
    assert band == "pronto"
    c = next(c for v in r["faixas"].values() for c in v if c["nome"] == "Jovem Pronto")
    assert "pode chegar a 88" in OP.growth_note(c)


def test_scout_reverso_so_clubes_onde_e_reforco():
    u = _market()
    rb = u.index[u["papel"] == "RB"]
    u.loc[rb[0], ["nome", "clube", "qualidade", "valor_mercado_eur", "idade"]] = ["Lateral Bom", "Clube 0", 75.0, 3e6, 26.0]
    r = RV.fits(u, "Lateral Bom", today=TODAY)
    assert r["ok"] and r["clubes"]
    for c in r["clubes"]:
        best = u[(u["clube"] == c["clube"]) & (u["papel"].isin(["RB", "RWB"]))]["qualidade"].max()
        assert pd.isna(best) or 75 - best >= RV.GAIN_MIN or c["ganho"] is None
        assert c["clube"] != "Clube 0"                      # nunca o próprio clube
    assert "Onde Lateral Bom seria reforço" in RV.to_text(r)
    assert not RV.fits(u, "Não Existe Ninguém")["ok"]


def test_scout_reverso_respeita_rival_e_patamar():
    u = _market()
    rb = u.index[u["papel"] == "RB"]
    u.loc[rb[0], ["nome", "clube", "qualidade"]] = ["Craque Grande", "Atlético-MG", 90.0]
    cz = pd.DataFrame([{"nome": f"Cz {i}", "clube": "Cruzeiro", "papel": "CM", "qualidade": 80.0, "pid": f"cz{i}",
                        "valor_mercado_eur": 2e8} for i in range(12)])
    u = pd.concat([u, cz], ignore_index=True)
    r = RV.fits(u, "Craque Grande", today=TODAY)
    assert "Cruzeiro" not in {c["clube"] for c in r["clubes"]}   # rival direto fora
    assert r["descartados"]["rival"] >= 1
    assert r["descartados"]["patamar"] >= 1                     # clubes 66 de média não comportam um 90
