"""Rodada 34 · L2 — abas do Understat só aparecem quando há dado guardado para aquele jogador/clube.

O Understat está fora do ar desde 16/11/2026 (conferido de novo em 24/12/2026: a página diz "We will come back soon").
Os números baixados ANTES disso continuam no lake (`us_jogadores`, `us_partidas`) e nada é apagado: quando existem
para o jogador ou o clube, a aba aparece com o aviso de que são dados guardados; quando não existem, a aba some (antes
abria sempre vazia, "Sem dados do Understat").

Alternativa legítima já na base para xG da temporada: ESPN (dados Opta, rodada 28h) — usada na página do jogo e no
Scout; ainda não alimenta esta aba (fica registrado como pendência, não como feito)."""

from __future__ import annotations

from typing import Callable, Iterable, Optional

import pandas as pd

OFFLINE_SINCE = "16/11/2026"
NOTE = (f"Fonte: Understat — fora do ar desde {OFFLINE_SINCE}. Estes são os números guardados antes disso; "
        "não há atualização até a fonte voltar.")


def _lake():
    try:
        from src.data_lake.lake import Lake

        return Lake(sqlite_path=None)
    except Exception:                                   # noqa: BLE001 — sem lake = sem aba
        return None


def _read(table: str, lake=None) -> pd.DataFrame:
    lake = lake if lake is not None else _lake()
    try:
        if lake is None or not lake.exists(table):
            return pd.DataFrame()
        return lake.read(table)
    except Exception:                                   # noqa: BLE001
        return pd.DataFrame()


def player_rows(source_names: Iterable[str], club: str, expected_age=None,
                resolver: Optional[Callable] = None, frame: Optional[pd.DataFrame] = None) -> pd.DataFrame:
    """Linhas do Understat do jogador NESTE clube (mesma resolução de identidade de antes). Vazio = esconder a aba."""
    us = frame if frame is not None else _read("us_jogadores")
    if us is None or us.empty or resolver is None:
        return pd.DataFrame()
    try:
        return resolver(us, source_names, club, expected_age=expected_age)
    except Exception:                                   # noqa: BLE001
        return pd.DataFrame()


def club_matches(us_names: Iterable[str], frame: Optional[pd.DataFrame] = None, lake=None) -> pd.DataFrame:
    """Partidas do Understat do clube. Vazio = esconder a aba."""
    names = [n for n in (us_names or []) if n]
    if not names:
        return pd.DataFrame()
    u = frame if frame is not None else _read("us_partidas", lake)
    if u is None or u.empty or not {"mandante", "visitante"} <= set(u.columns):
        return pd.DataFrame()
    return u[u["mandante"].isin(names) | u["visitante"].isin(names)].copy()


def tabs_with_optional(labels: list, optional_label: str, show: bool) -> list:
    """Lista de rótulos sem a aba opcional quando `show` é falso (a ordem das outras não muda)."""
    return [lab for lab in labels if show or lab != optional_label]


def club_xg_base(db, names: Iterable[str]) -> pd.DataFrame:
    """Rodada 34: xG por jogo do clube pelas fontes que AINDA funcionam (ESPN/Opta, FotMob guardada, OpenPlay):
    `match_team_stats.stat_key = 'xg'` dos dois times da partida. Só jogos com o xG dos DOIS lados (sem xG = fora,
    nunca zero); a mesma partida de duas fontes conta uma vez (data + adversário). Mesmo gênero/categoria do time."""
    names = [n for n in (names or []) if n]
    cols = ["data", "temporada", "adversario", "xg_pro", "xg_contra", "fonte"]
    if db is None or not names:
        return pd.DataFrame(columns=cols)
    from src.data_hub.gender import comp_sql

    ph = ",".join("?" * len(names))
    sql = (f"SELECT m.match_date AS data, m.season_name AS temporada, m.home_team_name AS mandante, "
           f"m.away_team_name AS visitante, m.data_source AS fonte, "
           f"(SELECT s.value FROM match_team_stats s WHERE s.match_id = m.match_id AND s.team_name = m.home_team_name "
           f"AND s.stat_key = 'xg') AS xg_m, "
           f"(SELECT s.value FROM match_team_stats s WHERE s.match_id = m.match_id AND s.team_name = m.away_team_name "
           f"AND s.stat_key = 'xg') AS xg_v "
           f"FROM matches m WHERE (m.home_team_name IN ({ph}) OR m.away_team_name IN ({ph})){comp_sql(names, 'm')} "
           f"ORDER BY m.match_date")
    try:
        with db.connect() as conn:
            df = pd.read_sql_query(sql, conn, params=list(names) + list(names))
    except Exception:                                      # noqa: BLE001 — aba opcional: sem dado = escondida
        return pd.DataFrame(columns=cols)
    df = df.dropna(subset=["xg_m", "xg_v"])
    if df.empty:
        return pd.DataFrame(columns=cols)
    home = df["mandante"].isin(names)
    out = pd.DataFrame({"data": df["data"].astype(str).str[:10], "temporada": df["temporada"].astype(str),
                        "adversario": df["visitante"].where(home, df["mandante"]),
                        "xg_pro": pd.to_numeric(df["xg_m"].where(home, df["xg_v"]), errors="coerce"),
                        "xg_contra": pd.to_numeric(df["xg_v"].where(home, df["xg_m"]), errors="coerce"),
                        "fonte": df["fonte"].astype(str)})
    from src.data_lake.ids import team_core

    # mesma partida em duas fontes = mesmo adversário com até 1 dia de diferença (fuso), como no resto do app
    out["_opp"] = out["adversario"].astype(str).map(team_core)
    out["_d"] = pd.to_datetime(out["data"], errors="coerce")
    out = out.sort_values(["_opp", "_d"]).reset_index(drop=True)
    gap = out.groupby("_opp")["_d"].diff().dt.days
    out = out[~(gap.notna() & (gap <= 1))]
    return out.sort_values("_d").reset_index(drop=True)[cols]


BASE_NOTE = ("Fonte: xG publicado pelas fontes da base (ESPN/Opta e FotMob guardada) — o Understat está fora do ar "
             "desde " + OFFLINE_SINCE + ". Só jogos com o xG dos dois times; a mesma partida de duas fontes conta uma vez.")

