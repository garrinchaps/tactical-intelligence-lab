"""ASSIST-COVERAGE-AND-INFERENCE-001: perigo em várias dimensões, cobertura no corpo da resposta, desenho = hipótese."""
import pandas as pd
import pytest

from src.intelligence.lab_ai import answer_judge as J
from src.intelligence.lab_ai import brain as B
from src.intelligence.lab_ai import danger as D
from src.intelligence.lab_ai import reasoning as R


@pytest.fixture(scope="module")
def final():
    from src.connectors.statsbomb_connector import load_demo_events
    from src.ingestion.statsbomb_loader import StatsBombDataLoader

    df = StatsBombDataLoader._parse_raw_events(None, load_demo_events(3869685), 3869685)
    meta = {"match_id": 3869685, "home_team_name": "Argentina", "away_team_name": "France", "home_score": 3,
            "away_score": 3, "data_source": "statsbomb", "competition_name": "FIFA World Cup"}
    return meta, df


def test_quem_criou_perigo_mostra_varias_dimensoes_e_o_criterio(final):
    meta, df = final
    md = B.respond("quem mais criou perigo?", meta, df, {})["markdown"]
    assert "pelo critério de" in md
    for dim in ("Chutes", "xG", "Passes p/ chute", "xA", "Ações na área"):
        assert dim in md
    assert "de pênalti" in md and "sem contar pênaltis" in md      # pênalti não infla o perigo em silêncio
    assert "Outro critério, outro líder" in md


def test_perigo_filtra_o_time_citado(final):
    meta, df = final
    md = B.respond("quem foi mais perigoso na França?", meta, df, {}, pt=lambda t: {"France": "França"}.get(t, t))["markdown"]
    nums = md.split("**Os números")[1].split("**Outro")[0]
    assert "(França)" in nums and "(Argentina)" not in nums


def test_fonte_so_com_estatisticas_nao_inventa_dimensoes():
    g = R.Game("A", "B", 1, 0, {})
    g.players = pd.DataFrame({"player": ["x", "y", "z"], "team": ["A", "A", "B"], "minutes": [90, 90, 90],
                              "totalShots": [3, 1, 2], "xg": [.8, .1, .3], "chances_created": [0, 3, 1]})
    md = D.h_danger(g, "quem criou mais perigo?", "A", None)
    assert "Não medido nesta fonte" in md and "xa" in md.lower()
    assert "Ações na área 0" not in md


def test_cobertura_parcial_aparece_no_texto():
    miss = J.missing("quem fez mais desarmes e quantos escanteios?", "Fulano fez 5 desarmes.")
    assert miss == ["escanteio"]
    r = B._coverage_note("quem fez mais desarmes e quantos escanteios?",
                         {"markdown": "Fulano fez 5 desarmes.\n\n_Fonte: lances; A 1 x 0 B._"})
    assert "não tratou de escanteio" in r["markdown"] and r["markdown"].rstrip().endswith("B._")


def test_desenho_nominal_vira_hipotese_com_sinal_dos_lances(final):
    meta, df = final
    g = B._game_memo(meta, df, {}, None, lambda t: t)
    txt = R.formation_hypothesis(g, "4-3-3", "4-2-3-1",
                                 {"titulo": "France com a bola: Volante único: os lados dele (meia-espaços) ficam livres"})
    assert txt.startswith("Hipótese pelo desenho nominal") and "não fato observado" in txt
    assert "Nos lances" in txt and ("APOIA" in txt or "CONTRARIA" in txt or "inconclusivo" in txt)


def test_desenho_sem_lances_diz_que_nao_da_para_conferir():
    g = R.Game("A", "B", 1, 0, {})
    txt = R.formation_hypothesis(g, "4-3-3", "4-2-3-1", {"titulo": "B com a bola: os lados ficam livres"})
    assert "não dá para conferir em campo" in txt


def test_r28j_xa_dos_lances_aparece_como_estimativa(final):
    meta, df = final
    md = B.respond("quem mais criou perigo?", meta, df, {})["markdown"]
    assert "xA estimado" in md and "não é o xA oficial" in md
    # jogo só com estatísticas da fonte: xA é o publicado, sem o rótulo de estimativa
    g = R.Game("A", "B", 1, 0, {})
    g.players = pd.DataFrame({"player": ["x", "y"], "team": ["A", "B"], "minutes": [90, 90],
                              "xg": [.8, .3], "xa": [.2, .4]})
    md2 = D.h_danger(g, "quem criou mais perigo?", "A", None)
    assert "xA" in md2 and "estimado" not in md2
