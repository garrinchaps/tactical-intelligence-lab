"""Rodada 34 — PPDA aproximado só com as três ações medidas.

PPDA aproximado = passes do rival ÷ (desarmes + interceptações + faltas). A ação que a partida não mediu entrava como zero: um jogo só com as faltas dava 450 ÷ 12 =
37,5, "marca mais atrás e espera o rival", e essa leitura vai para o plano de jogo e para o estilo do clube no Scout."""
import pandas as pd
import pytest

from src.analytics import postmatch as PM, tactical_identity as TI
from src.scout import engine as E


def games(**kw):
    return pd.DataFrame([{"c_passes_total": 450., "f_tackles_won": 18., "f_interceptions": 10., "f_fouls": 12., **kw}])


def test_as_tres_medidas_a_conta_e_a_mesma():
    assert TI._stats_profile(games())["ppda_aprox"] == pytest.approx(450 / 40)
    assert PM.with_ppda(games().iloc[0].to_dict())["f_ppda"] == pytest.approx(11.25)
    assert E._derive_style({"tackles_won": 18, "interceptions": 10, "fouls": 12}, {"passes_total": 450})["ppda_aprox"] == 11.2


@pytest.mark.parametrize("missing", ["f_tackles_won", "f_interceptions", "f_fouls"])
def test_faltando_uma_nao_ha_ppda(missing):
    g = games(**{missing: None})
    assert pd.isna(TI._stats_profile(g)["ppda_aprox"])
    assert PM.with_ppda(g.iloc[0].to_dict())["f_ppda"] is None
    own = {k[2:]: v for k, v in g.iloc[0].items() if k.startswith("f_") and pd.notna(v)}
    st = E._derive_style(own, {"passes_total": 450})
    assert st["ppda_aprox"] is None and "espera o rival" not in str(st)


def test_o_jogo_sem_a_medida_nao_puxa_a_media():
    g = pd.concat([games(), games(f_tackles_won=None, f_interceptions=None)], ignore_index=True)
    assert TI._stats_profile(g)["ppda_aprox"] == pytest.approx(11.25)
