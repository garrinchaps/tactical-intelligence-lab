"""
xG estimado do laboratório (para fontes sem xG, como o Wyscout aberto).

Regressão logística com distância ao centro do gol, ângulo de visão do gol e
cabeceio, ajustada em finalizações do StatsBomb Open Data (coordenadas 120 x 80).
AUC ≈ 0,79 na amostra de ajuste (xG oficial do StatsBomb: ≈ 0,83). Pênaltis = 0,76.
Sempre rotular como "xG estimado (modelo do laboratório)".
"""

from __future__ import annotations

import math
import re
from typing import Any, Dict, Optional, Sequence, Tuple

import pandas as pd

NOTE = "xG estimado (modelo do laboratório): a fonte não publicou o xG de nenhum chute deste jogo. Conta pela distância, pelo ângulo e pelo cabeceio."

COEF_DISTANCE = -0.1530
COEF_ANGLE = 0.8277
COEF_HEADER = -1.4277
INTERCEPT = 0.2572
PENALTY_XG = 0.76


def estimate_xg(x: float, y: float, is_header: bool = False, is_penalty: bool = False) -> float:
    if is_penalty:
        return PENALTY_XG
    if x is None or y is None or (isinstance(x, float) and math.isnan(x)):
        return 0.0
    dx = max(120.0 - float(x), 0.1)
    dist = math.hypot(dx, 40.0 - float(y))
    angle = abs(math.atan2(44.0 - float(y), dx) - math.atan2(36.0 - float(y), dx))
    z = INTERCEPT + COEF_DISTANCE * dist + COEF_ANGLE * angle + COEF_HEADER * (1 if is_header else 0)
    return round(1.0 / (1.0 + math.exp(-z)), 4)


def fill_unmeasured(events: Optional[pd.DataFrame]) -> Optional[pd.DataFrame]:
    """Rodada 34 — lances em que a fonte não deu o xG de NENHUM chute recebem o estimado: somar o vazio dizia "marcou 3 com xG 0". Quem recebe outro
    quadro de volta avisa com `NOTE`; com algum chute medido, devolve o mesmo quadro."""
    if events is None or events.empty or not {"type_name", "x", "y"} <= set(events.columns):
        return events
    shot = events["type_name"].eq("Shot") & events["x"].notna()
    if not shot.any() or ("shot_statsbomb_xg" in events and pd.to_numeric(events.loc[shot, "shot_statsbomb_xg"], errors="coerce").notna().any()):
        return events
    text = lambda c: events.loc[shot, c].astype(str) if c in events else pd.Series("", index=events.index[shot])
    xg = [estimate_xg(x, y, is_header=b == "Head", is_penalty=k == "Penalty")
          for x, y, b, k in zip(events.loc[shot, "x"], events.loc[shot, "y"], text("shot_body_part_name"), text("shot_type_name"))]
    return events.assign(shot_statsbomb_xg=pd.Series(xg, index=events.index[shot], dtype=float).reindex(events.index))


# soma do xG numa consulta por partida: sem chute é zero de verdade; com chute e sem medida fica vazia (e não zero)
SQL_SUM = ("CASE WHEN SUM(e.type_name = 'Shot') = 0 THEN 0 "
           "ELSE SUM(CASE WHEN e.type_name = 'Shot' THEN e.shot_statsbomb_xg END) END")


def fill_sums(conn, games: pd.DataFrame, names: Sequence[str]) -> pd.DataFrame:
    """Rodada 34 — uma linha por partida do atleta com `xg` de `SQL_SUM`: a vazia recebe a soma estimada dos chutes dele, e `xg_estimado` diz quais foram."""
    empty = pd.to_numeric(games["xg"], errors="coerce").isna()
    games = games.assign(xg=pd.to_numeric(games["xg"], errors="coerce"), xg_estimado=empty)
    if empty.any():
        ids = [int(i) for i in games.loc[empty, "match_id"]]
        shots = pd.read_sql_query("SELECT match_id, type_name, x, y, shot_body_part_name, shot_type_name FROM events WHERE type_name = 'Shot' AND period <= 4 "
                                  f"AND match_id IN ({','.join('?' * len(ids))}) AND player_name IN ({','.join('?' * len(names))})", conn, params=ids + list(names))
        games["xg"] = games["xg"].fillna(games["match_id"].map(fill_unmeasured(shots).groupby("match_id")["shot_statsbomb_xg"].sum(min_count=1) if len(shots) else {}))
    return games


def noted(meta: Dict[str, Any], source: str, before: Optional[pd.DataFrame], after: Optional[pd.DataFrame]) -> Tuple[Dict[str, Any], list]:
    """Cadastro e avisos da partida aberta: marca quando o xG é do laboratório (o Wyscout nunca publica xG)."""
    return ({**meta, "xg_estimado": True}, [NOTE]) if after is not before or source == "wyscout" else (meta, [])


def label(text: str, meta: Optional[Dict[str, Any]]) -> str:
    """Resposta que cita xG numa partida de xG estimado termina com o aviso."""
    return f"{text}\n\n_{NOTE}_" if (meta or {}).get("xg_estimado") and re.search(r"\bxG\b", text or "") else text
