"""Rodada 34 — "Championship" é a segunda divisão inglesa, não a Champions League.

A lista de palavras de copa tem "champions", e "Championship" contém "champions": Derby, Millwall, Wrexham e os outros clubes ficavam SEM liga no Scout, sem país,
com previsão de mata-mata e sem classificação no painel."""
import json

import pandas as pd
import pytest

from src.analytics.score_probs import stage_info
from src.data_hub.gender import comp_country
from src.scout import engine as E
from src.ui.pages.competition import comp_format

SECOND_TIER = ["Championship", "English Championship", "EFL Championship", "Inglaterra — Championship"]
OTHERS = ["Scottish Championship", "Escócia — Championship", "USL Championship"]
CUPS = ["UEFA Champions League", "Champions League", "CONCACAF Champions Cup", "UEFA European Championship", "African Nations Championship", "World Championship",
        "European Championship U21"]


@pytest.mark.parametrize("name", SECOND_TIER + OTHERS)
def test_championship_e_liga_em_todas_as_telas(name):
    assert not E.is_cup_competition(name)
    assert comp_format(name) == "liga"
    assert stage_info(name)["tipo"] == "pontos"


@pytest.mark.parametrize("name", CUPS)
def test_copas_continuam_copas(name):
    assert E.is_cup_competition(name) and comp_country(name) is None and stage_info(name)["tipo"] != "pontos"


def test_o_pais_da_championship():
    assert [comp_country(n) for n in SECOND_TIER] == ["en"] * 4
    assert [comp_country(n) for n in OTHERS] == [None, None, "us"]        # a Escócia não tem código na tabela: lacuna, não Inglaterra


def test_o_clube_da_championship_tem_liga_no_scout():
    games = json.dumps([{"match_date": f"2026-0{m}-10", "team_name": "Millwall", "competition_name": "Championship"} for m in range(1, 7)])
    u = pd.DataFrame([dict(nome=n, clube="Millwall", clube_liga="Championship", clube_pais="England", competicao_principal="Championship",
                           competicao_principal_time="Millwall", ultimos_jogos=games) for n in ("Jake Cooper", "Caleb Taylor")])
    assert E.fix_club_leagues(u)["clube_liga"].tolist() == ["Championship"] * 2


def test_a_liga_principal_do_time_no_painel(tmp_path):
    from src.analytics.team_report import main_competition
    from src.data_hub.db import DataHubDB

    db = DataHubDB(db_path=tmp_path / "t.db", schema_path="database/schema.sql")
    day = lambda i: (pd.Timestamp.today() - pd.Timedelta(days=7 * i)).date().isoformat()
    with db.connect() as c:
        for i in range(8):
            c.execute("INSERT INTO matches (match_id, match_date, competition_name, season_name, home_team_name, away_team_name, home_score, away_score, data_level, "
                      "data_source) VALUES (?, ?, ?, '2026/27', 'Millwall', ?, 1, 0, 'RESULT', 'espn')",
                      (i, day(i), "Championship" if i < 6 else "Torneio de Verão", f"Rival {i}"))
    assert main_competition(db, ["Millwall"]) == "Championship"
