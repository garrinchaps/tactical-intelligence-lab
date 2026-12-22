"""Rodada 28u — TIL-DATA-037: cada KPI de Dados & Fontes tem a própria proveniência."""
import pandas as pd

from src.data_hub.registry import DataLevel
from src.ui.pages.catalog import overview_kpis


def _cat():
    return pd.DataFrame({"data_level": [DataLevel.EVENTS] * 2 + [DataLevel.BOXSCORE] * 3 + [DataLevel.RESULT] * 5,
                         "match_date": ["2026-01-0%d" % (i + 1) for i in range(9)] + ["2026-12-20"]})


def test_cada_kpi_tem_registro_proprio_com_o_seu_valor():
    k = overview_kpis(_cat(), with_events=1)
    recs = [r for _, _, r in k]
    # rodada 28v (TIL-DATA-080/081): + partidas únicas e última gravação no banco (8 cartões)
    assert len({r.key for r in recs}) == len(recs) == 8
    v = {r.key: r.value for r in recs}
    assert [v[k] for k in ("db_partidas", "db_eventos_nivel", "db_eventos_baixados", "db_boxscore", "db_placar",
                           "db_ultimo_jogo")] == [10, 2, 1, 3, 5, "2026-12-20"]
    assert v["db_partidas_unicas"] is None and v["db_ultima_ingestao"] is None   # sem as colunas: lacuna
    assert all(r.method for r in recs) and len({r.method for r in recs}) == 8


def test_mudar_eventos_baixados_nao_muda_o_total():
    a = {r.key: r.value for _, _, r in overview_kpis(_cat(), with_events=1)}
    b = {r.key: r.value for _, _, r in overview_kpis(_cat(), with_events=7)}
    assert a["db_partidas"] == b["db_partidas"] == 10
    assert a["db_eventos_baixados"] == 1 and b["db_eventos_baixados"] == 7


def test_catalogo_vazio_nao_inventa_data():
    k = overview_kpis(pd.DataFrame(columns=["data_level", "match_date"]), with_events=0)
    assert k[-1][1] == "—" and k[-1][2].value is None
