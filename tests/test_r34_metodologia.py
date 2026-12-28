"""Missão final — a nota tem UMA configuração, fixa e versionada (60/10/20/10). O aplicativo não escolhe pesos sozinho."""
import json

import numpy as np
import pandas as pd
import pytest

from src.scout import overall as O
from tests.test_r27_overall_base import _universe

KEYS = {"wR": .6, "wP": .1, "wT": .2, "wL": .1}


@pytest.fixture(autouse=True)
def _pasta(tmp_path, monkeypatch):
    monkeypatch.setattr(O, "CALIB_PATH", tmp_path / "overall_calibration.json")


def test_os_pesos_sao_60_10_20_10_e_somam_100():
    from src.scout import note_method as M

    assert dict(M.WEIGHTS) == KEYS and sum(M.WEIGHTS.values()) == pytest.approx(1.0)
    assert O.DEFAULT_WEIGHTS == KEYS and M.VERSION and M.HISTORY[-1]["versao"] == M.VERSION
    with pytest.raises(TypeError):
        M.WEIGHTS["wR"] = .4                      # ninguém troca peso em memória


@pytest.mark.parametrize("bad", [{"wR": .7, "wP": .1, "wT": .2, "wL": .1}, {"wR": 1.1, "wP": -.1, "wT": 0, "wL": 0}, {"wR": 1.0}])
def test_configuracao_invalida_para_a_montagem(bad):
    from src.scout import note_method as M

    with pytest.raises(ValueError):
        M.check(bad)


def test_a_grade_nunca_troca_os_pesos(monkeypatch):
    """Referências que fazem a grade preferir OUTRA combinação: antes a montagem adotava; agora fica 60/10/20/10."""
    u = _universe()
    comps = O.components(u.assign(qualidade_base=60.0, minutos_temporada_anterior=np.nan))
    names = list(u["nome"].iloc[:60])
    perf = comps["P"].iloc[:60].rank(pct=True)
    targets = {n: float(50 + 40 * p) for n, p in zip(names, perf)}   # quem manda aqui é o desempenho, não o valor
    rep = O.calibrate(u, comps, anchors=names[:5], ceilings={}, targets=targets)
    best = min((g for g in rep["grade"] if g["aceito"]), key=lambda g: g["erro_medio_alvos"])
    assert {k: best[k] for k in KEYS} != KEYS     # o cenário realmente tenta trocar
    assert rep["pesos"] == KEYS and rep["erro_cv"] is not None
    assert rep["correcao"] is not None            # a correção continua aprendida, com os pesos fixos


def test_pequena_mudanca_nos_dados_nao_muda_peso_e_mesma_entrada_da_mesma_nota():
    u = _universe()
    a, b = O.finalize_overall(u), O.finalize_overall(u)
    pd.testing.assert_series_equal(a["qualidade"], b["qualidade"])
    v = u.astype({"minutos_12m": float})
    idx = v.sample(frac=.01, random_state=3).index
    v.loc[idx, "minutos_12m"] = v.loc[idx, "minutos_12m"] * .5
    c = O.finalize_overall(v)
    assert json.loads(O.CALIB_PATH.read_text(encoding="utf-8"))["pesos"] == KEYS
    same = ~u.index.isin(idx)
    assert (a["qualidade"] - c["qualidade"])[same].abs().max() <= 1


def test_arquivo_de_calibracao_antigo_nao_traz_pesos_de_volta():
    O.CALIB_PATH.write_text(json.dumps({"pesos": {"wR": .4, "wP": .15, "wT": .3, "wL": .15}}), encoding="utf-8")
    assert O.load_weights() == KEYS


def test_cada_avaliacao_diz_a_versao_da_metodologia():
    from src.scout import note_method as M

    out = O.finalize_overall(_universe())
    assert out["ovr_metodologia"].eq(M.VERSION).all()
    doc = json.loads(O.CALIB_PATH.read_text(encoding="utf-8"))
    assert doc["metodologia"] == M.VERSION and doc["pesos_escolhidos_por"] == "configuração fixa"


def test_ingrediente_ausente_sai_da_conta_e_nao_vira_zero():
    u = _universe()
    i = int(u.index[(u["papel"] == "CM") & (u["minutos_12m"] > 2500)][0])
    u.loc[i, "rating_12m"] = np.nan
    out = O.finalize_overall(u)
    r = out.loc[i]
    assert pd.isna(r["ovr_nota_fotmob"]) and r["ovr_peso_nota_jogos"] == 0
    cols = ["ovr_peso_mercado", "ovr_peso_desempenho", "ovr_peso_nota_jogos", "ovr_peso_nivel"]
    assert r[cols].sum() == pytest.approx(100, abs=.3) and r["ovr_peso_mercado"] > 60
    full = out[out["ovr_nota_fotmob"].notna() & (out["minutos_12m"] >= 1350)]
    assert full[cols].sum(axis=1).between(99.7, 100.3).all() and full["ovr_peso_mercado"].max() <= 60.1


def test_explicacao_separa_qualidade_medida_de_mercado_e_marca_a_falta_de_valor():
    from src.scout import note_method as M

    row = {"qualidade": 74, "qualidade_desempenho": 63.2, "ovr_reputacao": 88, "ovr_desempenho": 60, "ovr_nota_fotmob": np.nan, "ovr_nivel": 70,
           "ovr_peso_mercado": 75.0, "ovr_peso_desempenho": 12.5, "ovr_peso_nota_jogos": 0.0, "ovr_peso_nivel": 12.5, "valor_mercado_eur": 2e6,
           "ovr_metodologia": M.VERSION, "papel": "CM"}
    e = M.explain(row)
    assert e["qualidade_esportiva"] == 63 and e["indice_mercado"] == 88 and e["versao"] == M.VERSION
    assert any("notas dos jogos" in a.lower() for a in e["avisos"]) and any("75%" in a for a in e["avisos"])
    none = M.explain({**row, "valor_mercado_eur": np.nan, "ovr_reputacao": np.nan, "ovr_peso_mercado": 0.0, "ovr_faixa_liga": "titular sem valor de mercado: colocação dentro da liga"})
    assert none["indice_mercado"] is None and any("valor de mercado" in a and "provisória" in a for a in none["avisos"])
    gk = M.explain({**row, "papel": "GK"})
    assert any("goleiro" in a.lower() for a in gk["avisos"])
    assert M.explain({"qualidade": np.nan, "minutos_12m": 60, "papel": "CM"})["sem_nota"]


@pytest.mark.parametrize("row,word", [({"papel": "", "minutos_12m": 900}, "função"), ({"papel": "ST", "minutos_12m": 0}, "não jogou"),
                                      ({"papel": "ST", "minutos_12m": np.nan}, "minutos"), ({"papel": "ST", "minutos_12m": 45}, "90"),
                                      ({"papel": "GK", "minutos_12m": 1800}, "números")])
def test_quem_fica_sem_nota_tem_o_motivo_escrito(row, word):
    from src.scout import note_method as M

    assert word in M.missing_reason({**row, "qualidade": np.nan})
    assert M.missing_reason({**row, "qualidade": 70}) is None


def test_motivo_e_gravado_na_montagem_para_todo_mundo_sem_nota():
    u = _universe()
    u.loc[[5, 6], "qualidade"] = np.nan
    u.loc[6, "minutos_12m"] = 0
    out = O.finalize_overall(u)
    no = out["qualidade"].isna()
    assert no.loc[[5, 6]].all() and out.loc[no, "motivo_sem_nota"].str.len().gt(10).all()
    assert out.loc[~no, "motivo_sem_nota"].isna().all()


def test_boa_fase_nao_passa_por_cima_da_referencia_do_dono_mas_ma_fase_desconta(monkeypatch):
    monkeypatch.setattr(O, "REFERENCE_TARGETS", {"Ana Souza": 88, "Bia Lima": 88})
    monkeypatch.setattr(O, "REFERENCE_CEILINGS", {"Caio Reis": 85})
    monkeypatch.setattr(O, "POTENTIAL_TARGETS", {})
    good, bad = [8.4, 8.6, 8.2, 8.5, 8.3], [5.6, 5.8, 6.0, 5.9, 5.7]
    u = pd.DataFrame({"nome": ["Ana Souza", "Bia Lima", "Caio Reis", "Davi Alves"], "clube": "X", "minutos_12m": 3000,
                      "qualidade": [89.0, 88.0, 90.0, 80.0], "potencial": [90.0] * 4, "forma_5": [good, bad, good, good],
                      "rating_12m": [7.6] * 4, "ultimo_jogo": ["2026-11-20"] * 4})
    out = O.form_adjust(O.anchor_to_references(u))
    q = out.set_index("nome")["qualidade"]
    assert q["Ana Souza"] == 89 and q["Bia Lima"] < 88 and q["Caio Reis"] == 85 and q["Davi Alves"] > 80
    assert (out["potencial"] >= out["qualidade"]).all()


def test_painel_da_nota_mostra_campo_e_mercado_separados_sem_valor_em_euros():
    from streamlit.testing.v1 import AppTest

    from src.scout import note_method as M

    def page(row):
        from src.ui import player_fm

        player_fm.note_panel(row)

    row = {"qualidade": 74.0, "qualidade_desempenho": 63.2, "ovr_reputacao": 88.0, "ovr_desempenho": 60.0, "ovr_nota_fotmob": None, "ovr_nivel": 70.0,
           "ovr_peso_mercado": 75.0, "ovr_peso_desempenho": 12.5, "ovr_peso_nota_jogos": 0.0, "ovr_peso_nivel": 12.5, "valor_mercado_eur": 2e6,
           "ovr_metodologia": M.VERSION, "papel": "CM", "minutos_12m": 2000.0}
    t = AppTest.from_function(page, args=(row,)).run()
    text = " ".join(x.value for x in [*t.markdown, *t.caption]) + " ".join(f"{m.label} {m.value}" for m in t.metric)
    assert not t.exception and "Qualidade esportiva medida 63" in text and "Índice de mercado 88" in text
    assert "75%" in text and M.VERSION in text and "2000000" not in text
    t = AppTest.from_function(page, args=({"papel": "CM", "minutos_12m": 45.0, "qualidade": None},)).run()
    assert not t.exception and "90 minutos" in " ".join(x.value for x in t.info)


def test_fotografia_antiga_sem_a_versao_nao_inventa_pesos():
    from src.scout import note_method as M

    e = M.explain({"qualidade": 80, "papel": "ST", "valor_mercado_eur": 1e6})
    assert e["versao"] is None and all(p["peso"] is None for p in e["partes"])
