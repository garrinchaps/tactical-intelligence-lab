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


def test_por_que_nao_respeita_veto_pelo_nome_completo(tmp_path, monkeypatch):
    u = _market()
    rb = u.index[u["papel"] == "RB"]
    u.loc[rb[0], ["nome", "qualidade", "minutos_12m", "idade"]] = ["Andrei Ratiu", 82.0, 90.0, 26.0]
    roster = [{"nome": "William", "pid": "wi", "papel": "RB", "idade": 30.0, "qualidade": 64.0, "potencial": 64.0,
               "minutos_12m": 2400.0}]
    last, pr = _run(tmp_path, monkeypatch, u, roster)
    assert "Andrei Ratiu" in last["vetos"]
    t = why_not("e o Ratiu?", last, pr.universe())
    assert t.startswith("⛔") and "Fiscalizador" in t and "amostra" in t


def test_zagueiro_tem_duas_vagas_de_titular():
    u = _market()
    roster = pd.DataFrame([
        {"nome": "Fabrício", "pid": "fb", "papel": "CB", "idade": 29.0, "qualidade": 78.0, "potencial": 78.0,
         "minutos_12m": 2800.0},
        {"nome": "Villalba", "pid": "vb", "papel": "CB", "idade": 27.0, "qualidade": 70.0, "potencial": 70.0,
         "minutos_12m": 1800.0},
        {"nome": "Reserva Z", "pid": "rz", "papel": "CB", "idade": 30.0, "qualidade": 64.0, "potencial": 64.0,
         "minutos_12m": 600.0}] + [{"nome": f"T{i}", "pid": f"t{i}", "papel": p, "idade": 27.0, "qualidade": 70.0,
                                   "potencial": 70.0, "minutos_12m": 2000.0} for i, p in enumerate(["GK", "RB", "LB", "DM"])])
    x = SI.xray(roster, u, [], club="Cruzeiro", today=TODAY)
    g = _group(x, "CB")
    assert g["vagas"] == 2 and g["titular"] == "Villalba" and g["melhor"] == 70.0   # régua = titular mais fraco
    roles = {p["nome"]: p["papel_no_elenco"] for p in g["jogadores"]}
    assert roles["Fabrício"] == roles["Villalba"] == "titular" and roles["Reserva Z"] == "reserva"
    assert g["situacao"] != "D"                                   # 2 titulares + 1 reserva não é posição profunda
    solo = SI.xray(roster.iloc[[0] + list(range(3, 7))], u, [], club="Cruzeiro", today=TODAY)
    gs = _group(solo, "CB")
    assert gs["situacao"] == "A" and "2 vagas" in " ".join(gs["porques"])


def test_perfil_diferente_entra_como_pronto():
    u = _market()
    rb = u.index[u["papel"] == "RB"]
    u.loc[rb[0], ["nome", "idade", "qualidade", "valor_mercado_eur"]] = ["Vitinho Teste", 27.0, 78.0, 4e6]
    for m in ["tackles_p90", "interceptations_p90", "duels_won_pct", "def_actions_p90", "recoveries_p90"]:
        if m in u:
            u.loc[rb[0], m] = u[m].max() * 1.2
    roster = _roster([
        {"nome": "William", "pid": "wi", "papel": "RB", "idade": 30.0, "qualidade": 74.0, "potencial": 74.0,
         "minutos_12m": 2400.0, "tackles_p90": .2, "interceptions_p90": .1, "duels_won_pct": 30.0,
         "def_actions_p90": .5, "recoveries_p90": .5},
        {"nome": "Reserva Bom", "pid": "rb2", "papel": "RB", "idade": 26.0, "qualidade": 72.0, "potencial": 72.0,
         "minutos_12m": 1500.0, "tackles_p90": .2, "interceptions_p90": .1, "duels_won_pct": 30.0,
         "def_actions_p90": .5, "recoveries_p90": .5},
        {"nome": "Kauã", "pid": "ka", "papel": "RB", "idade": 19.0, "qualidade": 66.0, "potencial": 84.0,
         "minutos_12m": 500.0}])
    x = SI.xray(roster, u, [], club="Cruzeiro", today=TODAY)
    g = _group(x, "RB")
    r = OP.scan(u, g, "Cruzeiro", MI.club_finance("Cruzeiro", {"orcamento_proxy_eur": 2e7}, []), [],
                today=TODAY, per_band=50)
    c = next((c for v in r["faixas"].values() for c in v if c["nome"] == "Vitinho Teste"), None)
    if g["situacao"] in ("C", "D") and c is not None and len(c["dimensoes_melhores"]) >= 2:
        assert c["faixa"] in ("pronto", "barato") and (c["faixa"] != "pronto" or c.get("perfil_diferente")
                                                         or c["qualidade"] >= g["alvo"]["minimo_titular"])


def test_homonimo_desempata_pela_posicao_e_mostra_opcoes():
    u = _market()
    rb, st = u.index[u["papel"] == "RB"], u.index[u["papel"] == "ST"]
    u.loc[rb[0], ["nome", "clube", "minutos_12m"]] = ["Dodô", "Clube 1", 2000.0]
    u.loc[st[0], ["nome", "clube", "minutos_12m"]] = ["Dodô", "Clube 2", 2000.0]
    assert OP.find_named(u, "dodo", roles=["RB", "RWB"]) == rb[0]
    many = OP.find_named(u, "dodo")
    assert isinstance(many, list) and len(many) == 2
    assert "Há mais de um" in RV.fits(u, "dodo")["texto"] and "Clube 1" in RV.fits(u, "dodo")["texto"]
    assert RV.fits(u, "dodo do clube 2")["ok"]


def test_regra_do_perfil_diferente_direto():
    target = {"minimo_titular": 80.0, "minimo_reserva": 74.0}
    base = {"qualidade": 78.0, "idade": 27.0, "potencial": 78.0, "valor_mercado_eur": 4e6}
    c = {**base, "dimensoes_melhores": ["desarme", "contencao"]}
    assert OP._band(c, False, target, 74.0, None, 2e7, 1e6, False) == "pronto" and c["perfil_diferente"]
    assert OP.band_label({**c, "faixa": "pronto"}).startswith("⭐ Pronto — perfil")
    d = {**base, "dimensoes_melhores": ["desarme"]}
    assert OP._band(d, False, target, 74.0, None, 2e7, 1e6, False) is None      # 1 característica não basta
    e = {**base, "qualidade": 75.0, "dimensoes_melhores": ["desarme", "contencao"]}
    assert OP._band(e, False, target, 74.0, None, 2e7, 1e6, False) is None      # +1 não basta
    y = {"faixa": "jovem", "ganho": 3.0}
    assert "já está no nível" in OP.band_label(y)


def test_nome_curto_acha_o_jogador_da_nota_e_junta_mesma_pessoa():
    u = _market()
    rb, gk, lb, cb = (u.index[u["papel"] == p] for p in ("RB", "GK", "LB", "CB"))
    u.loc[cb[0], ["nome", "clube"]] = ["Arana", "Eibar"]
    u.loc[gk[0], ["nome", "clube"]] = ["Arana", "Sporting Gijón"]
    u.loc[lb[0], ["nome", "clube"]] = ["Guilherme Arana", "Atlético-MG"]
    noted = {"Guilherme Arana"}
    assert OP.find_named(u, "arana", roles=["LB", "LWB"], noted=noted) == lb[0]   # na posição, nome contido
    assert OP.find_named(u, "arana", roles=["RB", "RWB"], noted=noted) == lb[0]   # fora da posição: a nota decide
    u.loc[cb[1], ["nome", "clube", "minutos_12m"]] = ["Joaquim", "Tigres UANL", 2500.0]
    u.loc[cb[2], ["nome", "clube", "minutos_12m"]] = ["Joaquim", "Tigres", 900.0]
    assert OP.find_named(u, "joaquim", roles=["CB"]) == cb[1]                     # mesma pessoa, a linha que joga


def test_idolo_do_rival_vem_antes_da_posicao():
    u = _market()
    lb = u.index[u["papel"] == "LB"]
    u.loc[lb[0], ["nome", "clube"]] = ["Guilherme Arana", "Atlético-MG"]
    x = SI.xray(_roster(), u, [], club="Cruzeiro", today=TODAY)
    e = OP.explain(u, "arana", _group(x, "RB"), "Cruzeiro", MI.club_finance("Cruzeiro", {}, []), MI.SEED_NOTES,
                   today=TODAY)
    assert e["status"] == "barrado" and ("rival" in e["texto"].lower())


def test_por_que_nao_usa_as_notas_da_equipe(tmp_path, monkeypatch):
    u = _market()
    cb = u.index[u["papel"] == "CB"]
    lb = u.index[u["papel"] == "LB"]
    u.loc[cb[0], ["nome", "clube"]] = ["Arana", "Eibar"]
    u.loc[cb[1], ["nome", "clube"]] = ["Arana", "Sporting Gijón"]
    u.loc[lb[0], ["nome", "clube"]] = ["Guilherme Arana", "Atlético-MG"]
    roster = [{"nome": "William", "pid": "wi", "papel": "RB", "idade": 30.0, "qualidade": 64.0, "potencial": 64.0,
               "minutos_12m": 2400.0}]
    last, pr = _run(tmp_path, monkeypatch, u, roster)
    assert last["notas"]                                    # as notas "informado por você" vão junto da conversa
    t = why_not("e o Arana?", last, pr.universe())
    assert t.startswith("⛔") and "Guilherme Arana" in t and "rival" in t.lower()
