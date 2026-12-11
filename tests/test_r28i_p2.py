"""P2 da Mesa: proveniência nos cartões da busca, contexto do jogo na Escalação, incerteza nos Rankings."""
import pandas as pd

from src.data_hub.license_policy import provenance_label
from src.scout import evaluation as EV
from src.ui import matchday_view as MV
from src.ui.components import result_card_html


def test_cartao_da_busca_traz_fonte_licenca_e_data():
    m = {"home_team_name": "A", "away_team_name": "B", "home_score": 1, "away_score": 0, "competition_name": "X",
         "match_date": "2026-11-30", "data_source": "espn", "last_synced": "2026-12-01T10:00:00"}
    html = result_card_html(m, "📊")
    assert "ESPN" in html and "uso pessoal" in html and "2026-12-01" in html
    assert provenance_label("fonte_nova") == "fonte_nova · licença não conferida"
    assert provenance_label("") == ""


def test_contexto_do_jogo_e_sem_rival_generico():
    f = {"kickoff": "2026-12-10T21:30:00", "competition": "Brasileirão", "source": "ESPN"}
    a = {"jogos": [1] * 12, "dias_desde_ultima_escalacao": 4, "fonte_elenco": "FotMob"}
    b = {"jogos": [1] * 9, "dias_desde_ultima_escalacao": 6, "fonte_elenco": "ESPN"}
    txt = " ".join(MV.fixture_context("Cruzeiro", "Atlético-MG", f, a, b))
    # rodada 28m: horário de Brasília (21:30 UTC = 18:30) e data no formato brasileiro
    assert "Atlético-MG" in txt and "10/12/2026" in txt and "18:30 (Brasília)" in txt and "Brasileirão" in txt
    assert "12 jogo(s)" in txt and "9 jogo(s)" in txt and "FotMob" in txt
    assert "hipotético" in " ".join(MV.fixture_context("Cruzeiro", "Bahia", None, a, b))
    assert "Sem adversário" in MV.fixture_context("Cruzeiro", "Cruzeiro", f, a, b)[0]
    assert "Sem adversário" in MV.fixture_context("Cruzeiro", "", f, a, b)[0]


def test_ranking_com_nivel_da_liga_e_margem():
    df = pd.DataFrame({"comp": ["Liga A", "Liga B", "Liga C"], "minutes": [900, 3600, 0],
                       "desempenho_90": [70.0, 65.0, None]})
    niv = [{"comp": "Liga A", "nivel": .8, "base": "modelo aprendido"},
           {"comp": "Liga B", "nivel": .6, "base": "estimativa prévia (menos de 3 jogadores ligando réguas)"}]
    out = EV.uncertainty_columns(df, niv)
    assert list(out["nivel_base"]) == ["aprendido", "estimado", "sem nível"]
    assert out["margem"].iloc[0] == 15 and out["margem"].iloc[1] < out["margem"].iloc[0]
    assert pd.isna(out["margem"].iloc[2])                 # sem minutos/valor: sem margem inventada


def test_r28j_margem_rotulada_como_heuristica():
    from pathlib import Path
    src = (Path(__file__).resolve().parents[1] / "src" / "ui" / "pages" / "rankings.py").read_text(encoding="utf-8")
    assert "Faixa pela amostra (regra, não é IC)" in src
    assert "NÃO é intervalo de confiança" in src and "± margem" not in src
