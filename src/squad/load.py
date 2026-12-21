"""
Rodada 28t — CARGA E RECUPERAÇÃO (fadiga) para o próximo jogo. Camada SEPARADA: não mexe na qualidade, no potencial
nem na fase do Scout; só contextualiza a prontidão.

O que mede (só o que as fontes têm: minutos por jogo e datas — nada de GPS, distância ou sprints):
  * minutos nos 7 e nos 14 dias antes do próximo jogo (jogos do time com minutos por jogador);
  * jogos nos últimos 7 dias e dias de descanso desde o último jogo;
  * sequência: quantos jogos seguidos com 75+ minutos.

Regras (premissas declaradas, ajustáveis; não são diagnóstico médico):
  * ALTA: 240+ min em 7 dias, OU 2+ jogos em 7 dias com menos de 3 dias de descanso, OU 4+ jogos seguidos com 75+ min
    e menos de 4 dias de descanso;
  * MÉDIA: 160+ min em 7 dias, OU descanso de 2 dias depois de 75+ min;
  * NORMAL: o resto. Sem minutos por jogador na fonte → "sem dado de minutos" (nunca zero).
Posição muda o peso da leitura (laterais, meias e pontas correm mais que zagueiros e goleiros), mas não a regra: o
texto cita a posição. Goleiro quase nunca tem carga alta pelos minutos — dito explicitamente.
"""

from __future__ import annotations

from typing import Any, Dict, Optional, Sequence

import pandas as pd

HIGH_7D, MED_7D = 240, 160
RUNNERS = {"LB", "RB", "LWB", "RWB", "LM", "RM", "LW", "RW", "CM", "DM", "AM"}


def player_load(games: pd.DataFrame, ref_day: Any, role: str = "") -> Dict[str, Any]:
    """`games`: jogos do jogador com colunas `data` e `minutos` (NaN = fonte sem minutos). `ref_day` = dia do próximo
    jogo (ou hoje). Devolve nível, números e o porquê."""
    ref = pd.Timestamp(pd.to_datetime(ref_day, errors="coerce")).normalize()
    if games is None or games.empty or pd.isna(ref):
        return {"nivel": "sem dado", "porque": "sem jogos recentes na base"}
    g = games.assign(_d=pd.to_datetime(games["data"], errors="coerce").dt.tz_localize(None).dt.normalize())
    g = g[g["_d"] < ref].sort_values("_d", ascending=False)
    if g.empty:
        return {"nivel": "sem dado", "porque": "sem jogos antes da data de referência"}
    mins = pd.to_numeric(g["minutos"], errors="coerce")
    last14 = g[g["_d"] >= ref - pd.Timedelta(days=14)]
    if len(last14) and mins.loc[last14.index].isna().all():
        return {"nivel": "sem dado de minutos", "jogos_14d": int(len(last14)),
                "porque": f"{len(last14)} jogo(s) em 14 dias, mas a fonte não traz os minutos dele"}
    w7 = g["_d"] >= ref - pd.Timedelta(days=7)
    m7, m14 = float(mins[w7].fillna(0).sum()), float(mins[g["_d"] >= ref - pd.Timedelta(days=14)].fillna(0).sum())
    j7 = int((w7 & (mins.fillna(0) > 0)).sum())
    rest = int((ref - g["_d"].iloc[0]).days)
    last_min = float(mins.iloc[0]) if pd.notna(mins.iloc[0]) else None
    streak = 0
    for v in mins:
        if pd.notna(v) and v >= 75:
            streak += 1
        else:
            break
    why = [f"{m7:.0f} min em 7 dias ({j7} jogo(s))", f"{m14:.0f} min em 14 dias", f"{rest} dia(s) de descanso"]
    gaps = int(mins[g["_d"] >= ref - pd.Timedelta(days=14)].isna().sum())
    if gaps:                                 # r28u: fonte parcial não vira descanso — é dito
        why.append(f"{gaps} jogo(s) em 14 dias sem minutos na fonte (contados como 0: a carga pode ser maior)")
    if streak >= 2:
        why.append(f"{streak} jogos seguidos com 75+ min")
    if m7 >= HIGH_7D or (j7 >= 2 and rest < 3) or (streak >= 4 and rest < 4):
        lvl = "alta"
    elif m7 >= MED_7D or (rest <= 2 and (last_min or 0) >= 75):
        lvl = "média"
    else:
        lvl = "normal"
    note = ""
    if str(role).upper() == "GK":
        note = "goleiro: minutos pesam pouco na recuperação"
    elif str(role).upper() in RUNNERS and lvl != "normal":
        note = "posição de muita corrida: a carga pesa mais"
    return {"nivel": lvl, "min_7d": round(m7), "min_14d": round(m14), "jogos_7d": j7, "descanso_dias": rest,
            "sequencia_75": streak, "jogos_sem_minutos": gaps, "porque": " · ".join(why) + (f" ({note})" if note else ""),
            "premissa": "regra de minutos e descanso (não mede distância, sprints nem lesão)"}


def team_loads(db, team_names: Sequence[str], ref_day: Any, roles: Optional[Dict[str, str]] = None,
               canon: Optional[Dict[str, str]] = None, days: int = 21) -> Dict[str, Dict[str, Any]]:
    """Carga de cada jogador do time pelos jogos dos últimos `days` dias antes de `ref_day`."""
    ref = pd.to_datetime(ref_day, errors="coerce")
    if pd.isna(ref) or not team_names:
        return {}
    ph = ",".join("?" * len(team_names))
    start = (ref - pd.Timedelta(days=days)).strftime("%Y-%m-%d")
    try:
        with db.connect() as conn:
            d = pd.read_sql_query(
                f"SELECT m.match_date AS data, p.player_name AS jogador, p.minutes AS minutos FROM match_player_stats p "
                f"JOIN matches m ON m.match_id = p.match_id WHERE p.team_name IN ({ph}) AND m.match_date >= ? "
                f"AND m.match_date < ?", conn, params=list(team_names) + [start, ref.strftime("%Y-%m-%d")])
    except Exception:
        return {}
    if d.empty:
        return {}
    if canon:
        d["jogador"] = d["jogador"].map(lambda x: canon.get(x, x))
    # mesmo jogo de duas fontes: fica a linha com mais minutos
    d["_day"] = pd.to_datetime(d["data"], errors="coerce").dt.normalize()
    d = d.sort_values("minutos", ascending=False, na_position="last").drop_duplicates(["jogador", "_day"])
    return {p: player_load(grp, ref, (roles or {}).get(p, "")) for p, grp in d.groupby("jogador")}


LEVEL_ORDER = {"alta": 0, "média": 1, "normal": 2, "sem dado de minutos": 3, "sem dado": 4}
LEVEL_ICON = {"alta": "🔴", "média": "🟠", "normal": "🟢", "sem dado de minutos": "⚪", "sem dado": "⚪"}
LIMITS = ("Prontidão pelos MINUTOS e dias de descanso nos jogos da base. Não mede distância, sprints, GPS, sono, "
          "esforço percebido nem lesão — não é diagnóstico médico nem previsão de lesão, e não mexe na nota, na chance "
          "de começar nem nas probabilidades do jogo.")


def load_rows(players: pd.DataFrame, only: Optional[Sequence[str]] = None) -> pd.DataFrame:
    """Rodada 28u (TIL-FUT-049/SQUAD-062): tabela de prontidão para a tela — carga, ícone e porquê de cada atleta,
    da mais alta para a sem dado. `only`: limita aos nomes (ex.: o XI provável)."""
    if players is None or players.empty or "carga" not in players:
        return pd.DataFrame(columns=["Jogador", "Carga", "Por quê"])
    d = players if only is None else players[players["nome"].isin(list(only))]
    d = d.assign(_o=d["carga"].map(lambda x: LEVEL_ORDER.get(str(x), 5))).sort_values(["_o", "nome"])
    return pd.DataFrame({"Jogador": d["nome"].values,
                         "Carga": [f"{LEVEL_ICON.get(str(c), '⚪')} {c}" for c in d["carga"]],
                         "Por quê": d.get("carga_porque", pd.Series([""] * len(d))).fillna("").values})
