"""
Mesma partida em várias fontes: escolhe o valor de cada estatística por PRECEDÊNCIA DECLARADA e registra as
divergências — nunca tira média nem "suaviza" números diferentes.

    compare(db, match_id)  → tabela: estatística, time, fonte escolhida, valor, outras fontes e se divergem

A precedência segue o princípio de que fonte com eventos completos (contagem lance a lance) vem antes de fonte
agregada, e a fonte especializada vem antes da genérica (ex.: xG do OpenPlay/StatsBomb/Understat).
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

import pandas as pd

EVENTS_FIRST = ["statsbomb", "wyscout", "openplay"]
AGGREGATED = ["brasileirao", "espn", "api_football", "fdcouk", "open_matchday", "cbf", "understat", "api_futebol"]
PRECEDENCE: Dict[str, List[str]] = {
    "xg": ["openplay", "statsbomb", "understat", "api_football", "espn"],
    "shots_total": EVENTS_FIRST + AGGREGATED,
    "shots_on_target": EVENTS_FIRST + AGGREGATED,
    "passes_total": EVENTS_FIRST + ["brasileirao", "espn", "api_football"],
    "pass_accuracy_pct": EVENTS_FIRST + ["brasileirao", "espn", "api_football"],
    "possession_pct": ["espn", "api_football", "brasileirao", "statsbomb", "wyscout", "openplay"],
    "corners": ["brasileirao", "espn", "api_football", "fdcouk", "open_matchday", "openplay", "statsbomb"],
    "fouls": ["brasileirao", "espn", "api_football", "fdcouk", "open_matchday", "openplay", "statsbomb"],
    "yellow_cards": ["brasileirao", "cbf", "espn", "api_football", "fdcouk", "open_matchday", "openplay", "statsbomb"],
    "red_cards": ["brasileirao", "cbf", "espn", "api_football", "fdcouk", "open_matchday", "openplay", "statsbomb"],
    "offsides": ["brasileirao", "espn", "api_football"],
    "ht_goals": ["fdcouk", "open_matchday", "espn", "api_football"],
}
DEFAULT = EVENTS_FIRST + AGGREGATED
TOLERANCE = {"possession_pct": 1.5, "pass_accuracy_pct": 1.5, "xg": 0.05}


def _comp_compatible(a: Any, b: Any) -> bool:
    """Mesma competição entre fontes? Desconhecida de um lado = compatível. Nome canônico igual ou um contido no outro
    (palavras pelos 5 primeiros caracteres: "Spanish LALIGA" ⊇ "LaLiga", "Friendly" × "Club Friendlies"). Série A ×
    Série B, Copa do Brasil × Brasileirão, Champions × Europa League = competições diferentes."""
    from src.data_hub.comp_names import comp_key

    ka, kb = comp_key(a), comp_key(b)
    if not ka or not kb or ka == kb:
        return True
    ta, tb = {t[:5] for t in ka.split()}, {t[:5] for t in kb.split()}
    return ta <= tb or tb <= ta


def _same_fixture(meta: Dict[str, Any], cand: Dict[str, Any], flip: bool) -> bool:
    """Rodada 28v (TIL-DATA-102): além de times + data ±1 dia, a candidata não pode CONTRADIZER a partida — placar
    diferente (quando as duas fontes têm placar), categoria diferente (feminino/base × principal) ou competição
    diferente. Antes, confronto repetido (principal × sub-20, liga × copa no mesmo dia) virava "a mesma partida"."""
    from src.data_hub.gender import is_women_competition, is_youth_competition

    def score(m, inv=False):
        try:
            h, a = int(m.get("home_score")), int(m.get("away_score"))
        except (TypeError, ValueError):
            return None
        return (a, h) if inv else (h, a)

    s1, s2 = score(meta), score(cand, flip)
    if s1 is not None and s2 is not None and s1 != s2:
        # Mando trocado: há fontes que invertem os nomes sem inverter o placar. Com os times trocados, aceita o placar
        # nas duas leituras (o par de gols tem de ser o mesmo); placar realmente diferente continua recusado.
        if not (flip and s1 == score(cand)):
            return False
    c1, c2 = meta.get("competition_name"), cand.get("competition_name")
    if bool(is_women_competition(c1)) != bool(is_women_competition(c2)) and c1 and c2:
        return False
    if bool(is_youth_competition(c1)) != bool(is_youth_competition(c2)) and c1 and c2:
        return False
    return _comp_compatible(c1, c2)


def siblings(db, match_id: int, meta: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    """A própria partida + a mesma partida em outras fontes: data ±1 dia, as duas equipes pelo núcleo do nome e — desde a
    rodada 28v — sem contradição de placar, categoria ou competição (`_same_fixture`)."""
    from src.data_hub.service import _same
    from src.data_lake.ids import team_core

    meta = meta or db.get_match(int(match_id)) or {}
    d = str(meta.get("match_date") or "")[:10]
    h, a = team_core(meta.get("home_team_name")), team_core(meta.get("away_team_name"))
    out = [{"match_id": int(match_id), "data_source": meta.get("data_source"), "home": meta.get("home_team_name"),
            "away": meta.get("away_team_name"), "flip": False}]
    if not d or not h or not a:
        return out
    with db.connect() as conn:
        rows = conn.execute("SELECT match_id, data_source, home_team_name, away_team_name, home_score, away_score, "
                            "competition_name FROM matches WHERE match_id != ? "
                            "AND match_date BETWEEN date(?, '-1 day') AND date(?, '+1 day')", (int(match_id), d, d)).fetchall()
    for mid, src, rh, ra, hs, as_, comp in rows:
        ch, ca = team_core(rh), team_core(ra)
        cand = {"home_score": hs, "away_score": as_, "competition_name": comp}
        if _same(ch, h) and _same(ca, a):
            flip = False
        elif _same(ch, a) and _same(ca, h):
            flip = True
        else:
            continue
        if _same_fixture(meta, cand, flip):
            out.append({"match_id": int(mid), "data_source": src, "home": rh, "away": ra, "flip": flip})
    return out


def compare(db, match_id: int, meta: Optional[Dict[str, Any]] = None) -> pd.DataFrame:
    meta = meta or db.get_match(int(match_id)) or {}
    sib = siblings(db, match_id, meta)
    if len(sib) < 2:
        return pd.DataFrame()
    vals: Dict[tuple, Dict[str, float]] = {}
    labels: Dict[str, str] = {}
    for s in sib:
        ts = db.load_boxscore(s["match_id"])["team_stats"]
        for r in ts.itertuples(index=False):
            side = "home" if r.team_name == s["home"] else ("away" if r.team_name == s["away"] else None)
            if side is None or pd.isna(r.value):
                continue
            if s["flip"]:
                side = "away" if side == "home" else "home"
            src = s["data_source"]
            vals.setdefault((r.stat_key, side), {}).setdefault(src, float(r.value))
            labels.setdefault(r.stat_key, r.stat_label or r.stat_key)
    rows = []
    for (key, side), by_src in vals.items():
        order = PRECEDENCE.get(key, DEFAULT)
        ranked = sorted(by_src, key=lambda s: order.index(s) if s in order else len(order))
        chosen = ranked[0]
        v = by_src[chosen]
        tol = TOLERANCE.get(key, 0.01)
        others = {s: by_src[s] for s in ranked[1:]}
        diverge = {s: x for s, x in others.items() if abs(x - v) > tol}
        rows.append({"estatística": labels.get(key, key), "time": meta.get("home_team_name") if side == "home"
                     else meta.get("away_team_name"), "fonte escolhida": chosen, "valor": v,
                     "outras fontes": ", ".join(f"{s} {x:g}" for s, x in others.items()) or "—",
                     "diverge": bool(diverge), "stat_key": key, "side": side})
    return pd.DataFrame(rows).sort_values(["diverge", "stat_key", "side"], ascending=[False, True, True]).reset_index(drop=True)


# rodada 28v (TIL-DATA-102): estados de uma divergência registrada. Nada é apagado: cada mudança vai para o histórico.
DIV_OPEN, DIV_RESOLVED, DIV_NOT_COMPARABLE = "atual", "resolvida", "nao_comparavel"


def _ensure_divergence_schema(conn) -> None:
    """Cria/atualiza as tabelas de divergência. Migração ADITIVA e idempotente (só ADD COLUMN e CREATE IF NOT EXISTS):
    bases antigas ganham `estado` (linhas antigas = "atual"), `resolvido_em` e `atualizado_em`, e o histórico."""
    conn.execute("CREATE TABLE IF NOT EXISTS source_divergences (match_id INTEGER, stat_key TEXT, side TEXT, "
                 "fonte_primaria TEXT, valor REAL, outras TEXT, registrado_em TEXT DEFAULT (datetime('now')), "
                 "PRIMARY KEY (match_id, stat_key, side))")
    cols = {r[1] for r in conn.execute("PRAGMA table_info(source_divergences)").fetchall()}
    for col in ("estado", "resolvido_em", "atualizado_em"):
        if col not in cols:
            conn.execute(f"ALTER TABLE source_divergences ADD COLUMN {col} TEXT")
    conn.execute("UPDATE source_divergences SET estado = ? WHERE estado IS NULL", (DIV_OPEN,))
    conn.execute("CREATE TABLE IF NOT EXISTS source_divergence_history (id INTEGER PRIMARY KEY AUTOINCREMENT, "
                 "match_id INTEGER, stat_key TEXT, side TEXT, evento TEXT, fonte_primaria TEXT, valor REAL, outras TEXT, "
                 "em TEXT)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_divhist_match ON source_divergence_history(match_id)")


def record_divergences(db, match_id: int, table: Optional[pd.DataFrame] = None, now: Optional[str] = None) -> int:
    """
    B7 — grava as divergências entre fontes (fonte primária, valor, valores das outras) em `source_divergences`.
    Nunca altera o número exibido: a fonte primária continua valendo e a divergência fica anotada.

    Rodada 28v (TIL-DATA-102): RECONCILIA o conjunto inteiro da partida a cada cálculo —
      * divergência que continua → "atual" (valores atualizados; mudança vai para o histórico);
      * comparada de novo e SEM divergência (a fonte corrigiu: ESPN 19 → 15) → "resolvida" com data, sem apagar;
      * não deu para comparar agora (a outra fonte sumiu) → "nao_comparavel" (não é o mesmo que resolvida);
      * voltou a divergir → "atual" de novo ("reaberta" no histórico).
    Devolve quantas divergências estão atuais.
    """
    from datetime import datetime, timezone

    tab = compare(db, match_id) if table is None else table
    ts = now or datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    mid = int(match_id)
    rows = [] if tab is None or tab.empty else tab.to_dict("records")
    current = {(r["stat_key"], r["side"]): r for r in rows if bool(r.get("diverge"))}
    compared = {(r["stat_key"], r["side"]) for r in rows if str(r.get("outras fontes") or "—") != "—"}
    with db.connect() as conn:
        _ensure_divergence_schema(conn)
        old = {(k, s): (st, fp, v, o) for k, s, st, fp, v, o in conn.execute(
            "SELECT stat_key, side, estado, fonte_primaria, valor, outras FROM source_divergences WHERE match_id = ?",
            (mid,)).fetchall()}
        hist = []
        for key, r in current.items():
            vals = (r["fonte escolhida"], float(r["valor"]), r["outras fontes"])
            prev = old.get(key)
            if prev is None:
                ev = "aberta"
            elif prev[0] != DIV_OPEN:
                ev = "reaberta"
            elif (prev[1], prev[2], prev[3]) != vals:
                ev = "mudou"
            else:
                ev = None
            conn.execute("INSERT INTO source_divergences (match_id, stat_key, side, fonte_primaria, valor, outras, estado, "
                         "resolvido_em, atualizado_em) VALUES (?, ?, ?, ?, ?, ?, ?, NULL, ?) "
                         "ON CONFLICT(match_id, stat_key, side) DO UPDATE SET fonte_primaria = excluded.fonte_primaria, "
                         "valor = excluded.valor, outras = excluded.outras, estado = excluded.estado, resolvido_em = NULL, "
                         "atualizado_em = excluded.atualizado_em", (mid, key[0], key[1], *vals, DIV_OPEN, ts))
            if ev:
                hist.append((mid, key[0], key[1], ev, *vals, ts))
        for key, (st, fp, v, o) in old.items():
            if key in current or st != DIV_OPEN:
                continue
            if key in compared:
                conn.execute("UPDATE source_divergences SET estado = ?, resolvido_em = ?, atualizado_em = ? "
                             "WHERE match_id = ? AND stat_key = ? AND side = ?", (DIV_RESOLVED, ts, ts, mid, *key))
                r = next(x for x in rows if (x["stat_key"], x["side"]) == key)
                hist.append((mid, key[0], key[1], "resolvida", r["fonte escolhida"], float(r["valor"]), r["outras fontes"], ts))
            else:
                conn.execute("UPDATE source_divergences SET estado = ?, atualizado_em = ? "
                             "WHERE match_id = ? AND stat_key = ? AND side = ?", (DIV_NOT_COMPARABLE, ts, mid, *key))
                hist.append((mid, key[0], key[1], "nao_comparavel", fp, v, o, ts))
        if hist:
            conn.executemany("INSERT INTO source_divergence_history (match_id, stat_key, side, evento, fonte_primaria, valor, "
                             "outras, em) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", hist)
    return int(len(current))


def divergence_history(db, match_id: int) -> pd.DataFrame:
    """Histórico (aberta, mudou, resolvida, não comparável, reaberta) das divergências de uma partida."""
    with db.connect() as conn:
        _ensure_divergence_schema(conn)
        return pd.read_sql_query("SELECT stat_key, side, evento, fonte_primaria, valor, outras, em FROM "
                                 "source_divergence_history WHERE match_id = ? ORDER BY id", conn, params=(int(match_id),))
