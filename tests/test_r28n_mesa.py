"""Rodada 28n — achados da Issue #33 / Mesa: FotMob falha fechada, estados do robô diário, /healthz."""
from __future__ import annotations

from pathlib import Path

import pytest

from src.data_hub.source_flags import flag_on, fotmob_enabled


@pytest.mark.parametrize("val,expected", [(None, False), ("", False), ("false", False), ("0", False),
                                          ("talvez", False), ("true", True), ("1", True), ("sim", True)])
def test_fotmob_falha_fechada(monkeypatch, val, expected):
    if val is None:
        monkeypatch.delenv("ENABLE_FOTMOB", raising=False)
    else:
        monkeypatch.setenv("ENABLE_FOTMOB", val)
    assert fotmob_enabled() is expected
    from src.data_hub.autosync import fotmob_enabled as auto
    assert auto() is expected


def test_fotmob_provider_sem_variavel_nao_liga(monkeypatch, tmp_path):
    monkeypatch.delenv("ENABLE_FOTMOB", raising=False)
    from src.data_hub.db import DataHubDB
    from src.data_hub.sources.fotmob import FotmobProvider
    db = DataHubDB(str(tmp_path / "t.db"))
    assert FotmobProvider(db).enabled is False
    assert FotmobProvider(db, enabled=True).enabled is True      # opt-in explícito no código continua possível
    monkeypatch.setenv("ENABLE_FOTMOB", "true")
    assert FotmobProvider(db, enabled=False).enabled is False    # argumento explícito vence a variável


def test_flag_explicito_vence():
    assert flag_on("QUALQUER", True) is True and flag_on("QUALQUER", False) is False


def test_estados_do_robo_diario(tmp_path, monkeypatch):
    from src.tools import site_atualizar as S
    ok, bad = S.COM_DADOS, S.FALHOU
    assert S.decide_state(False, [ok], ["matches"], True, False) == S.SKIPPED_MISSING_TOKEN
    assert S.decide_state(True, [bad] * 4, [], False, False) == S.FAILED
    # Mesa, TIL-35-OPS-002: com uma etapa que falhou, "nada mudou" não prova que não havia novidade (antes: NO_NEW_DATA)
    assert S.decide_state(True, [ok, bad, ok, ok], [], False, False) == S.PARTIAL
    assert S.decide_state(True, [ok, S.SEM_NOVIDADES], [], False, False) == S.NO_NEW_DATA
    assert S.decide_state(True, [ok, ok], ["matches"], False, False) == S.PUBLISHED
    assert S.decide_state(True, [ok], ["matches"], False, False, sent=False) == S.FAILED
    summ = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summ))
    assert S.report_state(S.SKIPPED_MISSING_TOKEN, "x", tmp_path) != 0       # token ausente nunca termina verde
    assert S.report_state(S.FAILED, "y", tmp_path) != 0
    assert S.report_state(S.NO_NEW_DATA, "z", tmp_path) == 0
    assert "NO_NEW_DATA" in summ.read_text(encoding="utf-8")
    assert (tmp_path / "site_estado.json").exists()


def test_sem_token_main_para_antes_de_baixar(monkeypatch):
    from src.tools import site_atualizar as S
    monkeypatch.delenv("HF_TOKEN", raising=False)
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    assert S.main([]) == S.EXIT_CODES[S.SKIPPED_MISSING_TOKEN]


def test_workflow_sem_token_fica_vermelho():
    wf = Path(".github/workflows/site-atualizar.yml").read_text(encoding="utf-8")
    assert "SKIPPED_MISSING_TOKEN" in wf and "exit 8" in wf


def test_champions_2026_27_junta_espn_e_fotmob():
    import pandas as pd
    from src.data_hub.comp_names import harmonize_seasons
    df = pd.DataFrame({
        "competition_name": ["UEFA Champions League", "UEFA Champions League", "UEFA Champions League",
                             "Brasileirão Série A", "Brasileirão Série A"],
        "season_name": ["2026", "2026/2027", "2026", "2026", "2026"],
        "match_date": ["2026-12-08", "2026-11-25", "2026-03-10", "2026-12-03", "2026-03-01"],
    })
    s = list(harmonize_seasons(df))
    assert s[0] == "2026/27" and s[1] == "2026/27"      # dezembro de 2026 (ESPN "2026") = 2026/27 (FotMob)
    assert s[2] == "2025/26"                            # março de 2026 é o fim da temporada anterior
    assert s[3] == "2026" and s[4] == "2026"            # competição de ano único não muda


def test_espn_completa_nascimento_e_pais(tmp_path):
    import sqlite3
    import pandas as pd
    from src.data_hub.db import DataHubDB
    from src.scout.engine import attach_roster_identity
    db = DataHubDB(str(tmp_path / "t.db"))
    with sqlite3.connect(str(tmp_path / "t.db")) as c:
        c.execute("CREATE TABLE espn_rosters (team_id INTEGER, team TEXT, league TEXT, athlete_id INTEGER, name TEXT, "
                  "birth TEXT, citizenship TEXT, position TEXT, jersey TEXT, status TEXT, injuries TEXT, fetched_at TEXT)")
        c.execute("INSERT INTO espn_rosters VALUES (1,'Club Nacional','par.1',9,'Mauro Coronel','2007-01-10','Paraguay',"
                  "'D','4','','','2026-12-01')")
        c.execute("INSERT INTO espn_rosters VALUES (2,'Toluca','mex.1',8,'Helinho','2000-06-25','Brazil','F','11','','',"
                  "'2026-12-01')")
        c.execute("INSERT INTO espn_rosters VALUES (3,'Outro FC','mex.1',7,'Helinho','1990-01-01','Brazil','F','9','','',"
                  "'2026-12-01')")
    hist = pd.DataFrame({"core_nome": ["mauro coronel", "helinho", "ninguem"],
                         "ultimo_time": ["Nacional", "Deportivo Toluca", "Nacional"], "fotmob_id": [None, None, None]})
    out = attach_roster_identity(db, hist)
    assert out.loc[0, "nacionalidade_fm"] == "Paraguay" and str(out.loc[0, "nascimento_fm"]).startswith("2007")
    assert out.loc[1, "nacionalidade_fm"] == "Brazil" and str(out.loc[1, "nascimento_fm"]).startswith("2000")
    assert out.loc[2, "nascimento_fm"] is None or pd.isna(out.loc[2, "nascimento_fm"])   # sem casamento = lacuna


def test_liga_com_poucos_titulares_usa_colocacao_geral():
    import numpy as np
    import pandas as pd
    from src.scout.overall import league_band
    n = 40
    liga = ["Brasileirão Série B"] * 36 + ["Emirados — Pro League"] * 4
    u = pd.DataFrame({"clube_liga": liga, "minutos_12m": [2500] * n, "qualidade": [60] * 36 + [55, 55, 55, 55]})
    s = pd.Series(list(np.linspace(-1, 1, 36)) + [2.5, -1, -1, -1])     # o 1º dos Emirados é o melhor de todos
    comps = pd.DataFrame({"_zR": [np.nan] * n, "R": [np.nan] * n, "L": [58.0] * n})
    q = league_band(u, comps, s)["qualidade"]
    assert q.iloc[36] > 55 + 5                                           # o destaque da liga pequena sobe
