"""Quem já é do clube nunca vira sugestão de reforço — e o homônimo de outro clube não some por causa dele (rodada 34)."""

from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List, Optional

import pandas as pd

AGE_GAP = 2.5                    # a mesma folga do elenco do Scout: a idade de cada fonte é de um dia diferente


def _num(v: Any) -> Optional[float]:
    v = pd.to_numeric(v, errors="coerce")
    return None if pd.isna(v) else float(v)


def _person(row: Dict[str, Any]) -> Dict[str, Any]:
    ids = {}
    fid = _num(row.get("fotmob_id"))
    if fid is not None:
        ids["fm"] = str(int(fid))
    m = re.fullmatch(r"(fm|tm):?(\d+)", str(row.get("pid") or ""))
    if m:
        ids.setdefault(m.group(1), m.group(2))
    role = row.get("papel")
    return {"ids": ids, "idade": _num(row.get("idade")), "goleiro": role == "GK" if isinstance(role, str) and role else None}


def _same(a: Dict[str, Any], b: Dict[str, Any]) -> bool:
    """Mesmo nome: é a mesma pessoa? Id igual confirma; id, idade ou setor (goleiro × linha) diferentes desmentem. Sem nada que
    desminta, sim — na dúvida não se oferece ao clube o próprio jogador."""
    for kind in ("fm", "tm"):
        if kind in a["ids"] and kind in b["ids"]:
            return a["ids"][kind] == b["ids"][kind]
    if a["idade"] is not None and b["idade"] is not None and abs(a["idade"] - b["idade"]) > AGE_GAP:
        return False
    return a["goleiro"] is None or b["goleiro"] is None or a["goleiro"] == b["goleiro"]


def mine(df: pd.DataFrame, club_names: Iterable[str], roster: Optional[pd.DataFrame] = None,
         loans: Iterable[Dict[str, Any]] = ()) -> pd.Series:
    """True = já é do clube: joga nele, está no `roster` (mesmo id ou mesmo nome sem nada que desminta) ou foi emprestado por ele
    (`loans` com direction "out": mesmo nome no clube de destino; sem destino informado, só o nome)."""
    from src.data_lake.ids import player_core, team_core
    from src.scout.engine import _club_like

    out = pd.Series(False, index=df.index if df is not None else None, dtype=bool)
    if df is None or df.empty:
        return out
    clubs = {team_core(str(c)) for c in club_names if c} - {""}
    club = df["clube"].map(lambda c: team_core(str(c)) if isinstance(c, str) else "") if "clube" in df else pd.Series("", index=df.index)
    out |= club.isin(clubs)
    core = df["_core"].astype(str) if "_core" in df else df["nome"].astype(str).map(player_core)
    squad: Dict[str, List[Dict[str, Any]]] = {}
    for r in roster.to_dict("records") if roster is not None and not roster.empty and "nome" in roster else []:
        for c in {str(r.get("_core") or ""), player_core(str(r.get("nome") or ""))} - {"", "nan"}:
            squad.setdefault(c, []).append(_person(r))
    ids = {(k, v) for people in squad.values() for p in people for k, v in p["ids"].items()}
    away: Dict[str, List[str]] = {}
    for x in loans or ():
        c = player_core(str(x.get("name") or ""))
        if x.get("direction") == "out" and c:
            away.setdefault(c, []).append(team_core(str(x.get("other_club") or "")))
    cols = [c for c in ("pid", "fotmob_id") if c in df]
    look = ~out & (core.isin(set(squad) | set(away)) | (df[cols].notna().any(axis=1) if ids and cols else False))
    for i, c, where in zip(df.index[look], core[look], club[look]):
        p = _person({k: df.at[i, k] for k in ("pid", "fotmob_id", "idade", "papel") if k in df})
        out.at[i] = (any(x in ids for x in p["ids"].items()) or any(_same(p, q) for q in squad.get(c, ()))
                     or any(not dest or not where or _club_like(where, dest) for dest in away.get(c, ())))
    return out
