"""Rodada 34 · L2 — abas do Understat só aparecem quando há dado guardado para aquele jogador/clube.

O Understat está fora do ar desde 16/11/2026 (conferido de novo em 24/12/2026: a página diz "We will come back soon").
Os números baixados ANTES disso continuam no lake (`us_jogadores`, `us_partidas`) e nada é apagado: quando existem
para o jogador ou o clube, a aba aparece com o aviso de que são dados guardados; quando não existem, a aba some (antes
abria sempre vazia, "Sem dados do Understat").

O xG da temporada do CLUBE vem das fontes que ainda funcionam (`club_xg_base`: ESPN/Opta e FotMob guardada)."""

from __future__ import annotations

from typing import Any, Callable, Dict, Iterable, List, Optional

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
    nunca zero); a mesma partida de duas fontes conta uma vez (`dedupe_fixtures`). Mesmo gênero/categoria do time."""
    names = [n for n in (names or []) if n]
    cols = ["data", "temporada", "adversario", "xg_pro", "xg_contra", "fonte", "fontes"]
    if db is None or not names:
        return pd.DataFrame(columns=cols)
    from src.data_hub.gender import comp_sql

    ph = ",".join("?" * len(names))
    sql = (f"SELECT m.match_id AS mid, m.match_date AS data, m.season_name AS temporada, m.home_team_name AS mandante, "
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
                        "_comp": df["comp"].astype(str), "_jogo": _real_match(db, df),
                        "_placar": [f"{a}-{b}" if pd.notna(a) and pd.notna(b) else "" for a, b in zip(df["gm"], df["gv"])]})
    return dedupe_fixtures(out)[cols]


def _real_match(db, df: pd.DataFrame) -> pd.Series:
    """O mesmo número para os registros da mesma partida, provada pelos ATLETAS escalados (`data_hub.same_match`): as fontes escrevem o
    adversário de jeitos diferentes ("LAFC" × "Los Angeles Football Club"). Sem escalação nas duas, cada registro fica com o seu."""
    from src.data_hub.same_match import groups
    from src.data_lake.ids import player_core

    ids, parts = [int(i) for i in df["mid"].unique()], []
    try:
        with db.connect() as conn:
            for k in range(0, len(ids), 500):
                part = ids[k:k + 500]
                parts.append(pd.read_sql_query(f"SELECT match_id, team_name AS team, player_name FROM match_lineups WHERE match_id IN "
                                               f"({','.join('?' * len(part))})", conn, params=part))
    except Exception:                                      # noqa: BLE001 — sem escalações, vale a regra pelo nome
        return df["mid"]
    lu = pd.concat(parts, ignore_index=True)
    if lu.empty:
        return df["mid"]
    game = df.drop_duplicates("mid").set_index("mid")
    lu["core"], lu["day"] = lu["player_name"].map(lambda n: player_core(str(n or ""))), lu["match_id"].map(game["data"]).astype(str).str[:10]
    lu["home_score"], lu["away_score"] = lu["match_id"].map(game["gm"]), lu["match_id"].map(game["gv"])
    real = dict(zip(lu["match_id"], groups(lu.assign(name=lu["team"]))[0]))
    return df["mid"].map(lambda m: real.get(m, m))


# Revisão do PR #52 (P2-5): a mesma partida de duas fontes (`_same_fixture`) fica com a fonte mais confiável para xG; as outras ficam
# listadas em `fontes`.
XG_SOURCE_PRIORITY = ("espn", "fotmob", "openplay", "statsbomb", "understat")


def _prio(src: str) -> int:
    s = str(src or "").lower()
    return next((i for i, p in enumerate(XG_SOURCE_PRIORITY) if s.startswith(p)), len(XG_SOURCE_PRIORITY))


def _distinct_comp(a: Any, b: Any) -> bool:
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


def _same_fixture(a: Dict[str, Any], b: Dict[str, Any]) -> bool:
    """Os dois registros são a mesma partida do clube? Os mesmos atletas provam. Sem eles: mesmo mando, placar e competição não
    contraditória, até 1 dia de diferença (fuso) com o mesmo adversário; ou o mesmo dia e a mesma competição com o nome parecido."""
    from src.data_hub.comp_names import comp_key
    from src.data_hub.match_sides import closeness

    if a["_jogo"] == b["_jogo"]:
        return True
    if (a["_casa"], a["_placar"]) != (b["_casa"], b["_placar"]) or pd.isna(a["_d"]) or pd.isna(b["_d"]) or _distinct_comp(a, b):
        return False
    days = abs((b["_d"] - a["_d"]).days)
    if a["_opp"] == b["_opp"]:
        return days <= 1
    return days == 0 and comp_key(a["_comp"]) == comp_key(b["_comp"]) and closeness(a["adversario"], b["adversario"]) > 0


def dedupe_fixtures(out: pd.DataFrame) -> pd.DataFrame:
    from src.data_lake.ids import team_core

    if out.empty:
        return out.assign(fontes=pd.Series(dtype=str))
    x = out.assign(_opp=out["adversario"].astype(str).map(team_core), _d=pd.to_datetime(out["data"], errors="coerce"), _p=out["fonte"].map(_prio))
    x = x.sort_values(["_d", "_p", "_jogo"], kind="stable").reset_index(drop=True)
    games: List[List[Dict[str, Any]]] = []                  # cada partida real: os registros dela, o primeiro é a referência
    for r in x.assign(_i=x.index).to_dict("records"):
        for g in reversed(games):                          # sempre contra o 1º registro: dias seguidos não encadeiam
            if _same_fixture(g[0], r):
                g.append(r)
                break
        else:
            games.append([r])
    best = [min(g, key=lambda r: (r["_p"], r["_d"])) for g in games]
    res = x.loc[[r["_i"] for r in best]].assign(fontes=[" + ".join(sorted({str(r["fonte"]) for r in g}, key=_prio)) for g in games])
    return res.sort_values("_d", kind="stable").reset_index(drop=True)


BASE_NOTE = ("Fonte: xG publicado pelas fontes da base (ESPN/Opta e FotMob guardada) — o Understat está fora do ar "
             "desde " + OFFLINE_SINCE + ". Só jogos com o xG dos dois times; a mesma partida de duas fontes (mesmos atletas, ou mesmo "
             "adversário, mando e placar, até 1 dia de diferença) conta uma vez, com o xG da ESPN/Opta antes do da FotMob.")

