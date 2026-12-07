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
MIN_PLAYERS = 25          # competição com menos jogadores medidos que isso não entra na conta (amostra pequena)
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
    """{competição: núcleos de nome dos jogadores com números por jogador nos últimos `days` dias}. Só leitura."""
    since = ((today or date.today()) - timedelta(days=days)).isoformat()
    sql = ("SELECT m.competition_name AS comp, p.player_name AS nome FROM matches m "
           "JOIN match_player_stats p ON p.match_id = m.match_id "
           "WHERE m.match_date >= ? AND COALESCE(p.minutes, 0) > 0")
    with db.connect() as conn:
        df = pd.read_sql_query(sql, conn, params=(since,))
    out: Dict[str, set] = {}
    if df.empty:
        return out
    for comp, grp in df.groupby("comp", sort=False):
        if _excluded(comp):
            continue
        cores = {c for c in (_core(x) for x in grp["nome"].dropna().unique()) if c}
        if cores:
            out[str(comp)] = cores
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


def coverage(base: Dict[str, set], universe: Optional[pd.DataFrame]) -> List[Dict[str, Any]]:
    """Uma linha por competição: na base (denominador), no Scout, % e se está faltando."""
    have = universe_cores(universe)
    rows = []
    for comp, cores in base.items():
        n = len(cores)
        if n < MIN_PLAYERS:
            continue
        hit = len(cores & have)
        share = hit / n if n else 0.0
        rows.append({"competicao": comp, "na_base": n, "no_scout": hit, "pct": round(100 * share, 1),
                     "faltando": share < MISSING_SHARE})
    rows.sort(key=lambda r: (not r["faltando"], r["pct"], -r["na_base"]))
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
    rows = None
    if cover and isinstance(cover.get("linhas"), list):
        rows = cover["linhas"]
    elif isinstance(meta.get("cobertura"), list):
        rows = meta["cobertura"]
    missing = [r for r in (rows or []) if r.get("faltando")]
    if missing:
        reasons.append(f"{len(missing)} competição(ões) com menos de {int(MISSING_SHARE * 100)}% dos jogadores no Scout")
    measured = rows is not None
    complete = not partial and measured and not missing
    if not measured and not partial:
        reasons.append("cobertura por competição ainda não medida nesta fotografia")
    u = data.get("universe")
    n = int(len(u)) if isinstance(u, pd.DataFrame) else meta.get("jogadores")
    return {"completo": bool(complete), "motivos": reasons, "faltando": missing,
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
    txt = ", ".join(f"{r['competicao']} ({r['no_scout']}/{r['na_base']})" for r in rows[:limit])
    return txt + (f" e mais {len(rows) - limit}" if len(rows) > limit else "")
