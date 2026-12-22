"""Rodada 29 — motor de contratações (src/recruitment). Dados SINTÉTICOS (a base real não está nos testes).

Testes adversariais: cada um falha sem o código desta rodada (o pacote `src.recruitment` não existia e o voto mexia na
ordem do Scout)."""
import inspect

import numpy as np
import pandas as pd
import pytest

from src.recruitment import alternatives as Al
from src.recruitment import decide as Dc
from src.recruitment import dimensions as Dm
from src.recruitment import needs as Nd
from src.recruitment.profile import SearchProfile, from_need

METRIC_COLS = ["xg_p90", "shots_on_target_p90", "goals_p90", "shot_acc_pct", "touches_opp_box_p90", "shots_p90",
               "xa_p90", "chances_created_p90", "assists_p90", "final_third_passes_p90", "line_breaking_p90",
               "pass_accuracy_pct", "touches_p90", "long_balls_p90", "long_ball_pct", "dribbles_p90", "dribble_pct",
               "was_fouled_p90", "crosses_acc_p90", "cross_pct", "tackles_p90", "duels_won_pct",
               "interceptions_p90", "recoveries_p90", "clearances_p90", "aerials_won_p90", "aerial_pct",
               "dribbled_past_p90", "dispossessed_p90", "errors_p90", "def_actions_p90"]


def _universe(n_per=40, seed=1):
    rng = np.random.default_rng(seed)
    rows = []
    for papel in ("LB", "RB", "ST", "CB", "DM", "CM"):
        for i in range(n_per):
            r = {"nome": f"{papel} Jogador {i}", "_core": f"{papel.lower()} jogador {i}", "pid": f"{papel}-{i}",
                 "papel": papel, "idade": float(rng.integers(19, 33)), "qualidade": float(rng.normal(66, 6)),
                 "potencial": None, "minutos_12m": float(rng.integers(900, 3200)), "clube": f"Clube {i % 7}",
                 "clube_liga": "Liga Teste", "nacionalidade": "Brazil", "valor_mercado_eur": float(rng.integers(1, 15)) * 1e6,
                 "confianca_pct": 80.0}
            for m in METRIC_COLS:
                r[m] = float(abs(rng.normal(1.0, .35))) * (70 if m.endswith("_pct") else 1)
            rows.append(r)
    u = pd.DataFrame(rows)
    u["potencial"] = u["qualidade"] + (30 - u["idade"]).clip(lower=0) * .4
    u["potencial_confianca_pct"] = 70.0
    return u


def _buyer():
    return {"valor_elenco_eur": 6e7, "maior_valor_jogador_eur": 1.2e7, "orcamento_proxy_eur": 1e7,
            "club_aliases": ["Comprador FC"], "clube": "Comprador FC"}


def _profile(**kw):
    base = dict(clube="Comprador FC", posicao="ST", objetivo="agora", orcamento_eur=2e7, risco="alto")
    base.update(kw)
    return SearchProfile(**base)


def _eval(u, prof=None, **kw):
    return Dc.evaluate(u, prof or _profile(), buyer=_buyer(), buyer_country="Brazil", **kw)


# ───────────────────────────── estrutura ─────────────────────────────
def test_quatro_dimensoes_independentes_com_confianca_separada():
    res = _eval(_universe())
    r = res["ranking"].iloc[0]
    for k in "ABCD":
        d = r["dimensoes"][k]
        assert set(d) >= {"valor", "confianca", "status", "indicadores", "evidencia"}
        assert d["valor"] is None or 0 <= d["valor"] <= 100
        assert 0 <= d["confianca"] <= 1
    # pontos por dimensão somam o índice (decomposição não esconde nada)
    assert sum(r["pontos"].values()) == pytest.approx(r["indice"], abs=.15)


def test_pesos_documentados_somam_um_e_mudam_com_objetivo():
    for obj in Dc.WEIGHTS:
        assert sum(Dc.weights_for(obj, "ST").values()) == pytest.approx(1)
    assert Dc.weights_for("desenvolvimento", "ST")["C"] > Dc.weights_for("agora", "ST")["C"]
    assert Dc.weights_for("agora", "GK")["B"] < Dc.weights_for("agora", "ST")["B"]
    assert "editoria" in (Dc.__doc__ or "").lower()


# ───────────────────────────── adversariais ─────────────────────────────
def test_poucos_minutos_confianca_cai_e_nao_vai_ao_topo_so_por_percentil():
    u = _universe()
    star = u.index[u["papel"] == "ST"][0]
    for m in METRIC_COLS:                       # percentil máximo em tudo…
        u.loc[star, m] = 50.0 if not m.startswith(("dribbled", "dispossessed", "errors")) else 0.0
    u.loc[star, ["minutos_12m", "qualidade", "nome", "pid"]] = [140.0, 70.0, "Fenômeno de 140 min", "fx"]
    res = _eval(u)
    rk = res["ranking"]
    row = rk[rk["nome"] == "Fenômeno de 140 min"].iloc[0]
    assert row["confianca"] < Dc.CONF_RECOMMEND and row["faixa"] == "baixa_confianca"
    assert rk.iloc[0]["nome"] != "Fenômeno de 140 min"
    assert (rk[rk["faixa"] == "recomendavel"]["posicao_ranking"] < row["posicao_ranking"]).all()


def test_sem_estatisticas_nao_e_recomendado():
    u = _universe()
    i = u.index[u["papel"] == "ST"][1]
    u.loc[i, ["qualidade", "minutos_12m", "nome", "pid"]] = [np.nan, np.nan, "Sem Números", "sn"]
    u.loc[i, METRIC_COLS] = np.nan
    res = _eval(u)
    assert "Sem Números" not in set(res["ranking"]["nome"])
    sb = res["sem_base"]
    assert "Sem Números" in set(sb["nome"]) and set(sb["faixa"]) == {"sem_base"}


def test_orcamento_respeitado():
    u = _universe()
    i = u.index[u["papel"] == "ST"][2]
    u.loc[i, ["valor_mercado_eur", "qualidade", "nome", "pid"]] = [9e6, 90.0, "Caro Demais", "cd"]
    prof = _profile(orcamento_eur=5e6)
    res = _eval(u, prof)
    assert "Caro Demais" not in set(res["ranking"]["nome"])
    fora = res["fora_do_perfil"]
    assert "Caro Demais" in set(fora["nome"]) and "verba" in fora.set_index("nome").loc["Caro Demais", "motivo_fora"]
    for p in res["ranking"]["preco"]:
        if p.get("preco_base_eur") is not None:
            assert p["preco_base_eur"] <= 5e6 * Dm.BUDGET_HARD_CAP


def test_potencial_nao_e_capacidade_jovem_com_pouca_amostra():
    c = {"nome": "Garoto", "idade": 18, "qualidade": 60, "potencial": 88, "potencial_confianca_pct": 25,
         "minutos_12m": 200}
    d = Dm.potential(c)
    assert d["valor"] is None and d["status"] == "inconclusivo"
    assert d["intervalo"] == (60, 88)                 # intervalo largo, não um número alto
    # juventude sozinha não é potencial: sem projeção não há valor
    assert Dm.potential({"idade": 17, "qualidade": 55, "minutos_12m": 2000})["valor"] is None
    # com evidência, o valor é encolhido (nunca a projeção crua)
    ok = Dm.potential({"idade": 20, "qualidade": 70, "potencial": 86, "potencial_confianca_pct": 60, "minutos_12m": 2000})
    assert 70 < ok["valor"] < 86


def test_valor_de_mercado_diferente_de_preco_e_salario_indeterminado():
    res = _eval(_universe())
    p = res["ranking"].iloc[0]["preco"]
    assert p["valor_mercado_rotulo"] != p["preco_rotulo"] and "ESTIMATIVA" in p["preco_rotulo"]
    assert "não é preço" in p["valor_mercado_rotulo"]
    assert p["preco_base_eur"] != p["valor_mercado_eur"]
    assert p["preco_otimista_eur"] < p["preco_base_eur"] < p["preco_pessimista_eur"]
    assert p["regra_preco"]
    assert p["salario"] == "indeterminado" and p["salario_eur"] is None


def test_aceitacao_nunca_numerica_sem_evidencia():
    a = Dm.acceptance({"nacionalidade": "", "clube_liga": ""}, "Brazil")
    assert a["estado"] == "indeterminada" and a["numero"] is None
    b = Dm.acceptance({"nacionalidade": "Brazil"}, "Brazil")
    assert b["numero"] is None and b["indicios_favoraveis"]
    for r in _eval(_universe())["ranking"]["aceitacao"]:
        assert r["numero"] is None
        assert not any(isinstance(v, (int, float)) and not isinstance(v, bool) for v in r.values())


def test_voto_nao_muda_a_ordem_no_recrutamento():
    u = _universe()
    a = _eval(u)["ranking"]
    last = a.iloc[-1]["_core"]
    b = _eval(u, votes={last: (9, 0), a.iloc[0]["_core"]: (0, 9)})["ranking"]
    assert list(a["nome"]) == list(b["nome"]) and list(a["indice"]) == list(b["indice"])
    assert "não entra no índice" in b.iloc[-1]["nota_humana"] and "origem: você" in b.iloc[-1]["nota_humana"]


def test_voto_nao_muda_a_ordem_nem_a_nota_no_scout():
    from src.scout import engine as E

    r = pd.DataFrame({"nome": ["A", "B"], "_core": ["a", "b"], "score_scout": [70.0, 68.0],
                      "qualidade": [70.0, 60.0], "potencial": [72.0, 80.0]})
    out = E.apply_votes(r, {"b": (5, 0), "a": (0, 5)})
    assert out["nome"].tolist() == ["A", "B"]
    assert out["score_scout"].tolist() == [70.0, 68.0]
    assert out["qualidade"].tolist() == [70.0, 60.0] and out["potencial"].tolist() == [72.0, 80.0]
    assert out.set_index("nome").loc["B", "votos_scout"] == (5, 0)
    assert "origem: você" in out.set_index("nome").loc["B", "nota_humana"]


def _roster_laterais_iguais():
    rows = []
    for i, papel in enumerate(["LB", "LB", "RB", "RB"]):
        r = {"nome": f"Lateral {i}", "papel": papel, "qualidade": 66.0 + i, "idade": 24.0 + i, "minutos_12m": 2000.0}
        for m in METRIC_COLS:
            r[m] = 1.0 * (70 if m.endswith("_pct") else 1)
        # perfil DEFENSIVO idêntico: muito desarme/aéreo, pouco passe, progressão e criação
        r.update(tackles_p90=2.2, duels_won_pct=95.0, interceptions_p90=1.9, clearances_p90=2.0, aerials_won_p90=2.0,
                 aerial_pct=95.0, dribbled_past_p90=.2, pass_accuracy_pct=30.0, touches_p90=.3, long_balls_p90=.2,
                 long_ball_pct=20.0, final_third_passes_p90=.2, line_breaking_p90=.2, xa_p90=.3, chances_created_p90=.3,
                 recoveries_p90=1.9)
        rows.append(r)
    rows += [{"nome": "Zagueiro A", "papel": "CB", "qualidade": 68.0, "idade": 27.0, "minutos_12m": 2500.0},
             {"nome": "Zagueiro B", "papel": "CB", "qualidade": 67.0, "idade": 25.0, "minutos_12m": 2400.0}]
    return pd.DataFrame(rows)


def test_carencia_de_funcao_com_quatro_laterais_do_mesmo_perfil():
    diag = Nd.diagnose(_roster_laterais_iguais(), _universe())
    fb = next(f for f in diag["funcoes"] if f["familia"] == "FB")
    assert fb["homogenea"] and fb["medidos"] == 4 and "iwb" in fb["ausentes"]
    need = next(n for n in diag["necessidades"] if n["tipo"] == "funcao")
    assert need["funcao"] in fb["ausentes"] and need["funcao"] != fb["dominante"]
    assert need["papel"] in ("LB", "RB") and "FUNÇÃO" in need["motivo"]
    # a posição em si não é carente (4 laterais): nenhuma necessidade de "posição carente" para LB/RB
    assert not any(n["tipo"] == "posicao" and n["papel"] in ("LB", "RB") for n in diag["necessidades"])
    prof = from_need(need, "Comprador FC")
    assert prof.funcao == need["funcao"] and not prof.validate()


def test_mesma_pessoa_nao_aparece_duas_vezes():
    u = _universe()
    i = u.index[u["papel"] == "ST"][3]
    dup = u.loc[[i]].copy()
    dup["minutos_12m"] = 300.0
    dup["nome"] = dup["nome"] + " (outra fonte)"
    u = pd.concat([u, dup], ignore_index=True)
    res = _eval(u)
    allp = pd.concat([res["ranking"], res["fora_do_perfil"], res["sem_base"]], ignore_index=True)
    assert allp["pessoa"].is_unique
    assert (allp["pessoa"] == f"pid:{u.loc[i, 'pid']}").sum() == 1
    # sem id: mesmo nome normalizado + mesma idade = mesma pessoa
    d = Dc.dedupe_people(pd.DataFrame([{"nome": "Zé", "_core": "ze", "idade": 21.0, "minutos_12m": 10.0},
                                       {"nome": "Zé", "_core": "ze", "idade": 21.0, "minutos_12m": 900.0}]))
    assert len(d) == 1 and d.iloc[0]["minutos_12m"] == 900.0


def test_liga_mais_forte_nao_favorece_sozinha_numeros_piores():
    """O motor de recrutamento NÃO dá bônus de liga: o nível da liga entra uma vez só, dentro do overall do Scout.
    Com o mesmo overall, quem tem números piores fica atrás em qualidade e em adequação tática."""
    u = _universe()
    refs = __import__("src.scout.roles", fromlist=["reference"]).reference(u)
    base = u[u["papel"] == "ST"].iloc[0].to_dict()
    forte = {**base, "clube_liga": "Premier League", "qualidade": 72.0, "pid": "f"}
    fraco = {**base, "clube_liga": "Liga Pequena", "qualidade": 72.0, "pid": "w"}
    for m in METRIC_COLS:
        neg = m.startswith(("dribbled", "dispossessed", "errors"))
        forte[m] = (3.0 if neg else .2) * (70 if m.endswith("_pct") else 1)
        fraco[m] = (.1 if neg else 3.0) * (70 if m.endswith("_pct") else 1)
    qa, qb = Dm.quality(forte, refs), Dm.quality(fraco, refs)
    ta, tb = Dm.tactical(forte, refs, "ST", "p"), Dm.tactical(fraco, refs, "ST", "p")
    assert qb["valor"] > qa["valor"] and tb["valor"] > ta["valor"]
    src = inspect.getsource(Dm.quality) + inspect.getsource(Dm.tactical)
    assert "liga" not in src.lower()


# ───────────────────────────── decisão, sensibilidade, alternativas ─────────────────────────────
def test_sensibilidade_e_explicacao():
    res = _eval(_universe())
    rk = res["ranking"]
    assert {"rank_melhor", "rank_pior", "estavel", "por_que"} <= set(rk.columns)
    assert (rk["rank_melhor"] <= rk["posicao_ranking"]).all() and (rk["rank_pior"] >= rk["posicao_ranking"]).all()
    assert len(res["sensibilidade"]["cenarios"]) == 8 and res["sensibilidade"]["texto"]
    assert rk.iloc[1]["por_que"].startswith("2º")


def test_dimensao_ausente_nao_vira_zero_e_baixa_a_confianca():
    dims = {"A": {"valor": 70, "confianca": .8}, "B": {"valor": None, "confianca": 0},
            "C": {"valor": 60, "confianca": .5}, "D": {"valor": 50, "confianca": .6}}
    w = Dc.weights_for("agora", "ST")
    idx, pts, gaps = Dc.index_of(dims, w)
    assert gaps == ["B"] and "B" not in pts
    assert idx > min(70, 60, 50)              # não puxado para baixo por um zero
    full = {**dims, "B": {"valor": 60, "confianca": .8}}
    assert Dc.confidence_of(dims, w) < Dc.confidence_of(full, w)


def test_alternativas_e_mais_barato():
    res = _eval(_universe())
    rk = res["ranking"]
    alvo = rk.iloc[0]["pessoa"]
    out = Al.alternatives(rk, alvo)
    assert out["alvo"] == rk.iloc[0]["nome"] and len(out["alternativas"]) == 5
    assert alvo not in {a["pessoa"] for a in out["alternativas"]}
    assert all(a["porque"] for a in out["alternativas"])
    if out["mais_barato"]:
        assert "ESTIMADOS" in out["mais_barato"]["porque"]
    ops = Al.opportunities(rk)
    assert all(o["oportunidade"] is not None for o in ops)


def test_fora_do_proprio_clube_e_faixa_de_idade():
    u = _universe()
    i = u.index[u["papel"] == "ST"][4]
    u.loc[i, "clube"] = "Comprador FC"
    res = _eval(u, _profile(idade_max=25))
    rk = res["ranking"]
    assert "Comprador FC" not in set(rk["clube"])
    assert (pd.to_numeric(rk["idade"]) <= 25).all()


def test_caracteristica_obrigatoria_sem_numero_nao_exclui():
    u = _universe()
    u.loc[u["papel"] == "ST", ["dribbles_p90", "dribble_pct", "was_fouled_p90"]] = np.nan
    res = _eval(u, _profile(obrigatorias=["bom no drible"]))
    assert not res["ranking"].empty
    assert any("não verificável" in " ".join(a) for a in res["ranking"]["avisos"])


def test_perfil_invalido_nao_inventa_ranking():
    res = Dc.evaluate(_universe(), SearchProfile(posicao="", objetivo="xx"))
    assert res["erros"] and res["ranking"].empty


def test_diagnostico_posicao_carente_e_edicao():
    roster = pd.DataFrame([{"nome": "Único", "papel": "ST", "qualidade": 70.0, "idade": 30.0, "minutos_12m": 3000.0},
                           {"nome": "G1", "papel": "GK", "qualidade": 70.0, "idade": 30.0, "minutos_12m": 3000.0},
                           {"nome": "G2", "papel": "GK", "qualidade": 60.0, "idade": 22.0, "minutos_12m": 100.0},
                           {"nome": "G3", "papel": "GK", "qualidade": 64.0, "idade": 20.0, "minutos_12m": 50.0}])
    diag = Nd.diagnose(roster, _universe(), used_roles=["ST", "CB"])
    tipos = {(n["papel"], n["tipo"]) for n in diag["necessidades"]}
    assert ("ST", "posicao") in tipos and ("CB", "posicao") in tipos
    st_need = next(n for n in diag["necessidades"] if n["papel"] == "ST")
    edited = Nd.apply_edits(diag["necessidades"], [{"id": st_need["id"], "urgencia": 10},
                                                   {"id": next(n["id"] for n in diag["necessidades"]
                                                               if n["papel"] == "CB"), "ativo": False},
                                                   {"papel": "AM", "urgencia": 99}])
    assert edited[0]["papel"] == "AM" and edited[0]["editado"]
    assert not any(n["papel"] == "CB" for n in edited)
    st2 = next(n for n in edited if n["id"] == st_need["id"])
    assert st2["urgencia"] == 10 and st2["editado"] and "editado por você" in st2["motivo"]


def test_aba_recrutamento_abre_sem_erro_e_esta_no_scout(tmp_path):
    from pathlib import Path

    from streamlit.testing.v1 import AppTest

    root = Path(__file__).resolve().parents[1]
    app = tmp_path / "app_rec.py"
    app.write_text(
        "import sys; sys.path.insert(0, %r)\n"
        "import tests.test_r29_recrutamento as T\n"
        "from src.ui.pages import recruitment_view as RV\n"
        "RV.render('Comprador FC', 'v1', T._universe(), T._roster_laterais_iguais(), T._buyer(), 'Brazil',\n"
        "          'Liga Teste', votes={}, used_roles={'ST'})\n" % str(root), encoding="utf-8")
    at = AppTest.from_file(str(app), default_timeout=120).run()
    assert not at.exception
    at.button[0].click().run()                       # "Buscar candidatos para este perfil"
    assert not at.exception
    assert [m.label for m in at.metric] == list(Dc.DIM_LABEL.values())
    src = (root / "src/ui/pages/scout.py").read_text(encoding="utf-8")
    assert '"🎯 Recrutamento"' in src and "recruitment_view" in src
