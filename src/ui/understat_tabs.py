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
    cols = ["data", "temporada", "adversario", "xg_pro", "xg_contra", "fonte", "fontes"]
    if db is None or not names:
        return pd.DataFrame(columns=cols)
    from src.data_hub.gender import comp_sql

    ph = ",".join("?" * len(names))
    sql = (f"SELECT m.match_date AS data, m.season_name AS temporada, m.home_team_name AS mandante, "
           f"m.away_team_name AS visitante, m.data_source AS fonte, m.home_score AS gm, m.away_score AS gv, "
           f"m.competition_name AS comp, "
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
                        "fonte": df["fonte"].astype(str), "_casa": home.to_numpy(),
                        "_comp": df["comp"].astype(str),
                        "_placar": [f"{a}-{b}" if pd.notna(a) and pd.notna(b) else "" for a, b in zip(df["gm"], df["gv"])]})
    return dedupe_fixtures(out)[cols]


# Revisão do PR #52 (P2-5): a mesma partida de duas fontes = mesmo adversário, MESMO MANDO, mesmo placar e data a até
# 1 dia (fuso) da 1ª cópia (sem encadear). Fica a fonte mais confiável para xG; as outras ficam listadas em `fontes`.
XG_SOURCE_PRIORITY = ("espn", "fotmob", "openplay", "statsbomb", "understat")


def _prio(src: str) -> int:
    s = str(src or "").lower()
    return next((i for i, p in enumerate(XG_SOURCE_PRIORITY) if s.startswith(p)), len(XG_SOURCE_PRIORITY))


def _distinct_comp(a: pd.Series, b: pd.Series) -> bool:
    """2ª conferência do PR #52: competições diferentes = partidas diferentes quando dá para AFIRMAR que são
    diferentes — as duas grafias estão na tabela canônica (`comp_names`) e dão chaves diferentes, ou a MESMA fonte traz
    as duas (uma fonte não duplica a própria partida). Grafia desconhecida de fontes diferentes continua juntando
    (o placar, o mando e a data já casam): limite declarado."""
    if "_comp" not in a or "_comp" not in b:
        return False
    from src.data_hub.comp_names import ALIASES, comp_key

    ka, kb = comp_key(a["_comp"]), comp_key(b["_comp"])
    if not ka or not kb or ka == kb:
        return False
    if str(a.get("fonte")) == str(b.get("fonte")):
        return True
    canon = set(ALIASES.values())
    return ka in canon and kb in canon


def dedupe_fixtures(out: pd.DataFrame) -> pd.DataFrame:
    from src.data_lake.ids import team_core

    if out.empty:
        return out.assign(fontes=pd.Series(dtype=str))
    x = out.copy()
    x["_opp"] = x["adversario"].astype(str).map(team_core)
    x["_d"] = pd.to_datetime(x["data"], errors="coerce")
    x["_p"] = x["fonte"].map(_prio)
    x = x.sort_values(["_opp", "_casa", "_placar", "_d", "_p"]).reset_index(drop=True)
    keep, fontes = [], []
    for _k, g in x.groupby(["_opp", "_casa", "_placar"], sort=False):
        idx = list(g.index)
        while idx:
            a0 = idx[0]
            first = x.loc[a0, "_d"]
            same = [i for i in idx if pd.notna(first) and pd.notna(x.loc[i, "_d"]) and (x.loc[i, "_d"] - first).days <= 1
                    and not _distinct_comp(x.loc[a0], x.loc[i])]
            same = same or [a0]
            best = min(same, key=lambda i: (x.loc[i, "_p"], x.loc[i, "_d"]))
            keep.append(best)
            fontes.append(" + ".join(sorted({str(x.loc[i, "fonte"]) for i in same}, key=_prio)))
            idx = [i for i in idx if i not in same]
    res = x.loc[keep].assign(fontes=fontes)
    return res.sort_values("_d").reset_index(drop=True)


BASE_NOTE = ("Fonte: xG publicado pelas fontes da base (ESPN/Opta e FotMob guardada) — o Understat está fora do ar "
             "desde " + OFFLINE_SINCE + ". Só jogos com o xG dos dois times; a mesma partida de duas fontes (mesmo adversário, "
             "mando e placar, até 1 dia de diferença) conta uma vez, com o xG da ESPN/Opta antes do da FotMob.")

