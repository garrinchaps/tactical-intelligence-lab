"""Rodada 30 — menu de volta, raio-X do elenco (A/B/C/D), oportunidades contra o que o clube já tem, registro de
mercado com status e a equipe de agentes. Dados SINTÉTICOS (a base real não está nos testes)."""
import ast
import contextlib
import datetime as dt
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.intelligence.agents import query as Q
from src.intelligence.agents.provider import FrameProvider
from src.intelligence.agents.team import AGENTS, Coordenador, followup
from src.recruitment import market_intel as MI
from src.recruitment import opportunities as OP
from src.recruitment import squad_intel as SI

TODAY = dt.date(2026, 12, 24)
METRICS = ["tackles_p90", "duels_won_pct", "interceptions_p90", "recoveries_p90", "clearances_p90", "aerials_won_p90",
           "aerial_pct", "dribbled_past_p90", "final_third_passes_p90", "line_breaking_p90", "crosses_acc_p90",
           "cross_pct", "pass_accuracy_pct", "touches_p90", "long_balls_p90", "long_ball_pct", "dribbles_p90",
           "dribble_pct", "xa_p90", "chances_created_p90", "xg_p90", "shots_p90", "goals_p90", "def_actions_p90"]


class _DB:
    def __init__(self, path):
        self.path = str(path)

    @contextlib.contextmanager
    def connect(self):
        c = sqlite3.connect(self.path)
        try:
            yield c
            c.commit()
        finally:
            c.close()


def _market(seed=3, n=40, roles=("RB", "CB", "LB", "ST", "DM", "GK")):
    rng = np.random.default_rng(seed)
    rows = []
    for papel in roles:
        for i in range(n):
            r = {"nome": f"{papel} Mercado {i}", "pid": f"m-{papel}-{i}", "papel": papel,
                 "idade": float(rng.integers(18, 33)), "qualidade": float(rng.normal(66, 7)),
                 "minutos_12m": float(rng.integers(900, 3000)), "clube": f"Clube {i % 9}", "clube_liga": "Liga",
                 "valor_mercado_eur": float(rng.integers(1, 20)) * 1e6, "confianca_pct": 75.0, "times_hist": "",
                 "fim_contrato": pd.Timestamp("2029-06-30")}
            for m in METRICS:
                r[m] = float(abs(rng.normal(1, .3))) * (70 if m.endswith("_pct") else 1)
            rows.append(r)
    u = pd.DataFrame(rows)
    u["potencial"] = u["qualidade"] + (28 - u["idade"]).clip(lower=0) * .9
    return u


def _roster(rb=None, extra=None):
    base = [{"nome": f"Titular {p}{i}", "pid": f"t-{p}{i}", "papel": p, "idade": 27.0, "qualidade": 70.0,
             "potencial": 70.0, "minutos_12m": 2200.0} for i, p in enumerate(
        ["GK", "CB", "CB", "CB", "LB", "LB", "DM", "DM", "CM", "AM", "LW", "RW", "ST", "ST"])]
    return pd.DataFrame((rb or []) + base + (extra or []))


def _notes(rows):
    return MI.notes(rows=[{"id": i, "substituida_por": None, "status": "informado", "fonte": "teste", **r}
                          for i, r in enumerate(rows)])


# ───────────────────────── menu ─────────────────────────
def test_menu_volta_ao_simples_na_ordem_pedida():
    src = Path("app.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    order = next(ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign)
                 and getattr(n.targets[0], "id", "") == "MENU_ORDER")
    assert order[:5] == ["escalacao", "scout", "assistente", "buscar", "comparar"]
    top = src[src.index("def top_bar"):src.index("_RESULTS_JOB")]
    assert "products" not in top and "_prod.groups" not in top          # os grupos de "produtos" saíram do topo
    assert 'MENU_LABELS = {"assistente": "Chat"}' in src


# ───────────────────────── registro de mercado ─────────────────────────
def test_registro_de_mercado_status_substituicao_e_historico(tmp_path):
    db = _DB(tmp_path / "m.db")
    assert MI.seed(db) == len(MI.SEED_NOTES) and MI.seed(db) == 0          # semente uma vez só
    cur = MI.notes(db)
    f = [n for n in cur if n.get("nome") == "Fagner"]
    assert f and f[0]["status"] == "informado" and "informado" in f[0]["status_rotulo"]
    nid = MI.add_note(db, {"alvo": "jogador", "nome": "Fagner", "clube": "Cruzeiro", "tipo": "vai_sair",
                           "status": "oficial", "texto": "anúncio do clube", "fonte": "site oficial"})
    vig = [n for n in MI.notes(db) if n.get("nome") == "Fagner"]
    assert len(vig) == 1 and vig[0]["id"] == nid and vig[0]["confiabilidade"] == 1.0
    assert len([n for n in MI.notes(db, history=True) if n.get("nome") == "Fagner"]) == 2   # histórico mantido
    with pytest.raises(ValueError):
        MI.add_note(db, {"alvo": "jogador", "nome": "X", "clube": "Y", "tipo": "vai_sair", "status": "cadastro"})
    with pytest.raises(ValueError):
        MI.add_note(db, {"alvo": "jogador", "nome": "", "clube": "Y", "tipo": "vai_sair"})
    MI.remove_note(db, nid)
    assert not [n for n in MI.notes(db) if n.get("nome") == "Fagner"]


def test_contrato_nota_vence_cadastro_e_sem_data_nao_vira_zero():
    notes = _notes([{"alvo": "jogador", "nome": "William", "clube": "Cruzeiro", "tipo": "renovou", "ate": "2027-12-31"}])
    row = {"nome": "William", "clube": "Cruzeiro", "fim_contrato": "2026-12-31"}
    c = MI.contract_status(row, notes, "Cruzeiro", today=TODAY)
    assert c["situacao"] == "fica" and "2027" in c["texto"] and "informado" in c["status"]
    c2 = MI.contract_status({"nome": "Outro", "fim_contrato": "2027-05-30"}, notes, "Cruzeiro", today=TODAY)
    assert c2["situacao"] == "incerto" and c2["fonte"].startswith("Transfermarkt")
    c3 = MI.contract_status({"nome": "Sem Data"}, notes, "Cruzeiro", today=TODAY)
    assert c3["situacao"] == "sem_informacao" and c3["meses"] is None


def test_financas_restritas_e_fortes():
    notes = _notes(MI.SEED_NOTES)
    co = MI.club_finance("Corinthians", {"orcamento_proxy_eur": 2e7}, notes)
    assert co["nivel"] == "restrita" and co["teto_eur"] <= 3e6 and co["max_grandes"] == 0
    assert any("transfer ban" in m for m in co["motivos"])
    pa = MI.club_finance("Palmeiras", {"orcamento_proxy_eur": 1.2e7}, notes)
    assert pa["nivel"] == "forte" and pa["teto_eur"] >= 2e7
    un = MI.club_finance("Clube Qualquer", {}, notes)
    assert un["verba_base_eur"] is None and "DESCONHECIDA" in un["fonte_verba"]


# ───────────────────────── raio-X ─────────────────────────
def _group(x, key):
    return next(g for g in x["grupos"] if g["chave"] == key)


def test_raio_x_situacoes_a_b_c_d():
    rb_none = SI.xray(_roster(), _market(), [], club="C", today=TODAY)
    assert _group(rb_none, "RB")["situacao"] == "A"                     # ninguém na lateral direita
    weak = [{"nome": "Lateral Fraco", "pid": "lf", "papel": "RB", "idade": 28.0, "qualidade": 58.0, "potencial": 58.0,
             "minutos_12m": 2500.0},
            {"nome": "Lateral Reserva", "pid": "lr", "papel": "RB", "idade": 29.0, "qualidade": 56.0, "potencial": 56.0,
             "minutos_12m": 900.0}]
    assert _group(SI.xray(_roster(weak), _market(), [], club="C", today=TODAY), "RB")["situacao"] == "B"
    deep = [{"nome": f"Lat {i}", "pid": f"l{i}", "papel": "RB", "idade": a, "qualidade": q, "potencial": p,
             "minutos_12m": 2000.0} for i, (a, q, p) in enumerate([(26, 71, 74), (27, 70, 71), (20, 64, 80)])]
    g = _group(SI.xray(_roster(deep), _market(), [], club="C", today=TODAY), "RB")
    assert g["situacao"] == "D" and g["jovens"] == 1


def test_quem_sai_nao_conta_e_jovem_nao_e_titular():
    rb = [{"nome": "Fagner", "pid": "fa", "papel": "RB", "idade": 36.0, "qualidade": 72.0, "potencial": 72.0,
           "minutos_12m": 1500.0},
          {"nome": "William", "pid": "wi", "papel": "RB", "idade": 30.0, "qualidade": 66.0, "potencial": 66.0,
           "minutos_12m": 2400.0, "fim_contrato": "2026-12-31"},
          {"nome": "Kauã Moraes", "pid": "km", "papel": "RB", "idade": 20.0, "qualidade": 58.0, "potencial": 75.0,
           "minutos_12m": 400.0}]
    notes = _notes([n for n in MI.SEED_NOTES if n.get("clube") == "Cruzeiro"])
    g = _group(SI.xray(_roster(rb), _market(), notes, club="Cruzeiro", today=TODAY), "RB")
    fag = next(p for p in g["jogadores"] if p["nome"] == "Fagner")
    wil = next(p for p in g["jogadores"] if p["nome"] == "William")
    kau = next(p for p in g["jogadores"] if p["nome"] == "Kauã Moraes")
    assert not fag["fica"] and "pode sair" in fag["marcas"]
    assert wil["fica"] and wil["contrato"]["situacao"] == "fica"          # a renovação informada vence o cadastro
    assert kau["papel_no_elenco"] == "jovem em desenvolvimento"
    assert g["titular"] == "William" and g["saem"] == 1


def test_titular_que_cai_nos_jogos_grandes_vira_melhoria():
    rb = [{"nome": "Lateral Bom", "pid": "lb1", "papel": "RB", "idade": 27.0, "qualidade": 71.0, "potencial": 71.0,
           "minutos_12m": 2600.0},
          {"nome": "Lateral Dois", "pid": "lb2", "papel": "RB", "idade": 30.0, "qualidade": 62.0, "potencial": 62.0,
           "minutos_12m": 800.0},
          {"nome": "Lateral Tres", "pid": "lb3", "papel": "RB", "idade": 31.0, "qualidade": 61.0, "potencial": 61.0,
           "minutos_12m": 500.0}]
    ev = pd.DataFrame([{"core": "lateral bom", "team_name": "Clube", "season": 2026, "comp": "Liga", "minutes": 2600,
                        "games_strong": 6, "rating_strong": 6.3, "games_weak": 10, "rating_weak": 7.1}])
    g = _group(SI.xray(_roster(rb), _market(), [], ev, club="Clube", today=TODAY), "RB")
    assert g["situacao"] == "B" and any("jogos grandes" in w for w in g["porques"])


# ───────────────────────── oportunidades ─────────────────────────
def test_oportunidades_nunca_pior_que_o_titular_e_rival_fora():
    u = _market()
    rb_idx = u.index[u["papel"] == "RB"]
    u.loc[rb_idx[0], ["clube", "qualidade"]] = ["Atlético-MG", 90.0]       # rival direto do Cruzeiro
    u.loc[rb_idx[1], ["nome", "qualidade"]] = ["Guilherme Arana", 88.0]
    u.loc[rb_idx[2], ["fim_contrato", "qualidade", "idade"]] = [pd.Timestamp("2027-05-30"), 74.0, 27.0]
    u.loc[rb_idx[3], ["times_hist", "qualidade", "valor_mercado_eur"]] = ["Cruzeiro|Botafogo", 75.0, 2e6]
    rb = [{"nome": "William", "pid": "wi", "papel": "RB", "idade": 30.0, "qualidade": 66.0, "potencial": 66.0,
           "minutos_12m": 2400.0}]
    notes = _notes(MI.SEED_NOTES)
    x = SI.xray(_roster(rb), u, notes, club="Cruzeiro", today=TODAY)
    r = OP.scan(u, _group(x, "RB"), "Cruzeiro", MI.club_finance("Cruzeiro", {"orcamento_proxy_eur": 8e6}, notes),
                notes, today=TODAY)
    allc = [c for v in r["faixas"].values() for c in v]
    assert allc
    names = {c["nome"] for c in allc}
    assert "Guilherme Arana" not in names and u.loc[rb_idx[0], "nome"] not in names
    fora = " ".join(o["motivo"] for o in r["fora"])
    assert "rival" in fora
    for c in allc:
        if c["faixa"] in ("pronto", "alto", "gratis", "barato"):
            assert c["qualidade"] >= 66 - 1e-9 + 0 or c["faixa"] == "jovem"
    free = [c for c in r["faixas"]["gratis"]]
    assert any(c["nome"] == u.loc[rb_idx[2], "nome"] for c in free)
    back = next(c for c in allc if c["nome"] == u.loc[rb_idx[3], "nome"])
    assert back["ja_jogou_no_clube"] and any("já jogou no Cruzeiro" in w for w in back["porque"])


def test_financas_restritas_so_gratis_barato_ou_jovem():
    u = _market()
    notes = _notes(MI.SEED_NOTES)
    x = SI.xray(_roster(), u, notes, club="Corinthians", today=TODAY)
    fin = MI.club_finance("Corinthians", {"orcamento_proxy_eur": 3e7}, notes)
    r = OP.scan(u, _group(x, "RB"), "Corinthians", fin, notes, today=TODAY)
    assert not r["faixas"]["pronto"] and not r["faixas"]["alto"]
    for c in r["faixas"]["barato"]:
        assert c["valor_mercado_eur"] <= r["barato_eur"]


def test_sem_numeros_do_elenco_nao_diz_que_e_melhor_em_caracteristica():
    u = _market()
    x = SI.xray(_roster(), u.iloc[0:0], [], club="C", today=TODAY)         # elenco sem números por 90
    r = OP.scan(u, _group(x, "RB"), "C", MI.club_finance("C", {"orcamento_proxy_eur": 1e7}, []), [], today=TODAY)
    for c in (c for v in r["faixas"].values() for c in v):
        assert c["dimensoes_melhores"] == []


# ───────────────────────── agentes ─────────────────────────
def test_entende_pedido_composto():
    p = Q.parse("Encontre três zagueiros para o Cruzeiro, com até 24 anos, que sejam melhores que as opções atuais em "
                "pelo menos duas características defensivas, custem até 5 milhões de euros e possibilidade realista",
                ["Cruzeiro", "Atlético-MG"])
    assert (p["clube"], p["posicao"], p["quantidade"], p["idade_max"], p["preco_max_eur"]) == \
        ("Cruzeiro", "CB", 3, 24.0, 5e6)
    assert p["min_caracteristicas"] == 2 and p["tipo_caracteristica"] == "defensiva" and p["realista"]
    assert Q.is_recruitment("Que lateral-direito o Cruzeiro deveria contratar?")
    assert not Q.is_recruitment("Quem fez os gols na final da Copa?")
    assert Q.followup_kind("Por que você recomendou esse jogador?") == "porque"
    assert Q.followup_kind("Quem seria a alternativa mais barata?") == "barato"


def _provider(u=None, rb=None, notes=None, buyer=None):
    u = _market() if u is None else u
    return FrameProvider(u, {"Cruzeiro": _roster(rb)}, notes if notes is not None else MI.SEED_NOTES,
                         {"Cruzeiro": buyer or {"orcamento_proxy_eur": 1e7}})


def test_equipe_de_agentes_trabalha_e_registra(tmp_path, monkeypatch):
    monkeypatch.setenv("TIL_AGENTS_DIR", str(tmp_path))
    rb = [{"nome": "William", "pid": "wi", "papel": "RB", "idade": 30.0, "qualidade": 64.0, "potencial": 64.0,
           "minutos_12m": 2400.0}]
    res = Coordenador().run("Qual lateral direito o Cruzeiro deveria contratar?", _provider(rb=rb))
    falaram = {m["de"] for m in res["trace"]["mensagens"]}
    assert set(AGENTS) <= falaram                                          # os 8 agentes participaram
    assert res["recomendados"] and "Cruzeiro" in res["texto"]
    assert (tmp_path / "agent_traces.jsonl").exists() and res["impressao"]
    again = Coordenador().run("Qual lateral direito o Cruzeiro deveria contratar?", _provider(rb=rb))
    assert [c["nome"] for c in again["recomendados"]] == [c["nome"] for c in res["recomendados"]]   # reproduzível
    for c in res["recomendados"]:
        assert c["faixa"] == "jovem" or c["qualidade"] >= 64
    assert "por que" in followup("porque", "por que você recomendou?", res).lower()
    assert followup("titular", "ele seria titular?", res)


def test_fiscalizador_barra_amostra_pequena_e_auditor_barra_preco(tmp_path, monkeypatch):
    monkeypatch.setenv("TIL_AGENTS_DIR", str(tmp_path))
    u = _market()
    rb_idx = u.index[u["papel"] == "RB"]
    u.loc[rb_idx[0], ["qualidade", "minutos_12m", "nome"]] = [95.0, 120.0, "Pouca Amostra"]
    res = Coordenador().run("Encontre lateral direito para o Cruzeiro com possibilidade realista, até 3 milhões de euros",
                            _provider(u=u))
    assert res["pedido"]["preco_max_eur"] == 3e6 and res["pedido"]["realista"]
    names = {c["nome"] for c in res["recomendados"]}
    assert "Pouca Amostra" not in names
    for c in res["recomendados"]:
        assert c["faixa"] == "gratis" or (c["valor_mercado_eur"] or 0) <= 3e6


def test_sem_clube_ou_sem_elenco_nao_inventa(tmp_path, monkeypatch):
    monkeypatch.setenv("TIL_AGENTS_DIR", str(tmp_path))
    r = Coordenador().run("Que lateral devo contratar?", _provider())
    assert not r["recomendados"] and "clube" in r["texto"].lower()
    pr = FrameProvider(_market(), {"Vazio FC": pd.DataFrame()}, [], {})
    r2 = Coordenador().run("Que lateral o Vazio FC deveria contratar?", pr)
    assert not r2["recomendados"] and "não vou chutar" in r2["texto"]


# ───────────────────────── relatório do olheiro ─────────────────────────
def test_relatorio_do_olheiro_so_rotula_com_prova():
    from src.scout import player_report as PR

    u = _market(seed=5, n=140, roles=("CB", "ST", "RB"))
    u["clube_liga"] = np.where(np.arange(len(u)) % 2 == 0, "Liga Forte", "Liga Fraca")
    u["nacionalidade"] = "Brasil"
    u["ovr_nivel"] = np.where(u["clube_liga"] == "Liga Forte", .8, .5)
    i = u.index[(u["papel"] == "CB") & (u["clube_liga"] == "Liga Fraca")][0]
    for m in ("tackles_p90", "interceptions_p90", "recoveries_p90", "clearances_p90", "aerials_won_p90",
              "duels_won_pct", "aerial_pct"):
        u.loc[i, m] = float(u[m].max()) * 1.5
    rep = PR.report(u.loc[i].to_dict(), u)
    assert rep["ok"] and rep["rotulos"]
    textos = " ".join(c["texto"] for c in rep["rotulos"])
    assert "Liga Fraca" in textos
    assert "elite mundial" not in textos                    # liga de nível 0,5 não vira "elite mundial"
    assert "acima da média mundial" in textos and "nível mais baixo" in textos
    small = u[u["papel"] == "RB"].head(8)
    rep2 = PR.report(small.iloc[0].to_dict(), small)
    assert not rep2["rotulos"] and any("comparáveis" in g for g in rep2["lacunas"])
    assert rep2["evolucao"]["medido"] is False


def test_relatorio_do_olheiro_le_evolucao():
    from src.scout import player_report as PR
    import json as _j

    u = _market(seed=6, n=140, roles=("ST",))
    row = u.iloc[0].to_dict()
    low = {k: float(u[k].quantile(.1)) for k in METRICS}
    high = {k: float(u[k].quantile(.95)) for k in METRICS}
    row["historico_temporadas"] = _j.dumps([{"temporada": "2024", "minutos": 2000, "rating_media": 6.6, **low},
                                            {"temporada": "2025", "minutos": 2400, "rating_media": 7.2, **high}])
    ev = PR.report(row, u)["evolucao"]
    assert ev["medido"] and ev["leitura"] == "evoluindo" and "6.60 → 7.20" in ev["texto"]


# ───────────────────────── correções da validação na base real ─────────────────────────
def test_clube_certo_no_homonimo():
    from src.intelligence.agents.provider import rank_clubs

    u = pd.DataFrame([{"clube": "Barcelona SC", "qualidade": 60.0}] * 12 + [{"clube": "FC Barcelona", "qualidade": 85.0}] * 12)
    order = rank_clubs(u, {"Barcelona SC", "FC Barcelona"})
    assert order[0] == "FC Barcelona"
    assert Q.find_club("Que lateral o Barcelona deveria contratar?", order) == "FC Barcelona"
    assert Q.find_club("Que lateral o Barcelona deveria contratar?", ["Barcelona SC", "Barcelona"]) == "Barcelona"
    assert Q.find_club("E o Barcelona SC, precisa de zagueiro?", order) == "Barcelona SC"


def test_titular_jovem_que_joga_esta_pronto_e_nota_zero_e_lacuna():
    gk = [{"nome": "Goleiro Jovem", "pid": "gj", "papel": "GK", "idade": 21.0, "qualidade": 72.0, "potencial": 84.0,
           "minutos_12m": 3000.0},
          {"nome": "Sem Nota", "pid": "sn", "papel": "GK", "idade": 30.0, "qualidade": 0.0, "potencial": 0.0,
           "minutos_12m": 0.0}]
    base = _roster()
    base = base[base["papel"] != "GK"]
    g = _group(SI.xray(pd.concat([pd.DataFrame(gk), base]), _market(), [], club="C", today=TODAY), "GK")
    gj = next(p for p in g["jogadores"] if p["nome"] == "Goleiro Jovem")
    sn = next(p for p in g["jogadores"] if p["nome"] == "Sem Nota")
    assert gj["papel_no_elenco"] == "titular" and not gj["jovem"] and g["prontos"] >= 1
    assert sn["qualidade"] is None and "sem nota" in sn["marcas"]


def test_clube_brasileiro_nao_recebe_europeu_de_liga_de_elite():
    u = _market()
    rb = u.index[u["papel"] == "RB"]
    u.loc[rb[0], ["nome", "clube", "clube_liga", "nacionalidade", "idade", "qualidade"]] = \
        ["Europeu Elite", "Lyon", "Ligue 1", "France", 22.0, 80.0]
    u.loc[rb[1], ["nome", "clube", "clube_liga", "nacionalidade", "idade", "qualidade"]] = \
        ["Uruguaio Daqui", "Peñarol", "Primera División Uruguay", "Uruguay", 23.0, 79.0]
    own = pd.DataFrame([{"nome": f"Atleta {i}", "clube": "Cruzeiro", "clube_liga": "Brasileirão Série A", "papel": "CM",
                         "qualidade": 70.0, "pid": f"cz{i}"} for i in range(10)])
    u = pd.concat([u, own], ignore_index=True)
    x = SI.xray(_roster(), u, [], club="Cruzeiro", today=TODAY)
    r = OP.scan(u, _group(x, "RB"), "Cruzeiro", MI.club_finance("Cruzeiro", {"orcamento_proxy_eur": 2e7}, []), [],
                today=TODAY)
    names = {c["nome"] for v in r["faixas"].values() for c in v}
    assert "Europeu Elite" not in names
    assert any(o["nome"] == "Europeu Elite" and "realidade do mercado" in o["motivo"] for o in r["fora"])
    assert "Uruguaio Daqui" in names


def test_melhor_que_os_atuais_e_contra_a_mediana_das_opcoes():
    players = [{"fica": True, "dimensoes": {"desarme": 90, "aereo": 40}},
               {"fica": True, "dimensoes": {"desarme": 50, "aereo": 60}},
               {"fica": True, "dimensoes": {"desarme": 30}},
               {"fica": False, "dimensoes": {"desarme": 99, "aereo": 99}}]          # quem sai não conta
    prof = SI.current_profile(players)
    assert prof == {"desarme": 50.0, "aereo": 50.0}


def test_contrato_vencido_nao_vira_meses_negativos():
    from src.intelligence.agents.team import contract_text

    assert "vencido" in contract_text(-1) and "-1" not in contract_text(-1)
    assert contract_text(None) == "" and contract_text(18) == " · contrato: 18 meses"
