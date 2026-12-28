"""Rodada 34 — número por 90 do Scout: só contam os minutos dos jogos em que a fonte MEDIU aquele número.

A FotMob publica xG em 7 de cada 10 jogos e "passes que quebram linhas" em 1 de cada 7; o resumo da ESPN não traz passes nem desarmes
(sondagem 51721386870). O por 90 dividia pelos minutos de TODOS os jogos: quem tinha 3 anos de histórico aparecia com 1/3 do valor de quem
chegou agora — ausência virando zero. E a FotMob não escreve o zero: num jogo medido, ausente É zero."""

import json

import pandas as pd
import pytest

from src.scout import engine as E
from tests.test_r34_fix_partida_repetida import XI, squad

XG = {"xg": 0.5, "totalShots": 3, "line_breaking_passes": 4}
PLAIN = {"accurate_passes": 30, "accurate_passes_total": 40, "tackles": 2, "interceptions": 1, "recoveries": 5, "totalGoals": 1}


@pytest.fixture(autouse=True)
def _pasta(tmp_path, monkeypatch):
    from pathlib import Path

    from src.analytics import opponent_strength as OS

    monkeypatch.chdir(tmp_path)
    (tmp_path / "database").symlink_to(Path(__file__).resolve().parents[1] / "database")
    OS._CACHE.clear()


def base(tmp_path, games, club="AZ"):
    """`games`: (fonte, competição, números do 1º atleta de linha, números dos outros de linha, números do goleiro)."""
    from src.data_hub.db import DataHubDB

    db = DataHubDB(db_path=tmp_path / "t.db", schema_path="database/schema.sql")
    names = squad("Alkmaar")
    with db.connect() as conn:
        for i, (src, comp, first, others, keeper) in enumerate(games):
            mid, day = 100 + i, (pd.Timestamp.today() - pd.Timedelta(days=7 * (i + 1))).strftime("%Y-%m-%d")
            conn.execute("INSERT INTO matches (match_id, match_date, competition_name, season_name, home_team_name, away_team_name, home_score, "
                         "away_score, data_level, data_source) VALUES (?,?,?,'2026',?,?,1,0,'BOXSCORE',?)", (mid, day, comp, club, f"Rival {i}", src))
            for j, name in enumerate(names):
                stats = keeper if j == 0 else first if j == 1 else others
                conn.execute("INSERT INTO match_player_stats (match_id, team_name, player_name, position, minutes, rating, stats_json) "
                             "VALUES (?,?,?,?,90,7.0,?)", (mid, club, name, XI[j], json.dumps(stats)))
    return db


def athlete(h, n=1):
    return h[h["nome_observado"] == squad("Alkmaar")[n]].iloc[0]


def test_o_jogo_em_que_o_numero_nao_foi_medido_nao_divide(tmp_path):
    games = [("fotmob", "Liga", {**PLAIN, **XG}, {**PLAIN, **XG}, PLAIN)] * 4 + [("fotmob", "Estadual", PLAIN, PLAIN, PLAIN)] * 4
    r = athlete(E.load_player_history(base(tmp_path, games), days=1825))
    assert r["xg_p90"] == 0.5 and r["line_breaking_p90"] == 4 and r["shots_p90"] == 3                 # antes: 0,25 · 2 · 1,5
    assert r["goals_p90"] == 1 and r["tackles_p90"] == 2 and r["minutos"] == 720
    assert r["xg_p90w"] == 0.5 and r["line_breaking_p90w"] == 4


def test_zero_que_a_fonte_omite_continua_sendo_zero(tmp_path):
    """O 1º atleta não finalizou em 3 dos 4 jogos, e a FotMob não escreveu nada para ele: os 4 contam."""
    games = [("fotmob", "Liga", {**PLAIN, **XG}, {**PLAIN, **XG}, PLAIN)] + [("fotmob", "Liga", PLAIN, {**PLAIN, **XG}, PLAIN)] * 3
    r = athlete(E.load_player_history(base(tmp_path, games), days=1825))
    assert r["xg_p90"] == 0.125 and r["shots_p90"] == 0.75


def test_quem_nunca_fez_tem_zero_e_nao_lacuna(tmp_path):
    games = [("fotmob", "Liga", PLAIN, {**PLAIN, **XG}, PLAIN)] * 4
    r = athlete(E.load_player_history(base(tmp_path, games), days=1825))
    assert r["xg_p90"] == 0 and r["shots_p90"] == 0 and r["xg_p90w"] == 0
    assert pd.isna(r["saves_p90"])                                                                     # de goleiro: não medido na linha


def test_o_resumo_da_espn_nao_dilui_passes_e_desarmes(tmp_path):
    summary = {"totalGoals": 0, "goalAssists": 0, "totalShots": 1}
    games = [("fotmob", "Liga", PLAIN, PLAIN, PLAIN)] * 3 + [("espn", "Liga", summary, summary, summary)] * 3
    r = athlete(E.load_player_history(base(tmp_path, games), days=1825))
    assert r["tackles_p90"] == 2 and r["interceptions_p90"] == 1 and r["goals_p90"] == 0.5


def test_medido_em_poucos_minutos_e_lacuna(tmp_path):
    """1 jogo medido em 5: a taxa de 90 minutos não representa os 450. Com 900 minutos medidos representa, mesmo sendo menos da metade."""
    few = [("fotmob", "Liga", {**PLAIN, **XG}, {**PLAIN, **XG}, PLAIN)] + [("fotmob", "Estadual", PLAIN, PLAIN, PLAIN)] * 4
    r = athlete(E.load_player_history(base(tmp_path, few), days=1825))
    assert pd.isna(r["xg_p90"]) and pd.isna(r["xg_p90w"]) and r["xg"] == 0.5                          # o total continua à vista
    (tmp_path / "b").mkdir()
    many = [("fotmob", "Liga", {**PLAIN, **XG}, {**PLAIN, **XG}, PLAIN)] * 10 + [("fotmob", "Estadual", PLAIN, PLAIN, PLAIN)] * 15
    assert athlete(E.load_player_history(base(tmp_path / "b", many), days=1825))["xg_p90"] == 0.5


def test_goleiro_e_linha_sao_medidos_separados(tmp_path):
    keeper = {**PLAIN, "saves": 3}
    games = [("fotmob", "Liga", PLAIN, PLAIN, keeper)] * 2
    h = E.load_player_history(base(tmp_path, games), days=1825)
    assert athlete(h, 0)["saves_p90"] == 3 and pd.isna(athlete(h, 1)["saves_p90"])


def test_erro_que_virou_gol_e_raro_ausente_na_ficha_detalhada_e_zero(tmp_path):
    games = [("fotmob", "Liga", {**PLAIN, "errors_led_to_goal": 1}, PLAIN, PLAIN)] + [("fotmob", "Liga", PLAIN, PLAIN, PLAIN)] * 3
    h = E.load_player_history(base(tmp_path, games), days=1825)
    assert athlete(h, 1)["errors_p90"] == 0.25 and athlete(h, 2)["errors_p90"] == 0


def test_os_numeros_do_clube_usam_a_mesma_regua(tmp_path):
    """Homônimos recebem os números pelos jogos do próprio clube (`club_player_stats`): a régua tem de ser a mesma do mercado."""
    games = [("fotmob", "Liga", {**PLAIN, **XG}, {**PLAIN, **XG}, PLAIN)] * 4 + [("fotmob", "Estadual", PLAIN, PLAIN, PLAIN)] * 4
    t = E.club_player_stats(base(tmp_path, games), ["AZ"]).set_index("nome_jogos").loc[squad("Alkmaar")[1]]
    assert t["xg_p90"] == 0.5 and t["shots_p90"] == 3 and t["goals_p90"] == 1 and pd.isna(t["saves_p90"])


def test_a_regra_do_que_foi_medido_e_uma_so():
    """Rankings e Scout usam a mesma função; duas cópias voltariam a divergir."""
    from pathlib import Path

    root = Path(__file__).resolve().parents[1] / "src/scout"
    assert all("measured(" in (root / f).read_text(encoding="utf-8") for f in ("engine.py", "evaluation.py"))
