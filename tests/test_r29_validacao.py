"""Rodada 29 — backtest fora da amostra (src/validation/backtest.py) numa base SINTÉTICA em SQLite temporário."""

import json
from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest

from src.validation import backtest as B

SYL = ["ba", "ke", "mi", "do", "ru", "lo", "ze", "ta", "ni", "po", "fe", "gu"]
TEAMS = [f"Clube {n}" for n in ("Aurora", "Boreal", "Cerrado", "Duna", "Estrela", "Floresta")]
CUT = "2024-07-01"


def _name(i: int) -> str:
    return f"Atleta {SYL[i % 12].title()}{SYL[(i // 12) % 12]} {SYL[(i * 7) % 12].title()}{SYL[(i * 5 + 3) % 12]}"


def _make_db(tmp_path, n_players=60, start=date(2023, 1, 2), weeks=156, seed=3, moves=None, ghost=False,
             name="b.db"):
    """6 times × 10 atletas, 3 jogos por semana. Habilidade persistente → nota e produção antecipáveis.
    `moves`: {indice: (data, novo_time)}; `ghost`: um atleta que para de jogar depois da transferência."""
    from src.data_hub.db import DataHubDB

    rng = np.random.default_rng(seed)
    skill = rng.normal(0, 1, n_players)
    team_of = {i: TEAMS[i % 6] for i in range(n_players)}
    moves = moves or {}
    db = DataHubDB(db_path=tmp_path / name, schema_path="database/schema.sql")
    mid = 1
    with db.connect() as conn:
        for w in range(weeks):
            day = (start + timedelta(days=7 * w)).isoformat()
            for (h, a) in ((0, 1), (2, 3), (4, 5)) if w % 2 == 0 else ((1, 2), (3, 4), (5, 0)):
                conn.execute("INSERT INTO matches (match_id, match_date, competition_name, season_name, home_team_name,"
                             " away_team_name, home_score, away_score, data_level, data_source) VALUES (?,?,?,?,?,?,?,?,?,?)",
                             (mid, day, "Liga Sintética", day[:4], TEAMS[h], TEAMS[a], int(rng.integers(0, 3)),
                              int(rng.integers(0, 3)), "BOXSCORE", "fotmob"))
                for i in range(n_players):
                    team = team_of[i]
                    if i in moves and day >= moves[i][0]:
                        team = moves[i][1]
                        if ghost and i == max(moves):
                            continue                                  # transferido que nunca joga no clube novo
                    if team not in (TEAMS[h], TEAMS[a]):
                        continue
                    s = skill[i]
                    lam = np.exp(-0.7 + 0.45 * s)
                    stats = {"totalGoals": float(rng.poisson(lam * .4)), "xg": float(lam * .4 + rng.normal(0, .05)),
                             "totalShots": float(rng.poisson(lam * 2)), "shotsOnTarget": float(rng.poisson(lam)),
                             "touches_opp_box": float(rng.poisson(lam * 3)), "xa": float(lam * .2),
                             "chances_created": float(rng.poisson(lam)), "goalAssists": float(rng.poisson(lam * .2))}
                    conn.execute("INSERT INTO match_player_stats (match_id, team_name, player_name, position, minutes, "
                                 "rating, stats_json) VALUES (?,?,?,?,?,?,?)",
                                 (mid, team, _name(i), "ST", 90, float(6.8 + 0.45 * s + rng.normal(0, .35)),
                                  json.dumps(stats)))
                mid += 1
    return db, skill


def test_estado_no_corte_nao_muda_com_dados_do_futuro(tmp_path):
    db, _ = _make_db(tmp_path)
    g, m = B.load_games(db, "2023-01-01")
    s1 = B.state_at(g, m, CUT).set_index("core").sort_index()
    # mexe pesado no FUTURO: notas absurdas, gols e um jogador novo
    with db.connect() as conn:
        conn.execute("UPDATE match_player_stats SET rating = 1.0, stats_json = '{\"totalGoals\": 9}' WHERE match_id IN "
                     "(SELECT match_id FROM matches WHERE match_date >= ?)", (CUT,))
        conn.execute("INSERT INTO matches (match_id, match_date, competition_name, season_name, home_team_name, "
                     "away_team_name, home_score, away_score, data_level, data_source) VALUES "
                     "(99999, ?, 'Liga Sintética', '2024', ?, ?, 9, 0, 'BOXSCORE', 'fotmob')", (CUT, TEAMS[0], TEAMS[1]))
    g2, m2 = B.load_games(db, "2023-01-01")
    s2 = B.state_at(g2, m2, CUT).set_index("core").sort_index()
    pd.testing.assert_frame_equal(s1, s2)
    # o caminho pela consulta com `until` (exclusivo) também nunca lê o corte nem depois
    g3, m3 = B.load_games(db, "2023-01-01", until=CUT)
    assert g3["day"].max() < CUT and m3["day"].max() < CUT
    s3 = B.state_at(g3, m3, CUT).set_index("core").sort_index()
    pd.testing.assert_frame_equal(s1, s3)


def test_bootstrap_deterministico_com_semente():
    rng = np.random.default_rng(0)
    x = rng.normal(size=200)
    y = x + rng.normal(size=200)
    a = B.rank_metrics(x, y, n_boot=200, seed=7)
    b = B.rank_metrics(x, y, n_boot=200, seed=7)
    c = B.rank_metrics(x, y, n_boot=200, seed=8)
    assert a == b
    assert a["spearman_ic95"] != c["spearman_ic95"]
    assert a["status"].startswith("antecipa") and a["n"] == 200


def test_bootstrap_reamostra_jogadores_nao_linhas():
    # o mesmo jogador repetido em vários cortes conta como UM cluster
    idx = B._boot_indices(np.array(["a", "a", "b", "b", "c"]), n_boot=5, seed=1)
    for i in idx:
        assert len(i) in (3, 4, 5, 6)                    # cada cluster sorteado traz as suas 1–2 linhas juntas
        rows = set(i.tolist())
        assert not ({0, 1} & rows) or {0, 1} <= rows      # linhas do jogador "a" entram sempre juntas


def test_amostra_pequena_e_inconclusiva(tmp_path):
    m = B.rank_metrics(list(range(10)), list(range(10)), n_boot=100)
    assert m["n"] == 10 and m["status"].startswith("inconclusivo") and m["spearman_ic95"] is None
    db, _ = _make_db(tmp_path, n_players=12, name="p.db")
    rep = B.run(db, [CUT], B.config(), n_boot=50, use_lake=False)
    assert rep["geral"]["nota"]["modelo"]["n"] < B.MIN_N
    assert rep["status"].startswith("inconclusivo")


def test_backtest_com_baselines_e_sinal_real(tmp_path):
    db, skill = _make_db(tmp_path)
    names = pd.DataFrame({"transfermarkt_id": range(60), "nome": [_name(i) for i in range(60)]})
    vals = pd.DataFrame({"transfermarkt_id": list(range(60)) * 2,
                         "data": ["2024-01-01"] * 60 + ["2025-01-01"] * 60,          # o de 2025 é FUTURO no corte
                         "valor_mercado_eur": [1e6 * np.exp(s) for s in skill] + [1.0] * 60})
    rep = B.run(db, [CUT], B.config(), n_boot=100, valuations=vals, names=names, transfers=pd.DataFrame(),
                use_lake=False)
    g = rep["geral"]
    assert g["n_linhas"] == 60
    for t in ("nota", "producao"):
        for p in ("modelo", "minutos", "nota_anterior", "valor"):
            assert g[t][p]["n"] > 0, (t, p)
        assert "modelo_menos_baseline" in g[t]["valor"]
    assert g["nota"]["modelo"]["status"].startswith("antecipa")
    # baseline de valor usa só o valor ANTES do corte (o de 2025 = 1 €, se vazasse a correlação sumiria)
    assert g["nota"]["valor"]["spearman"] > 0.5
    # minutos iguais para todos → baseline de minutos sem variação = sem correlação calculável
    assert g["nota"]["minutos"]["spearman"] is None or abs(g["nota"]["minutos"]["spearman"]) < 0.5
    assert rep["por_temporada"][0]["corte"] == CUT and rep["por_competicao"][0]["comp"] == "Liga Sintética"
    assert B.calibration_bins([1, 2, 3], [1, 2, 3]) == []                                   # pouca amostra: sem faixas
    out = B.save(rep, tmp_path / "validacao.json")
    assert json.loads(out.read_text(encoding="utf-8"))["cortes"] == [CUT]
    md = B.summary_md(rep)
    assert "Validação fora da amostra" in md and "Atleta" not in md                         # nenhum nome no resumo


def test_contratacoes_incluem_quem_nao_jogou_no_clube_novo(tmp_path):
    moves = {0: ("2024-07-01", TEAMS[3]), 6: ("2024-07-01", TEAMS[4]), 13: ("2024-07-01", TEAMS[0])}
    db, _ = _make_db(tmp_path, moves=moves, ghost=True, name="t.db")
    trf = pd.DataFrame({"nome": [_name(0), _name(6), _name(13)], "data": ["2024-07-01"] * 3,
                        "de_clube": [TEAMS[0], TEAMS[0], TEAMS[1]], "para_clube": [TEAMS[3], TEAMS[4], TEAMS[0]]})
    g, m = B.load_games(db, "2023-01-01")
    res = B.transfers_backtest(g, m, B.config(), transfers=trf, n_boot=50)
    assert res["fonte"].startswith("Transfermarkt") and res["n"] == 3
    assert res["resultado"]["sem_minutos_para_nota_no_clube_novo"] >= 1          # o "fantasma" (0 min) está na conta
    assert res["resultado"]["pct_viraram_jogador_900min"] < 100
    assert res["status"].startswith("inconclusivo")                              # 3 transferências: amostra pequena
    # sem tabela do Transfermarkt: detecta pelos jogos (só quem entrou em campo no clube novo)
    from src.data_lake.ids import player_core

    det = B.detect_transfers(g)
    assert set(det["core"]) == {player_core(_name(i)) for i in (0, 6)}


def test_drift_entre_distribuicoes():
    rng = np.random.default_rng(1)
    a = rng.normal(60, 8, 2000)
    assert B.distribution_drift(a, rng.normal(60, 8, 2000))["status"].startswith("estável")
    assert B.distribution_drift(a, rng.normal(70, 8, 2000))["status"].startswith("mudança forte")
    assert B.distribution_drift(a[:10], a[:10])["status"].startswith("inconclusivo")


def test_player_games_until_e_exclusivo(tmp_path):
    from src.scout import evaluation as EV

    db, _ = _make_db(tmp_path, n_players=12, weeks=10, name="u.db")
    g = EV.player_games(db, since="2023-01-01", until="2023-01-16")
    assert set(g["day"]) == {"2023-01-02", "2023-01-09"}                         # 16/01 (o corte) não entra
