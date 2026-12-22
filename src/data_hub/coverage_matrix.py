"""
Rodada 29 — MATRIZ DE COBERTURA REAL: Fonte × País × Competição × Temporada × Tipo de dado, calculada do banco.

Cada célula diz quantos jogos daquele recorte têm aquele tipo de dado:

  * completo  — ≥ 90% dos jogos do recorte;
  * parcial   — entre 1 jogo e 90% (com a porcentagem);
  * ausente   — nenhum jogo.

Regra de honestidade: um jogo SÓ COM PLACAR conta apenas em "resultados". Escalação, estatística, lance ou tracking só
contam quando a linha existe na tabela própria (match_lineups, match_team_stats, match_player_stats, events,
match_tracking…) — nunca pelo rótulo do nível nem pela fonte. Por isso uma fonte de placar nunca aparece "completa" em
estatísticas.

Tipos por jogo (agregados SQL, um GROUP BY só; EXISTS por índice de match_id, sem laço em Python por jogo):

  resultados      placar gravado (home_score e away_score não vazios)
  escalacoes      ≥ 1 linha em match_lineups
  eventos         ≥ 1 lance em `events` OU nível EVENTS declarado pela fonte (StatsBomb/Wyscout/OpenPlay leem os lances
                  do arquivo da fonte ao abrir — o nível é a promessa do conector; a coluna `eventos_em_disco` separa)
  individuais     ≥ 1 linha em match_player_stats
  coletivas       ≥ 1 estatística de equipe de verdade em match_team_stats (chutes, posse, passes, escanteios, faltas,
                  cartões, xG, defesas, impedimentos — gol/placar não contam)
  tracking        ≥ 1 linha em match_tracking (posições de todos os jogadores ao longo do jogo)
  fisico          distância/sprints/velocidade medidos (match_player_stats ou match_team_stats)

Tipos que não são por jogo (mercado e contratos, do Transfermarkt no lake em parquet) ficam em `market_matrix`:
denominador = jogadores do cadastro do clube da competição; mercado = com valor de mercado; contratos = com data de fim
de contrato. Lake ausente = linhas vazias (lacuna), nunca zero inventado.

    python -m src.data_hub.coverage_matrix               # resumo por fonte no terminal
    python -m src.data_hub.coverage_matrix --pais BRA    # só um país
"""

from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence

import pandas as pd

COMPLETE_SHARE = 0.90

MATCH_TYPES: List[tuple] = [
    ("resultados", "Resultados"),
    ("escalacoes", "Escalações"),
    ("eventos", "Eventos (lances)"),
    ("individuais", "Estatísticas individuais"),
    ("coletivas", "Estatísticas coletivas"),
    ("tracking", "Tracking"),
    ("fisico", "Físico"),
]
NON_MATCH_TYPES: List[tuple] = [("mercado", "Mercado (valores)"), ("contratos", "Contratos")]
ALL_TYPES = MATCH_TYPES + NON_MATCH_TYPES
TYPE_LABELS: Dict[str, str] = dict(ALL_TYPES)

# estatística de equipe "de verdade" (mesma lista que decide o nível BOXSCORE em db.MAIN_STATS)
TEAM_STAT_KEYS = ("shots_total", "shots_on_target", "possession_pct", "passes_total", "corners", "fouls",
                  "yellow_cards", "xg", "saves", "offsides")
PHYSICAL_KEYS = ("distance_m", "distance", "distance_covered", "sprints", "top_speed_kmh", "top_speed",
                 "high_intensity_runs", "hi_distance_m")

LEGEND = {
    "completo": "✅ completo — 90% ou mais dos jogos do recorte têm o dado",
    "parcial": "🟡 parcial — só uma parte dos jogos (a % aparece na célula)",
    "ausente": "⬜ ausente — nenhum jogo do recorte tem o dado (lacuna, não zero)",
}
ICON = {"completo": "✅", "parcial": "🟡", "ausente": "⬜"}


def cell_state(n: Optional[float], total: Optional[float]) -> str:
    """'completo' / 'parcial' / 'ausente'. Sem denominador = ausente (não há o que cobrir)."""
    try:
        n, total = float(n or 0), float(total or 0)
    except (TypeError, ValueError):
        return "ausente"
    if total <= 0 or n <= 0:
        return "ausente"
    return "completo" if n / total >= COMPLETE_SHARE else "parcial"


def cell_text(n: Optional[float], total: Optional[float]) -> str:
    st = cell_state(n, total)
    if st == "ausente":
        return f"{ICON[st]} ausente"
    pct = 100.0 * float(n) / float(total)
    if st == "completo":
        return f"{ICON[st]} completo ({pct:.0f}%)"
    # parcial nunca arredonda para 0% nem para 90%: mostra a fração real
    shown = f"{pct:.1f}" if pct < 1 or pct >= 89.5 else f"{pct:.0f}"
    return f"{ICON[st]} parcial {shown}% ({int(n)}/{int(total)})"


def _tables(conn: sqlite3.Connection) -> set:
    return {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type IN ('table','view')")}


def _cols(conn: sqlite3.Connection, table: str) -> set:
    return {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}


def _match_sql(conn: sqlite3.Connection, where: str = "") -> str:
    t = _tables(conn)
    mc = _cols(conn, "matches")
    col = lambda c: f"m.{c}" if c in mc else "NULL"
    keys = ",".join(f"'{k}'" for k in TEAM_STAT_KEYS)
    pkeys = ",".join(f"'{k}'" for k in PHYSICAL_KEYS)
    phys_json = " OR ".join(f"instr(p.stats_json, '\"{k}\"') > 0" for k in PHYSICAL_KEYS)

    def ex(table: str, cond: str = "") -> str:
        if table not in t:
            return "0"
        return f"EXISTS(SELECT 1 FROM {table} x WHERE x.match_id = m.match_id{(' AND ' + cond) if cond else ''})"

    lineups = ex("match_lineups")
    ev_disk = ex("events")
    pstats = ex("match_player_stats")
    tstats = ex("match_team_stats", f"x.stat_key IN ({keys}) AND x.value IS NOT NULL")
    tracking = ex("match_tracking")
    phys_t = ex("match_team_stats", f"x.stat_key IN ({pkeys}) AND x.value IS NOT NULL")
    phys_p = ("EXISTS(SELECT 1 FROM match_player_stats p WHERE p.match_id = m.match_id AND (" + phys_json + "))"
              if "match_player_stats" in t else "0")
    level = col("data_level")
    return f"""
        SELECT LOWER(COALESCE(NULLIF(TRIM({col('data_source')}), ''), '?')) AS fonte,
               COALESCE(NULLIF(TRIM({col('country_name')}), ''), '') AS pais,
               COALESCE(NULLIF(TRIM(m.competition_name), ''), '(sem competição)') AS competicao,
               COALESCE(NULLIF(TRIM(m.season_name), ''), '(sem temporada)') AS temporada,
               COUNT(*) AS partidas,
               SUM(CASE WHEN m.home_score IS NOT NULL AND m.away_score IS NOT NULL THEN 1 ELSE 0 END) AS n_resultados,
               SUM({lineups}) AS n_escalacoes,
               SUM(CASE WHEN {ev_disk} OR COALESCE({level}, '') = 'EVENTS' THEN 1 ELSE 0 END) AS n_eventos,
               SUM({ev_disk}) AS n_eventos_em_disco,
               SUM({pstats}) AS n_individuais,
               SUM({tstats}) AS n_coletivas,
               SUM({tracking}) AS n_tracking,
               SUM(CASE WHEN {phys_t} OR {phys_p} THEN 1 ELSE 0 END) AS n_fisico,
               MAX(m.match_date) AS ultimo_jogo
        FROM matches m
        WHERE COALESCE({level}, '') NOT IN ('SIMULATED', 'UPLOAD') {('AND ' + where) if where else ''}
        GROUP BY 1, 2, 3, 4"""


def _fill_country(df: pd.DataFrame) -> pd.DataFrame:
    """País vazio no banco → pelo nome da competição (gender.comp_country); internacional = 'internacional'."""
    if df.empty:
        return df
    try:
        from src.data_hub.gender import comp_country
    except Exception:          # pragma: no cover
        comp_country = lambda c: None
    memo: Dict[str, str] = {}

    def guess(comp: str) -> str:
        if comp not in memo:
            try:
                memo[comp] = comp_country(comp) or "(sem país)"
            except Exception:
                memo[comp] = "(sem país)"
        return memo[comp]

    empty = df["pais"].astype(str).str.strip() == ""
    if empty.any():
        df.loc[empty, "pais"] = df.loc[empty, "competicao"].map(guess)
    return df


def compute(conn: sqlite3.Connection, pais: Optional[str] = None, competicao: Optional[str] = None,
            fonte: Optional[str] = None) -> pd.DataFrame:
    """Matriz por jogo: uma linha por (fonte, país, competição, temporada) com contagens e estados por tipo."""
    clauses, params = [], []
    if fonte:
        clauses.append("LOWER(m.data_source) = ?")
        params.append(str(fonte).lower())
    if competicao:
        clauses.append("m.competition_name = ?")
        params.append(str(competicao))
    q = _match_sql(conn, " AND ".join(clauses))
    df = pd.read_sql_query(q, conn, params=params)
    df = _fill_country(df)
    if pais:
        df = df[df["pais"].astype(str).str.upper() == str(pais).upper()]
    for key, _ in MATCH_TYPES:
        n = df[f"n_{key}"].fillna(0).astype(int)
        df[f"n_{key}"] = n
        df[key] = [cell_state(a, b) for a, b in zip(n, df["partidas"])]
        df[f"{key}_pct"] = (100.0 * n / df["partidas"].where(df["partidas"] > 0)).round(1)
    df["so_placar"] = (df["n_resultados"] > 0) & (df[[f"n_{k}" for k, _ in MATCH_TYPES if k != "resultados"]]
                                                  .sum(axis=1) == 0)
    return df.sort_values(["fonte", "pais", "competicao", "temporada"]).reset_index(drop=True)


def display(df: pd.DataFrame, types: Sequence[str] = tuple(k for k, _ in MATCH_TYPES)) -> pd.DataFrame:
    """Tabela para a tela: estado + % em texto ('🟡 parcial 42% (21/50)')."""
    if df is None or df.empty:
        return pd.DataFrame()
    out = df[["fonte", "pais", "competicao", "temporada", "partidas"]].rename(
        columns={"fonte": "Fonte", "pais": "País", "competicao": "Competição", "temporada": "Temporada",
                 "partidas": "Jogos"}).copy()
    for k in types:
        if f"n_{k}" in df:
            out[TYPE_LABELS[k]] = [cell_text(a, b) for a, b in zip(df[f"n_{k}"], df["partidas"])]
    return out


def summary(df: pd.DataFrame, by: str = "fonte") -> pd.DataFrame:
    """Soma do recorte por fonte (ou país), com o mesmo estado por tipo."""
    if df is None or df.empty:
        return pd.DataFrame()
    cols = ["partidas"] + [f"n_{k}" for k, _ in MATCH_TYPES] + ["n_eventos_em_disco"]
    g = df.groupby(by, dropna=False)[cols].sum().reset_index()
    for k, _ in MATCH_TYPES:
        g[k] = [cell_state(a, b) for a, b in zip(g[f"n_{k}"], g["partidas"])]
    return g


# ------------------------------------------------------------------ mercado e contratos (lake do Transfermarkt)
def market_matrix(lake_root: Optional[Path | str] = None) -> pd.DataFrame:
    """Transfermarkt no lake: por país e liga do CLUBE, quantos jogadores do cadastro têm valor e fim de contrato.
    Lake ausente/sem as tabelas = DataFrame vazio (a tela mostra lacuna)."""
    root = Path(lake_root or "data/lake")
    try:
        from src.data_lake.lake import Lake

        lake = Lake(root, sqlite_path=None)
        if not lake.exists("tm_jogadores"):
            return pd.DataFrame()
        pl = lake.read("tm_jogadores")
        cl = lake.read("tm_clubes") if lake.exists("tm_clubes") else pd.DataFrame()
    except Exception:
        return pd.DataFrame()
    if pl.empty:
        return pd.DataFrame()
    pl = pl.copy()
    if not cl.empty and "clube_id" in pl and "transfermarkt_id" in cl:
        cmap = cl.set_index(cl["transfermarkt_id"].astype(str))
        key = pl["clube_id"].astype(str)
        pl["pais"] = key.map(cmap["pais"] if "pais" in cmap else {}).fillna("(sem país)")
        pl["competicao"] = key.map(cmap["liga"] if "liga" in cmap else {}).fillna("(sem liga)")
    else:
        pl["pais"], pl["competicao"] = "(sem país)", "(sem liga)"
    pl["temporada"] = pl["ultima_temporada"].astype(str) if "ultima_temporada" in pl else "(sem temporada)"
    val = pd.to_numeric(pl.get("valor_mercado_eur", pd.Series(index=pl.index, dtype=float)), errors="coerce")
    fim = pl.get("fim_contrato", pd.Series(index=pl.index, dtype=object)).astype(str).str.strip()
    pl["_mercado"] = val.notna() & (val > 0)
    pl["_contrato"] = fim.str.match(r"^\d{4}-\d{2}-\d{2}")
    g = pl.groupby(["pais", "competicao", "temporada"]).agg(
        jogadores=("_mercado", "size"), n_mercado=("_mercado", "sum"), n_contratos=("_contrato", "sum")).reset_index()
    g.insert(0, "fonte", "transfermarkt")
    for k in ("mercado", "contratos"):
        g[f"n_{k}"] = g[f"n_{k}"].astype(int)
        g[k] = [cell_state(a, b) for a, b in zip(g[f"n_{k}"], g["jogadores"])]
    return g


def market_display(g: pd.DataFrame) -> pd.DataFrame:
    if g is None or g.empty:
        return pd.DataFrame()
    out = g[["fonte", "pais", "competicao", "temporada", "jogadores"]].rename(
        columns={"fonte": "Fonte", "pais": "País", "competicao": "Liga do clube", "temporada": "Última temporada",
                 "jogadores": "Jogadores no cadastro"}).copy()
    for k in ("mercado", "contratos"):
        out[TYPE_LABELS[k]] = [cell_text(a, b) for a, b in zip(g[f"n_{k}"], g["jogadores"])]
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Matriz de cobertura real (fonte × país × competição × temporada × tipo)")
    ap.add_argument("--pais")
    ap.add_argument("--fonte")
    ap.add_argument("--competicao")
    a = ap.parse_args(argv)
    from src.data_hub.db import DataHubDB

    with DataHubDB().connect() as c:
        df = compute(c, pais=a.pais, competicao=a.competicao, fonte=a.fonte)
    s = summary(df)
    if s.empty:
        print("Base sem partidas reais.")
        return 0
    for r in s.itertuples(index=False):
        parts = " · ".join(f"{TYPE_LABELS[k]}: {cell_text(getattr(r, 'n_' + k), r.partidas)}" for k, _ in MATCH_TYPES)
        print(f"{r.fonte:<14} {int(r.partidas):>7} jogos · {parts}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
