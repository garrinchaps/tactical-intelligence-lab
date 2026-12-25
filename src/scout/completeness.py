"""SCOUT-SNAPSHOT-COMPLETENESS-001 (rodada 28i) — a fotografia do Scout cobre o mundo que a base já tem?

Problema visto na auditoria da Mesa: com uma fotografia ANTIGA reaproveitada, o Scout dizia "faltam jogadores das ligas
baixadas depois" e, logo abaixo, "0 de 0 craques com 85+ · nenhum teto estourado" — uma conclusão sobre o universo
inteiro tirada de um universo incompleto.

Este módulo separa três coisas que antes vinham misturadas:

1. **idade** da fotografia (há quantas horas foi montada);
2. **cobertura**: para cada competição com números por jogador no último ano NA BASE, quantos desses jogadores
   estão no universo do Scout (denominador explícito);
3. **estado**: `completo` só quando a fotografia não é reaproveitada e nenhuma competição relevante ficou de fora.

Com estado incompleto a tela troca os indicadores que dependem do universo inteiro (distribuição de notas, craques
de referência, tetos) por "universo incompleto" e lista as competições que faltam. A conta é feita no processo de
fundo (durante a montagem da fotografia), nunca no clique.
"""
from __future__ import annotations

import json
import os
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

import pandas as pd

COVER_PATH = Path("data/processed/scout_cobertura.json")
MIN_PLAYERS = 25          # rodada 28j: abaixo disso a competição é "amostra pequena" — LISTADA e contada, nunca some
MISSING_SHARE = 0.5       # menos da metade dos jogadores da competição no Scout = "faltando"
DAYS = 365

_YOUTH = re.compile(r"(?:\bsub[- ]?\d{2}\b|\bu[- ]?\d{2}\b|youth|junior|juvenil|olymp|ol[ií]mp|toulon|reserve)", re.I)


def _excluded(comp: str) -> bool:
    """Feminino e base não entram no mercado do Scout (decisão das rodadas 10/20)."""
    if not isinstance(comp, str) or not comp.strip():
        return True
    if _YOUTH.search(comp):
        return True
    try:
        from src.data_hub.gender import is_women_competition

        return bool(is_women_competition(comp))
    except Exception:
        return bool(re.search(r"wom[ae]n|femin|frauen|féminine|w league|nwsl", comp, re.I))


def _core(name: Any) -> str:
    from src.data_lake.ids import player_core

    return player_core(name) if isinstance(name, str) else ""


def base_players(db, days: int = DAYS, today: Optional[date] = None) -> Dict[str, set]:
    """{competição: jogadores com números por jogador nos últimos `days` dias}. Só leitura.

    Rodada 28j (revisão do ChatGPT): cada jogador é a dupla (id da FotMob ou None, núcleo do nome). O casamento com o
    Scout usa o ID CANÔNICO quando existe e só cai no nome quando a fonte não traz id."""
    since = ((today or date.today()) - timedelta(days=days)).isoformat()
    sql = ("SELECT m.competition_name AS comp, p.player_name AS nome, "
           "CAST(json_extract(p.stats_json, '$.fotmob_id') AS INTEGER) AS fid FROM matches m "
           "JOIN match_player_stats p ON p.match_id = m.match_id "
           "WHERE m.match_date >= ? AND COALESCE(p.minutes, 0) > 0")
    with db.connect() as conn:
        try:
            df = pd.read_sql_query(sql, conn, params=(since,))
        except Exception:                       # SQLite sem JSON1: só nomes
            df = pd.read_sql_query(sql.replace("CAST(json_extract(p.stats_json, '$.fotmob_id') AS INTEGER)", "NULL"),
                                   conn, params=(since,))
    out: Dict[str, set] = {}
    if df.empty:
        return out
    for comp, grp in df.groupby("comp", sort=False):
        if _excluded(comp):
            continue
        players: set = set()
        for nome, fid in grp[["nome", "fid"]].drop_duplicates().itertuples(index=False):
            c = _core(nome)
            f = int(fid) if pd.notna(fid) else None
            if c or f:
                players.add((f, c))
        # mesmo id com duas grafias = um jogador
        by_id = {f: (f, c) for f, c in players if f is not None}
        players = set(by_id.values()) | {p for p in players if p[0] is None}
        if players:
            out[str(comp)] = players
    return out


def universe_cores(universe: Optional[pd.DataFrame]) -> set:
    if not isinstance(universe, pd.DataFrame) or universe.empty:
        return set()
    cores: set = set()
    for col in ("nome", "nome_historico", "apelidos_core", "core_nome", "core"):
        if col not in universe:
            continue
        for x in universe[col].dropna().astype(str):
            for part in x.split("|"):
                part = part.split("#")[0].strip()
                if part:
                    cores.add(_core(part) if col in ("nome", "nome_historico") else part)
    return {c for c in cores if c}


def universe_ids(universe: Optional[pd.DataFrame]) -> set:
    if not isinstance(universe, pd.DataFrame) or universe.empty or "fotmob_id" not in universe:
        return set()
    ids = pd.to_numeric(universe["fotmob_id"], errors="coerce").dropna()
    return {int(x) for x in ids}


def _covered(player, ids: set, cores: set) -> bool:
    if isinstance(player, str):                     # formato antigo: só o núcleo do nome
        return player in cores
    fid, core = player
    if fid is not None and fid in ids:
        return True
    return bool(core) and core in cores


def coverage(base: Dict[str, set], universe: Optional[pd.DataFrame]) -> List[Dict[str, Any]]:
    """Uma linha por competição: na base (denominador), no Scout, %, se está faltando e se é amostra pequena.

    Rodada 28j: competição com menos de MIN_PLAYERS jogadores NÃO some — vira linha com `amostra_pequena=True`
    (e entra no estado como ressalva)."""
    have = universe_cores(universe)
    ids = universe_ids(universe)
    rows = []
    for comp, players in base.items():
        n = len(players)
        if n == 0:
            continue
        hit = sum(1 for p in players if _covered(p, ids, have))
        share = hit / n
        rows.append({"competicao": comp, "na_base": n, "no_scout": hit, "pct": round(100 * share, 1),
                     "faltando": share < MISSING_SHARE, "amostra_pequena": n < MIN_PLAYERS})
    rows.sort(key=lambda r: (not r["faltando"], r["amostra_pequena"], r["pct"], -r["na_base"]))
    return rows


def assess(meta: Optional[Dict[str, Any]], data: Optional[Dict[str, Any]] = None,
           cover: Optional[Dict[str, Any]] = None, age_hours: Optional[float] = None) -> Dict[str, Any]:
    """Estado da fotografia para a tela. Nunca lê o banco.

    Retorna {completo, motivos, faltando (lista de competições), cobertura_medida, idade_h, jogadores}."""
    meta = meta or {}
    data = data or {}
    reasons: List[str] = []
    partial = bool(meta.get("parcial") or data.get("parcial"))
    if partial:
        old = data.get("fotografia_antiga")
        reasons.append("fotografia antiga reaproveitada" + (f" ({old})" if old else "")
                       + " — a nova está sendo montada em segundo plano")
    failed = list((meta.get("montagem") or data.get("montagem") or {}).get("falhas") or [])
    if failed:                                           # rodada 34: antes a falha era calada
        reasons.append("etapa da montagem que falhou (pode haver atleta repetido): " + "; ".join(failed))
    rows = None
    if cover and isinstance(cover.get("linhas"), list):
        rows = cover["linhas"]
    elif isinstance(meta.get("cobertura"), list):
        rows = meta["cobertura"]
    all_missing = [r for r in (rows or []) if r.get("faltando")]
    # fotografias medidas antes da rodada 28j não têm a marca: amostra pequena = menos de MIN_PLAYERS na base
    small = [r for r in all_missing if r.get("amostra_pequena", int(r.get("na_base") or 0) < MIN_PLAYERS)]
    missing = [r for r in all_missing if r not in small]
    if missing:
        reasons.append(f"{len(missing)} competição(ões) com menos de {int(MISSING_SHARE * 100)}% dos jogadores no Scout")
    if small:
        reasons.append(f"{len(small)} competição(ões) com amostra pequena (menos de {MIN_PLAYERS} jogadores medidos) "
                       "e pouca presença no Scout — não dá para afirmar universo completo")
    measured = rows is not None
    complete = not partial and measured and not all_missing and not failed
    if not measured and not partial:
        reasons.append("cobertura por competição ainda não medida nesta fotografia")
    u = data.get("universe")
    n = int(len(u)) if isinstance(u, pd.DataFrame) else meta.get("jogadores")
    return {"completo": bool(complete), "motivos": reasons, "faltando": missing, "amostra_pequena": small,
            "cobertura_medida": measured, "idade_h": age_hours, "jogadores": n,
            "medido_em": (cover or {}).get("medido_em") or meta.get("built_at")}


def write_cover(rows: List[Dict[str, Any]], snapshot_built_at: Optional[str] = None,
                path: Path = COVER_PATH) -> Dict[str, Any]:
    doc = {"medido_em": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "fotografia": snapshot_built_at, "linhas": rows}
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, path)
    except OSError:
        pass
    return doc


def read_cover(path: Path = COVER_PATH) -> Optional[Dict[str, Any]]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def measure(db, universe: Optional[pd.DataFrame], snapshot_built_at: Optional[str] = None) -> Dict[str, Any]:
    """Processo de fundo: mede e grava. Falha (banco ocupado etc.) não derruba nada — só não mede."""
    return write_cover(coverage(base_players(db), universe), snapshot_built_at)


def summary_line(state: Dict[str, Any]) -> str:
    if state.get("completo"):
        return "universo completo"
    return "universo incompleto: " + "; ".join(state.get("motivos") or ["cobertura não medida"])


def names(rows: Iterable[Dict[str, Any]], limit: int = 12) -> str:
    rows = list(rows)
    txt = ", ".join(f"{r['competicao']} ({r['no_scout']}/{r['na_base']}"
                    + (", amostra pequena" if r.get("amostra_pequena") else "") + ")" for r in rows[:limit])
    return txt + (f" e mais {len(rows) - limit}" if len(rows) > limit else "")
