"""Rodada 28p (Mesa #33): o robô do site registra frescor e cobertura por fonte e competição em todo estado final."""
import json
import sqlite3

from src.tools import site_atualizar as SA


def _db(tmp_path):
    p = tmp_path / "b.db"
    c = sqlite3.connect(p)
    c.executescript("""
    CREATE TABLE matches (match_id INTEGER PRIMARY KEY, competition_name TEXT, match_date TEXT, home_score INTEGER,
                          data_source TEXT, data_level TEXT);
    CREATE TABLE match_team_stats (match_id INTEGER, team_name TEXT, stat_key TEXT, value REAL);
    CREATE TABLE match_player_stats (match_id INTEGER, player_name TEXT);
    INSERT INTO matches VALUES (1,'Brasileirão Série A','2026-12-10',2,'espn','EVENTS');
    INSERT INTO matches VALUES (2,'Brasileirão Série A','2026-12-12',0,'espn','BOXSCORE');
    INSERT INTO matches VALUES (3,'Brasileirão Série A','2026-12-14',1,'espn','RESULT');
    INSERT INTO matches VALUES (4,'Premier League','2025-01-01',1,'fdcouk','RESULT');
    INSERT INTO matches VALUES (5,'Premier League','2026-12-20',NULL,'espn','RESULT');
    INSERT INTO match_team_stats VALUES (1,'A','possession',55),(2,'A','possession',40);
    INSERT INTO match_player_stats VALUES (1,'x');
    """)
    c.commit(); c.close()
    return p


def test_coverage_manifest_counts_window_and_sources(tmp_path):
    m = SA.coverage_manifest(_db(tmp_path), days=30, today="2026-12-15")
    assert "erro" not in m
    comps = {r["competicao"]: r for r in m["por_competicao"]}
    br = comps["Brasileirão Série A"]
    assert (br["jogos_janela"], br["com_estatisticas"], br["com_numeros_por_jogador"], br["com_lances"]) == (3, 2, 1, 1)
    assert br["cobertura_estatisticas"] == 67 and br["ultima"] == "2026-12-14"
    assert "Premier League" not in comps              # nada na janela (jogo futuro sem placar não conta)
    fontes = {r["fonte"]: r for r in m["por_fonte"]}
    assert fontes["espn"]["partidas"] == 3 and fontes["fdcouk"]["ultima"] == "2025-01-01"


def test_manifest_goes_to_summary_and_json(tmp_path, monkeypatch):
    summ = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summ))
    m = SA.coverage_manifest(_db(tmp_path), today="2026-12-15")
    m["etapas"] = [{"etapa": "ESPN: resultados", "estado": "ok"}, {"etapa": "ESPN: Opta", "estado": "falhou"}]
    code = SA.report_state(SA.NO_NEW_DATA, "teste", tmp_path / "out", m)
    assert code == 0
    md = summ.read_text(encoding="utf-8")
    assert "Frescor e cobertura" in md and "Brasileirão Série A" in md and "| ESPN: Opta | falhou |" in md
    js = json.loads((tmp_path / "out" / "site_estado.json").read_text(encoding="utf-8"))
    assert js["estado"] == "NO_NEW_DATA" and js["manifesto"]["por_competicao"][0]["jogos_janela"] == 3


def test_manifest_never_breaks_on_bad_db(tmp_path):
    bad = tmp_path / "nada.db"
    bad.write_bytes(b"isto nao e sqlite")
    m = SA.coverage_manifest(bad)
    assert "erro" in m and "indisponível" in SA.manifest_markdown(m)
