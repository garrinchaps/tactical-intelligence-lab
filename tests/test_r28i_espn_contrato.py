"""ESPN-CONTRACT-001: unidades e denominadores da API core da ESPN, conferidos com respostas REAIS (reduzidas)."""
import json
import sqlite3
from pathlib import Path

from src.data_hub.sources import espn_core as CORE

FIX = Path(__file__).parent / "fixtures" / "espn_core"


def _load(name):
    return json.loads((FIX / name).read_text(encoding="utf-8"))


def test_time_acerto_de_passe_em_porcentagem_e_posse_intacta():
    rows = {r["stat_key"]: r for r in CORE.team_stat_rows(_load("time_stats.json"), "Time")}
    assert rows["pass_accuracy_pct"]["value"] == 82.7          # ESPN manda 0,827
    assert not rows["pass_accuracy_pct"]["display_value"].startswith("0.")
    assert rows["possession_pct"]["value"] == 38.9             # ESPN já manda 0–100: não multiplica de novo
    assert rows["passes_total"]["value"] == 330 and rows["passes_accurate"]["value"] == 273


def test_jogador_porcentagem_so_com_denominador():
    d = CORE.player_stat_dict(_load("jogador_stats.json"), is_gk=False)
    assert d["accurate_passes_pct"] == round(100 * 17 / 35, 1)   # 48,6 — conta pelos totais
    assert "duels_won_pct" not in d                             # 0 duelos ≠ 0% de duelos ganhos


def _stats(pairs):
    return {"splits": {"categories": [{"name": "general",
                                        "stats": [{"name": k, "value": v} for k, v in pairs.items()]}]}}


def test_contrato_campos_ausentes_nulos_e_zero():
    assert "accurate_passes_pct" not in CORE.player_stat_dict(_stats({"passPct": 0.0, "totalPasses": 0}), False)
    assert "accurate_passes_pct" not in CORE.player_stat_dict(_stats({"passPct": None}), False)
    d = CORE.player_stat_dict(_stats({"duels": 4, "duelsWon": 3, "duelWinPct": 0.75}), False)
    assert d["duels_won_pct"] == 75.0
    assert CORE.player_stat_dict(_stats({}), False) == {}
    # time sem passPct: deduz pelos totais; sem totais, não inventa
    rows = {r["stat_key"]: r["value"] for r in CORE.team_stat_rows(_stats({"totalPasses": 200, "accuratePasses": 150}), "T")}
    assert rows["pass_accuracy_pct"] == 75.0
    assert "pass_accuracy_pct" not in {r["stat_key"] for r in CORE.team_stat_rows(_stats({"saves": 2}), "T")}


def _db():
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE matches (match_id INTEGER, data_source TEXT)")
    conn.execute("CREATE TABLE match_team_stats (match_id, team_name, stat_key, stat_label, value, display_value)")
    conn.execute("CREATE TABLE match_player_stats (match_id, team_name, player_name, position, minutes, rating, stats_json)")
    conn.executemany("INSERT INTO matches VALUES (?,?)", [(1, "espn"), (2, "fotmob")])
    conn.executemany("INSERT INTO match_team_stats VALUES (?,?,?,?,?,?)", [
        (1, "A", "pass_accuracy_pct", "Acerto", 82.7, "0.827"),
        (1, "B", "pass_accuracy_pct", "Acerto", 0.9, "0.9"),            # fração provada pelos totais (270/300)
        (1, "B", "passes_total", "Passes", 300, "300"), (1, "B", "passes_accurate", "Certos", 270, "270"),
        (1, "D", "pass_accuracy_pct", "Acerto", 0.8, "0.8"),            # % baixa LEGÍTIMA: 4 de 500 = 0,8%
        (1, "D", "passes_total", "Passes", 500, "500"), (1, "D", "passes_accurate", "Certos", 4, "4"),
        (1, "E", "pass_accuracy_pct", "Acerto", 0.7, "0.7"),            # sem totais: sem prova, não mexe
        (2, "C", "pass_accuracy_pct", "Acerto", 0.5, "0.5")])          # outra fonte: não toca
    conn.executemany("INSERT INTO match_player_stats VALUES (?,?,?,?,?,?,?)", [
        (1, "A", "Zé", "", 90, None, json.dumps({"duel_won": 0, "duel_lost": 0, "duels_won_pct": 0.0})),
        (1, "A", "Lu", "", 90, None, json.dumps({"duel_won": 2, "duel_lost": 2, "duels_won_pct": 50.0})),
        (1, "A", "Bi", "", 90, None, json.dumps({"accurate_passes_total": 0, "accurate_passes_pct": 0.0}))])
    return conn


def test_reparo_automatico_idempotente():
    conn = _db()
    first = CORE.repair_units(conn)
    assert first["times"] == 2 and first["jogadores"] == 2 and first["sem_prova"] == 2
    t = {r[0]: (r[1], r[2]) for r in conn.execute(
        "SELECT team_name, value, display_value FROM match_team_stats WHERE stat_key = 'pass_accuracy_pct'")}
    assert t["A"] == (82.7, "82.7") and t["B"] == (90.0, "90") and t["C"][0] == 0.5
    assert t["D"] == (0.8, "0.8")                                   # r28j: porcentagem baixa legítima intacta
    assert t["E"] == (0.7, "0.7")                                   # r28j: sem totais, nada é multiplicado
    p = {r[0]: json.loads(r[1]) for r in conn.execute("SELECT player_name, stats_json FROM match_player_stats")}
    assert "duels_won_pct" not in p["Zé"] and p["Lu"]["duels_won_pct"] == 50.0
    assert "accurate_passes_pct" not in p["Bi"]
    again = CORE.repair_units(conn)
    assert again["times"] == 0 and again["jogadores"] == 0


def test_reparo_roda_uma_vez_no_processo_de_fundo(tmp_path):
    from src.data_hub import worker

    class DB:
        def __init__(self):
            self.conn = _db()

        def connect(self):
            conn = self.conn

            class Ctx:
                def __enter__(self_):
                    return conn

                def __exit__(self_, *a):
                    return False
            return Ctx()

    db = DB()
    path = tmp_path / "reparos.json"
    out = worker.run_repairs(db, path)
    assert out["espn_unidades_r28i"]["jogadores"] == 2
    assert worker.run_repairs(db, path) == {}                      # já feito: não repete


def test_cobertura_por_competicao_e_temporada(tmp_path):
    from src.data_hub.db import DataHubDB
    from src.data_hub.sources.espn import core_coverage

    db = DataHubDB(tmp_path / "t.db")
    with db.connect() as conn:
        info = list(conn.execute("PRAGMA table_info(matches)"))
        cols = [r[1] for r in info]
        notnull = {r[1]: (0 if "INT" in str(r[2]).upper() or "REAL" in str(r[2]).upper() else "x") for r in info if r[3]}
        for mid, lvl in ((500_000_001, "EVENTS"), (500_000_002, "BOXSCORE")):
            vals = {c: None for c in cols}
            vals.update(match_id=mid, competition_name="Brasileirão", match_date="2026-11-01", data_source="espn",
                        data_level=lvl, home_score=1, away_score=0, extra_json=json.dumps({"espn_league": "bra.1"}))
            for c, v in notnull.items():
                if vals[c] is None:
                    vals[c] = v
            conn.execute(f"INSERT INTO matches ({','.join(vals)}) VALUES ({','.join('?' * len(vals))})", list(vals.values()))
        conn.execute("INSERT INTO match_team_stats VALUES (500000001,'A','xg','xG',1.2,'1.2')")
        conn.commit()
    cov = core_coverage(db, since_year=2026)
    r = cov.iloc[0]
    assert r["liga"] == "bra.1" and r["jogos"] == 2 and r["com_estatisticas"] == 1 and r["com_lances"] == 1
    assert r["tentados_core"] == 0
