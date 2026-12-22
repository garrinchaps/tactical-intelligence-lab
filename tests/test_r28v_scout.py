"""Rodada 28v — Scout: urgência zero, status de evidência, reconciliação da nota, sensibilidade real,
nota de desempenho separada do mercado e sinais de seleção de base sem falso percentil.

Tickets: TIL-SCOUT-076, 077, 078, 079 (seção 19) e TIL-SCOUT-096, 086, 097 (seção 20 ampliada)."""
import math
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.scout import engine as E
from src.scout import traits as T

ROOT = Path(__file__).resolve().parents[1]


# ───────────────────────── TIL-SCOUT-076 — urgência zero é zero ─────────────────────────
@pytest.mark.parametrize("u, esperado, imputado", [
    (0, 0.0, False), (0.0, 0.0, False), ("0", 0.0, False),
    (None, 50.0, True), (float("nan"), 50.0, True), (np.nan, 50.0, True), (pd.NA, 50.0, True),
    (50, 50.0, False), (100, 100.0, False),
])
def test_urgencia_zero_nao_vira_neutro(u, esperado, imputado):
    parts, imp = E.score_parts(70, 60, 55, 50, u, .9)
    assert parts["urgencia"]["valor"] == esperado
    assert parts["urgencia"]["imputado"] is imputado
    assert ("urgencia" in imp) is imputado
    assert parts["urgencia"]["contribuicao"] == pytest.approx(E.SCOUT_WEIGHTS["urgencia"] * esperado)


def test_urgencia_zero_no_recommend_usa_zero():
    players = _market()
    need0 = [{"papel": "ST", "urgencia": 0, "motivo": "teste"}]
    need_none = [{"papel": "ST", "urgencia": None, "motivo": "teste"}]
    r0 = E.recommend(players, need0, _buyer())
    rn = E.recommend(players, need_none, _buyer())
    assert set(r0["urgencia"]) == {0.0}
    assert set(rn["urgencia"]) == {50.0}
    # 10 % × 50 = 5 pontos de diferença (antes do limite/arredondamento) — era o bug: 0 somava como 50
    a = r0.set_index("_core")["score_scout"]
    b = rn.set_index("_core")["score_scout"]
    assert ((b - a).round(1) == 5.0).all()


# ─────────────────── TIL-SCOUT-077 — status de evidência por componente ───────────────────
def test_compatibilidade_sem_evidencia_nao_e_medida():
    tac = E.tactical_compatibility({"qualidade": 70}, {"tracos": ["posse e construção"]})
    assert tac["score"] == 50 and tac["status_evidencia"] == "NEUTRO POR AUSÊNCIA"
    st = E.component_status({"qualidade": 70}, E.transfer_realism({"qualidade": 70}, {}), tac,
                            E.chemistry({}, pd.DataFrame()), {"papel": "ST", "urgencia": 60}, .9)
    assert st["compatibilidade"]["status"] == "NEUTRO POR AUSÊNCIA"


def test_sinergia_sem_elenco_nao_e_medida():
    chem = E.chemistry({"papel": "ST"}, pd.DataFrame())
    st = E.component_status({"qualidade": 70}, {"score": 60}, {"score": 60, "evidencias": [1, 2]}, chem,
                            {"papel": "ST", "urgencia": 60, "evidencias": {}}, .9)
    assert st["sinergia"]["status"] == "NEUTRO POR AUSÊNCIA"
    roster = pd.DataFrame([{"nome": "Meia", "papel": "ATT_MID"}])
    chem2 = E.chemistry({"papel": "ST"}, roster)
    st2 = E.component_status({"qualidade": 70}, {"score": 60}, {"score": 60}, chem2, {"urgencia": 60}, .9)
    assert chem2["companheiros"] and st2["sinergia"]["status"] == "ESTIMADO"   # regra por posição, não medida


def test_viabilidade_com_financeiro_neutro_nao_e_medida():
    cand = {"qualidade": 70, "minutos_12m": 2000, "nacionalidade": "Brazil"}   # sem valor de mercado nem verba
    real = E.transfer_realism(cand, {"valor_elenco_eur": 1e8}, "Brazil")
    assert "financeiro" in real["fatores_neutros"]
    st = E.component_status(cand, real, {"score": 60}, {"score": 60}, {"urgencia": 60}, .9)
    assert st["viabilidade"]["status"] == "ESTIMADO"
    assert "financeiro" in st["viabilidade"]["motivo"]


def test_status_no_recommend_e_no_dossie():
    r = E.recommend(_market(), [{"papel": "ST", "urgencia": 70, "motivo": "t", "evidencias": {"xg": 1.0}}], _buyer())
    parts = r.iloc[0]["score_partes"]
    assert all(p["status"] in E.EVIDENCE_STATUS for p in parts.values())
    assert parts["sinergia"]["status"] == "NEUTRO POR AUSÊNCIA"           # sem elenco
    assert parts["urgencia"]["status"] == "MEDIDO"                         # necessidade com evidência do clube
    # nenhuma parte sem evidência aparece como medida
    for k, p in parts.items():
        if p["imputado"]:
            assert p["status"] in ("NEUTRO POR AUSÊNCIA", "INDISPONÍVEL")


def test_encaixe_sem_posicao_e_indisponivel():
    parts, imp = E.score_parts(70, 60, 55, 50, 60, None)
    assert parts["encaixe_posicao"]["status"] == "INDISPONÍVEL" and parts["encaixe_posicao"]["valor"] == 0


# ─────────────────── TIL-SCOUT-078 — reconciliação exata da nota final ───────────────────
def _check_reconcilia(row):
    total = math.fsum([row["score_subtotal"]] + [a["valor"] for a in row["score_ajustes"]])
    assert abs(total - row["score_scout"]) < 1e-9, (total, row["score_scout"], row["score_ajustes"])
    assert round(total, 1) == row["score_scout"]
    sub = math.fsum(p["contribuicao"] for p in row["score_partes"].values())
    assert abs(sub - row["score_subtotal"]) < 1e-9


def test_reconciliacao_com_todos_os_ajustes():
    players = _market()
    players.loc[0, "qualidade"] = np.nan                       # −8 por qualidade ausente
    buyer = _buyer(maior_valor_jogador_eur=1e6)                # estrela muito acima do patamar → teto ≤ 20 → −20
    players.loc[1, "valor_mercado_eur"] = 9e7
    players.loc[1, "valor_pico_3a_eur"] = 9e7
    r = E.recommend(players, [{"papel": "ST", "urgencia": 0, "motivo": "t"}], buyer, feedback_reason="muito caro, velho")
    regras = {a["regra"] for row in r.to_dict("records") for a in row["score_ajustes"]}
    assert {"feedback", "sem_qualidade"} <= regras
    for row in r.to_dict("records"):
        _check_reconcilia(row)


def test_reconciliacao_limite_e_arredondamento():
    players = _market()
    r = E.recommend(players, [{"papel": "ST", "urgencia": 0, "motivo": "t"}], _buyer(),
                    feedback_reason="caro velho físico estrangeiro característica agrega fase estilo")
    assert any(a["regra"] == "limite_0_100" for row in r.to_dict("records") for a in row["score_ajustes"]) or \
        (r["score_scout"] > 0).all()
    for row in r.to_dict("records"):
        _check_reconcilia(row)


def test_reconciliacao_inclui_votos():
    r = E.recommend(_market(), [{"papel": "ST", "urgencia": 60, "motivo": "t"}], _buyer())
    core = r.iloc[0]["_core"]
    v = E.apply_votes(r, {core: (3, 0)})
    row = v[v["_core"] == core].iloc[0].to_dict()
    # rodada 29: voto é nota humana separada — não entra nos ajustes nem muda a nota
    assert not any(a["regra"] == "votos" for a in row["score_ajustes"])
    assert row["score_scout"] == r[r["_core"] == core].iloc[0]["score_scout"]
    _check_reconcilia(row)
    # a lista de ajustes da linha original não foi alterada (cópia)
    assert not any(a["regra"] == "votos" for a in r.iloc[0]["score_ajustes"])


def test_reconciliacao_nao_muda_nota_nem_ordem():
    """A nota final continua igual à fórmula anterior (só a urgência 0 muda)."""
    players = _market()
    r = E.recommend(players, [{"papel": "ST", "urgencia": 64, "motivo": "t"}], _buyer(), feedback_reason="caro")
    for row in r.to_dict("records"):
        old = sum(p["contribuicao"] for p in row["score_partes"].values())
        old += E._feedback_adjust("caro", row["realismo"], row)
        if pd.isna(row.get("qualidade")):
            old -= 8
        assert round(float(np.clip(old, 0, 100)), 1) == row["score_scout"]


# ─────────────────── TIL-SCOUT-079 — sensibilidade com a fórmula final real ───────────────────
def test_sensibilidade_usa_formula_final():
    players = _market(n=30)
    r = E.recommend(players, [{"papel": "ST", "urgencia": 60, "motivo": "t"}], _buyer(), feedback_reason="caro")
    s = E.final_weight_sensitivity(r, delta=.05, top=5)
    assert set(s["por_parte"]) == set(E.SCOUT_WEIGHTS)
    assert all(0 <= v <= 1 for v in s["por_parte"].values())
    # com delta 0 a fórmula alternativa reproduz exatamente a nota final (inclusive ajustes): nada muda
    s0 = E.final_weight_sensitivity(r, delta=0.0, top=5)
    assert all(v == 1.0 for v in s0["por_parte"].values())
    assert E.final_scores(r, E.SCOUT_WEIGHTS).round(1).tolist() == r["score_scout"].tolist()


def test_sensibilidade_considera_ajuste_pos_peso():
    """Um −20 (teto de patamar) segura o jogador fora do top mesmo quando o peso muda: a função antiga ignorava."""
    base = _market(n=8)
    r = E.recommend(base, [{"papel": "ST", "urgencia": 60, "motivo": "t"}], _buyer())
    r = r.copy()
    first = r.index[0]
    r.at[first, "score_ajustes"] = list(r.at[first, "score_ajustes"]) + [{"regra": "teste", "valor": -50.0, "razao": "t"}]
    alt = E.final_scores(r, E.SCOUT_WEIGHTS)
    assert alt[first] < r.at[first, "score_scout"] - 40


# ─────────────── TIL-SCOUT-096 — nota de desempenho separada do mercado ───────────────
def _universe(n=40, seed=5):
    rng = np.random.default_rng(seed)
    rows = []
    for i in range(n):
        rows.append({"nome": f"Atacante {i}", "papel": "ST", "minutos_12m": float(rng.uniform(300, 3000)),
                     "minutos": float(rng.uniform(3000, 6000)), "idade": float(rng.integers(18, 34)),
                     "xg_p90": rng.uniform(.05, .8), "goals_p90": rng.uniform(0, .8), "shots_p90": rng.uniform(.5, 4),
                     "shots_on_target_p90": rng.uniform(.2, 2), "assists_p90": rng.uniform(0, .4),
                     "chances_created_p90": rng.uniform(0, 3), "rating_media": rng.uniform(6.2, 7.8),
                     "valor_mercado_eur": float(rng.uniform(2e5, 8e7)), "clube": f"Clube {i % 8}",
                     "clube_valor_total_eur": float(1e7 * (1 + i % 8))})
    return pd.DataFrame(rows)


def test_qualidade_desempenho_ignora_mercado():
    u = _universe()
    a = E.add_quality_scores(u)
    u2 = u.copy()
    rng = np.random.default_rng(99)
    u2["valor_mercado_eur"] = rng.uniform(1e5, 2e8, len(u2))       # só o mercado muda
    u2["valor_pico_3a_eur"] = rng.uniform(1e5, 2e8, len(u2))
    u2["clube_valor_total_eur"] = rng.uniform(1e6, 1e9, len(u2))
    b = E.add_quality_scores(u2)
    assert a["qualidade_desempenho"].notna().sum() >= 30
    pd.testing.assert_series_equal(a["qualidade_desempenho"], b["qualidade_desempenho"])
    # a nota oficial (híbrida) muda com o mercado — prova de que são coisas diferentes
    assert not a["qualidade"].equals(b["qualidade"])


def test_qualidade_desempenho_lacuna_sem_minutos():
    u = _universe(n=12)
    u.loc[0, "minutos_12m"] = 0.0
    u.loc[1, ["minutos_12m", "minutos"]] = [30.0, 30.0]
    d = E.add_quality_scores(u)
    assert pd.isna(d.at[0, "qualidade_desempenho"]) and pd.isna(d.at[1, "qualidade_desempenho"])


def _engine_base(tmp_path):
    """engine.py do ramo base (antes da rodada 28v), carregado de um arquivo temporário — para provar que nada mudou."""
    import importlib.util
    try:
        src = subprocess.run(["git", "show", "9e6e200:src/scout/engine.py"], capture_output=True, text=True,
                             cwd=ROOT, check=True).stdout
    except Exception:                                   # sem git (ex.: pacote do site): não há como comparar
        pytest.skip("histórico do git indisponível")
    f = tmp_path / "engine_base.py"
    f.write_text(src, encoding="utf-8")
    spec = importlib.util.spec_from_file_location("engine_base_r28u", f)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_qualidade_oficial_nao_mudou(tmp_path):
    """A coluna nova não altera a nota oficial nem o potencial: igual ao engine do ramo base."""
    old = _engine_base(tmp_path)
    u = _universe(n=60, seed=11)
    a, b = E.add_quality_scores(u), old.add_quality_scores(u)
    assert a["qualidade"].notna().sum() >= 40
    for col in b.columns:
        pd.testing.assert_series_equal(a[col], b[col], check_names=True)
    assert set(a.columns) - set(b.columns) == {"qualidade_desempenho"}


def test_ordem_das_sugestoes_so_muda_com_urgencia_zero(tmp_path):
    """Mesma nota e mesma ordem do ramo base quando a urgência não é 0 (TIL-SCOUT-076 só corrige o zero)."""
    old = _engine_base(tmp_path)
    players, buyer = _market(n=25, seed=4), _buyer()
    for urg in (64, None, 100, 0.5):
        need = [{"papel": "ST", "urgencia": urg, "motivo": "t"}]
        a = E.recommend(players, need, buyer, feedback_reason="caro")
        b = old.recommend(players, need, buyer, feedback_reason="caro")
        assert a["_core"].tolist() == b["_core"].tolist()
        assert a["score_scout"].tolist() == b["score_scout"].tolist()
    a = E.recommend(players, [{"papel": "ST", "urgencia": 0, "motivo": "t"}], buyer)
    b = old.recommend(players, [{"papel": "ST", "urgencia": 0, "motivo": "t"}], buyer)
    assert ((b.set_index("_core")["score_scout"] - a.set_index("_core")["score_scout"]).round(1) == 5.0).all()


# ─────────────── TIL-SCOUT-086 — experimento reproduzível desempenho × oficial ───────────────
def test_script_performance_only_em_fotografia_sintetica(tmp_path):
    out = tmp_path / "relatorio.md"
    snap = tmp_path / "foto.pkl"
    cmd = [sys.executable, str(ROOT / "scripts" / "scout_performance_only.py"), "--sintetico", str(snap),
           "--saida", str(out), "--json", str(tmp_path / "r.json")]
    res = subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT, timeout=300)
    assert res.returncode == 0, res.stderr
    txt = out.read_text(encoding="utf-8")
    assert "Top 5" in txt and "Top 20" in txt and "valor de mercado" in txt
    assert "SINTÉTICA" in txt
    import json
    data = json.loads((tmp_path / "r.json").read_text(encoding="utf-8"))
    assert data["posicoes"] and "spearman_mercado_oficial" in data["geral"]


# ─────────────── TIL-SCOUT-097 — seleção de base sem falso percentil ───────────────
def _base(age, n, estimada=None):
    return pd.DataFrame([{"nome": "Jovem", "papel": "ST", "minutos_12m": 0, "idade": age,
                          "selecao_base_jogos": n, "selecao_base_comp": "Mundial Sub-20 2025",
                          "idade_estimada": estimada}])


@pytest.mark.parametrize("age, n", [(17, 1), (17, 3), (17, 10), (22, 3), (np.nan, 3), (np.nan, 10)])
def test_selecao_de_base_e_contagem_nao_percentil(age, n):
    res = T.add_traits(_base(age, n))
    items = res.iloc[0]["caracteristicas"]
    base = [x for x in items if x["nome"] == "Seleção de base"]
    assert len(base) == 1
    assert base[0].get("percentil") is None
    assert base[0]["contagem"] == n and base[0]["tipo"] == "contagem"
    assert f"{n} jogo" in base[0]["porque"]
    promessa = [x for x in items if x["nome"] == "Grande promessa"]
    if n >= 3 and age == 17:
        assert promessa and promessa[0].get("percentil") is None and promessa[0]["contagem"] == n
    else:
        assert not promessa                                   # idade desconhecida ou 22 anos: não é promessa U21


def test_promessa_base_exige_idade_confiavel():
    res = T.add_traits(_base(19, 5, estimada="pela categoria de base"))
    assert not [x for x in res.iloc[0]["caracteristicas"] if x["nome"] == "Grande promessa"]


def test_traits_html_aguenta_item_sem_percentil():
    res = T.add_traits(_base(17, 4))
    html = T.traits_html(res.iloc[0]["caracteristicas"], 3, why=True)
    assert "Seleção de base" in html and "Grande promessa" in html
    assert "🏅" in res.iloc[0]["caracteristicas_top"]


# ───────────────────────── auxiliares ─────────────────────────
def _market(n=10, seed=1):
    rng = np.random.default_rng(seed)
    rows = []
    for i in range(n):
        rows.append({"nome": f"Centroavante {i}", "_core": f"centroavante {i}", "papel": "ST",
                     "qualidade": float(rng.uniform(55, 85)), "minutos_12m": float(rng.uniform(400, 3000)),
                     "idade": float(rng.integers(19, 33)), "nacionalidade": "Brazil",
                     "valor_mercado_eur": float(rng.uniform(5e5, 8e6)), "clube": f"Outro {i}",
                     "xg_p90": float(rng.uniform(.1, .7)), "goals_p90": float(rng.uniform(0, .7)),
                     "rating_media": float(rng.uniform(6.4, 7.6)), "confianca_pct": 70.0})
    return pd.DataFrame(rows)


def _buyer(**kw):
    b = {"clube": "Comprador FC", "club_aliases": ["Comprador FC"], "orcamento_proxy_eur": 5e6,
         "valor_elenco_eur": 6e7, "estilo": {"tracos": ["transição e ataque vertical"]}}
    b.update(kw)
    return b


def test_script_refaz_desempenho_de_fotografia_antiga():
    """Fotografia anterior à 28v (sem a coluna): o script refaz pela mesma regra a partir de _perf_raw/_conf."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("spo", ROOT / "scripts" / "scout_performance_only.py")
    spo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(spo)
    d = E.add_quality_scores(_universe(n=50, seed=8))
    refeita, origem = spo.performance_column(d.drop(columns=["qualidade_desempenho"]))
    assert "refeita" in origem
    ok = d["qualidade_desempenho"].notna()
    assert (refeita[ok] - d.loc[ok, "qualidade_desempenho"]).abs().max() <= 0.2   # _perf_raw/_conf são arredondados
    assert refeita[~ok].isna().all()


def test_revisao_voto_nao_inventa_nota_para_quem_nao_tem():
    import math

    import pandas as pd

    from src.scout.engine import apply_votes

    r = pd.DataFrame({"nome": ["Sem Nota", "Com Nota"], "_core": ["sem nota", "com nota"],
                      "score_scout": [float("nan"), 60.0]})
    out = apply_votes(r, {"sem nota": (2, 0), "com nota": (1, 0)}).set_index("nome")
    assert math.isnan(out.loc["Sem Nota", "score_scout"]) and out.loc["Com Nota", "score_scout"] == 60.0  # r29: voto fora da nota
    assert list(apply_votes(r, {"sem nota": (2, 0)})["nome"]) == ["Com Nota", "Sem Nota"]
