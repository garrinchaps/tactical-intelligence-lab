"""Missão final §11 — a nota nos dez cenários pedidos, pelo caminho real (`add_quality_scores` → `finalize_overall`)."""
import numpy as np
import pandas as pd
import pytest

from src.scout import engine as E
from src.scout import note_method as M
from src.scout import overall as O

METRICS = [m for m, _, high in E.ROLE_METRICS["ST"] if high and not m.startswith("rating")]


def _row(name, level=0.0, **kw):
    base = {"nome": name, "clube": f"Clube {name[-1]}", "clube_liga": "Liga Alfa", "papel": "ST", "idade": 26.0, "minutos_12m": 2600.0,
            "minutos": 6000.0, "jogos_12m": 32.0, "rating_12m": 6.9 + .25 * level, "rating_media": 6.9 + .25 * level, "valor_mercado_eur": 8e6 * 3 ** level}
    return {**base, **{m: 2.0 + .5 * level for m in METRICS}, **kw}


@pytest.fixture(scope="module")
def market(tmp_path_factory):
    old, O.CALIB_PATH = O.CALIB_PATH, tmp_path_factory.mktemp("cal") / "c.json"
    rng = np.random.default_rng(5)
    rows = [_row(f"Base {i}", rng.normal(), idade=float(rng.integers(19, 34)), minutos_12m=float(rng.integers(600, 3200))) for i in range(600)]
    top = {f"{m}": 4.5 for m in METRICS}
    rows += [_row("Completo", 1.0),
             _row("Sem notas dos jogos", 1.0, rating_12m=np.nan, rating_media=np.nan),
             _row("Sem valor", 1.0, valor_mercado_eur=np.nan, clube_liga="Liga Alfa"),
             _row("Sem histórico", 1.0, minutos=400.0, minutos_12m=400.0),
             _row("Fenômeno de 95 min", 2.0, minutos=95.0, minutos_12m=95.0, valor_mercado_eur=1e6, rating_12m=9.2, **top),
             _row("Fenômeno o ano todo", 2.0, minutos_12m=3000.0, valor_mercado_eur=60e6, **{**top, "rating_12m": 7.7}),
             _row("Jovem", 1.0, idade=18.0), _row("Veterano", 1.0, idade=37.0),
             _row("Zero minuto", 1.0, minutos_12m=0.0),
             _row("Liga rara", 1.0, clube_liga="Liga Sem Cobertura", clube="Único da Liga"),
             _row("Só nome", papel="ST", minutos_12m=np.nan, minutos=np.nan, valor_mercado_eur=np.nan, rating_12m=np.nan, rating_media=np.nan, **{m: np.nan for m in METRICS})]
    out = O.finalize_overall(E.add_quality_scores(pd.DataFrame(rows)))
    yield out.set_index("nome")
    O.CALIB_PATH = old


def test_toda_linha_tem_nota_ou_motivo_e_a_nota_fica_na_escala(market):
    q = market["qualidade"]
    assert (q.notna() ^ market["motivo_sem_nota"].notna()).all()
    assert q.dropna().between(1, 99).all() and np.isfinite(q.dropna()).all()


def test_dado_parcial_tira_a_parte_da_conta_e_nao_derruba_o_atleta(market):
    full, part = market.loc["Completo"], market.loc["Sem notas dos jogos"]
    assert part["ovr_peso_nota_jogos"] == 0 and pd.isna(part["ovr_nota_fotmob"])
    assert abs(full["qualidade"] - part["qualidade"]) <= 6          # se a falta virasse zero a queda passaria de 10
    assert any("não virou zero" in a for a in M.explain(part)["avisos"])


def test_sem_valor_de_mercado_a_nota_sai_marcada_como_provisoria(market):
    r = market.loc["Sem valor"]
    e = M.explain(r)
    assert pd.notna(r["qualidade"]) and e["indice_mercado"] is None and any("provisória" in a for a in e["avisos"])


def test_excepcional_em_amostra_minuscula_nao_passa_de_quem_fez_o_ano_todo(market):
    tiny, year = market.loc["Fenômeno de 95 min"], market.loc["Fenômeno o ano todo"]
    assert tiny["qualidade"] <= 62 and year["qualidade"] >= tiny["qualidade"] + 10
    assert tiny["qualidade_desempenho"] < year["qualidade_desempenho"] and tiny["confianca_pct"] < year["confianca_pct"]


def test_historico_curto_tem_menos_confianca_que_a_temporada_cheia(market):
    assert market.loc["Sem histórico", "confianca_pct"] < market.loc["Completo", "confianca_pct"]
    assert market.loc["Sem histórico", "qualidade"] <= market.loc["Completo", "qualidade"]


def test_jovem_e_veterano_com_os_mesmos_numeros_diferem_pouco_na_nota_e_muito_no_potencial(market):
    y, v = market.loc["Jovem"], market.loc["Veterano"]
    assert abs(y["qualidade"] - v["qualidade"]) <= 8
    assert y["potencial"] - y["qualidade"] > v["potencial"] - v["qualidade"]


def test_liga_quase_sem_cobertura_nao_quebra_e_nao_ganha_nivel_de_elite(market):
    assert pd.notna(market.loc["Liga rara", "qualidade"]) and market.loc["Liga rara", "ovr_nivel"] < 80


def test_sem_minuto_ou_sem_dado_nenhum_fica_sem_nota_com_o_motivo_certo(market):
    assert "não jogou" in market.loc["Zero minuto", "motivo_sem_nota"]
    assert "minutos" in market.loc["Só nome", "motivo_sem_nota"]


def test_estatistica_impossivel_nao_vira_nota(market):
    """Infinito e texto no lugar de número são tratados como sem dado."""
    rows = [_row(f"B{i}", (i % 7) / 3 - 1) for i in range(60)] + [_row("Impossível", 1.0, **{METRICS[0]: np.inf, METRICS[1]: "n/d"})]
    d = pd.DataFrame(rows)
    out = E.add_quality_scores(d).set_index("nome")
    assert np.isfinite(out["qualidade"].dropna()).all()
    clean = E.add_quality_scores(pd.DataFrame(rows[:-1] + [_row("Impossível", 1.0, **{METRICS[0]: np.nan, METRICS[1]: np.nan})])).set_index("nome")
    assert out.loc["Impossível", "qualidade"] == clean.loc["Impossível", "qualidade"]
