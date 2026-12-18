"""Regressao da agregacao em bloco do Scout sem alterar denominadores por fonte."""

import numpy as np
import pandas as pd

from src.scout.evaluation import METRICS, aggregate


def _row(source: str, match_id: int, day: str, rating: float) -> dict:
    row = {metric: np.nan for metric in METRICS}
    row.update({
        "core": "jogador-teste",
        "comp": "Liga de Teste",
        "season": "2026",
        "team_name": "Time A",
        "player_name": "Jogador Teste",
        "match_id": match_id,
        "minutes": 90.0,
        "rating": rating,
        "team_poss": 55.0,
        "starter": 1.0,
        "day": day,
        "role": "ST",
        "opponent": "Time B",
        "home_team_name": "Time A",
        "away_team_name": "Time B",
        "home_score": 1,
        "away_score": 0,
        "src": source,
        "home": True,          # o preparo dos jogos calcula mando e resultado antes de agregar
        "result": "V",
    })
    return row


def test_aggregate_preserva_cobertura_especifica_por_fonte():
    fotmob = _row("fotmob", 1, "2026-12-01", 7.0)
    fotmob.update({"goals": 1.0, "assists": 0.0, "xg": 0.4, "xa": 0.1,
                   "pass": 80.0, "pass_t": 100.0})

    # ESPN mede rating e producao ofensiva neste exemplo, mas nao publica passes.
    espn = _row("espn", 2, "2026-12-08", 7.2)
    espn.update({"goals": 0.0, "assists": 0.0, "xg": 0.05, "xa": 0.02})

    result = aggregate(pd.DataFrame([fotmob, espn]), strength={})

    assert len(result) == 1
    player = result.iloc[0]
    assert player["pass_tot"] == 80.0
    assert player["pass_min_cob"] == 90.0  # nao inclui os 90 min da fonte sem cobertura de passes
    assert player["pass_p90"] == 80.0
    assert player["pass_pct"] == 80.0
    assert player["goals_tot"] == 1.0
    assert player["goals_min_cob"] == 180.0
