"""Rodada 28r — minutos jogados pela SÚMULA (titular, entrada, saída, expulsão).

O resumo da ESPN publica os números de cada jogador SEM os minutos. Todas as réguas do laboratório (Scout, Rankings,
avaliação, nota por 90) só contam quem tem minutos > 0, então os jogos que vêm só do resumo sumiam: na base de teste,
797 atletas com números viravam 112 no Scout. Aqui os minutos são calculados como uma súmula faria:

- titular: do 0' até sair (substituição ou vermelho) ou até o fim (90', ou 120' com prorrogação);
- reserva que entrou: do minuto da entrada até sair ou até o fim (no mínimo 1');
- reserva que não entrou: 0 (é sabido que não jogou).

Os acréscimos não entram (padrão das súmulas). Os minutos exatos da ficha Opta (espn_detalhes) têm prioridade e
substituem esta estimativa quando chegam (`espn.ingest_core`).
"""
from __future__ import annotations

import re
from typing import Any, Dict, Iterable, Optional, Set

_CLOCK = re.compile(r"(\d+)")


def clock_minute(text: Any) -> Optional[int]:
    """"67'" → 67 · "45'+1'" → 45 (acréscimo não conta) · vazio → None."""
    m = _CLOCK.search(str(text or ""))
    return int(m.group(1)) if m else None


def played(starters: Set[str], bench: Iterable[str], subs_in: Dict[str, int], subs_out: Dict[str, int],
           reds: Dict[str, int], end: int = 90) -> Dict[str, int]:
    """Minutos de cada nome da escalação. `subs_in`/`subs_out`/`reds` = nome → minuto."""
    out: Dict[str, int] = {}
    names = set(starters) | set(bench) | set(subs_in)
    for n in names:
        if n in starters:
            start = 0
        elif n in subs_in:
            start = min(int(subs_in[n]), end)
        else:
            out[n] = 0
            continue
        leave = [int(v) for v in (subs_out.get(n), reds.get(n)) if v is not None and int(v) >= start]
        stop = min(leave) if leave else end
        out[n] = max(1, min(stop, end) - start) if (n in starters or n in subs_in) else 0
    return out


def from_espn_roster(roster: Iterable[Dict[str, Any]], end: int = 90) -> Dict[str, int]:
    """Minutos pelo bloco `rosters[].roster[]` do resumo da ESPN (starter, subbedIn/subbedOut, plays)."""
    starters, bench, sin, sout, reds = set(), set(), {}, {}, {}
    for p in roster or []:
        name = ((p.get("athlete") or {}).get("displayName") or "").strip()
        if not name:
            continue
        (starters if p.get("starter") else bench).add(name)
        subs = [clock_minute((pl.get("clock") or {}).get("displayValue")) for pl in p.get("plays") or []
                if pl.get("substitution")]
        subs = [s for s in subs if s is not None]
        red = [clock_minute((pl.get("clock") or {}).get("displayValue")) for pl in p.get("plays") or []
               if pl.get("redCard")]
        red = [r for r in red if r is not None]
        if p.get("subbedIn") and subs:
            sin[name] = min(subs)
        if p.get("subbedOut") and subs:
            sout[name] = max(subs)
        if red:
            reds[name] = min(red)
    return played(starters, bench, sin, sout, reds, end)


def match_end(detail: Any) -> int:
    """120 quando a súmula indica prorrogação ("AET", "Pens", "prorrogação"); senão 90."""
    t = str(detail or "").lower()
    return 120 if any(k in t for k in ("aet", "pen", "extra", "prorrog")) else 90


def _lineup_team(rows, squads: Dict[str, Set[str]]) -> Dict[str, str]:
    """{time nos números: o mesmo time na escalação}. Rodada 34: a ESPN escreve "Athletico-PR" num lado e "Athletico Paranaense" no outro, e o time
    inteiro ficava sem minutos. Nome diferente só é aceito com a prova dos atletas: metade ou mais deles, e no mínimo 5, naquela escalação."""
    names: Dict[str, Set[str]] = {}
    for team, name, _ in rows:
        names.setdefault(team, set()).add(name)
    out = {}
    for team, who in names.items():
        best = team if team in squads else max(sorted(squads), key=lambda t: len(who & squads[t]), default=None)
        if best == team or best is not None and len(who & squads[best]) >= max(5, len(who) / 2):
            out[team] = best
    return out


def fill_from_timeline(conn, match_ids: Optional[Iterable[int]] = None, source: str = "espn",
                       since: Optional[str] = None, commit_every: int = 0, pause=None) -> Dict[str, int]:
    """Completa `match_player_stats.minutes` que estão VAZIOS usando a escalação + a linha do tempo já gravadas.

    Só mexe em linhas sem minutos de jogos da fonte pedida que tenham escalação; nunca troca um minuto já gravado.
    Idempotente: na segunda vez não há linha vazia para completar.
    Rodada 28s: `commit_every` grava a cada N jogos (a trava de escrita do SQLite não fica presa minutos — a tela e as
    outras gravações seguem) e `pause()` é chamada entre os lotes (o processo de fundo espera a tela ficar parada)."""
    params: list = [source]
    where = ""
    if match_ids is not None:
        ids = [int(i) for i in match_ids]
        if not ids:
            return {"jogos": 0, "linhas": 0}
        where = f" AND p.match_id IN ({','.join('?' * len(ids))})"
        params += ids
    if since:
        where += " AND m.match_date >= ?"
        params.append(since)
    todo = [r[0] for r in conn.execute(
        "SELECT DISTINCT p.match_id FROM match_player_stats p JOIN matches m ON m.match_id = p.match_id "
        f"WHERE p.minutes IS NULL AND m.data_source = ?{where} "
        "AND EXISTS (SELECT 1 FROM match_lineups l WHERE l.match_id = p.match_id)", params)]
    filled = 0
    for i, mid in enumerate(todo, 1):
        if commit_every and i % commit_every == 0:
            conn.commit()
            if pause:
                pause()
        lu = conn.execute("SELECT team_name, player_name, is_starter FROM match_lineups WHERE match_id = ?",
                          (mid,)).fetchall()
        tl = conn.execute("SELECT minute, extra_minute, player_name, related_player, event_type, detail "
                          "FROM match_timeline WHERE match_id = ?", (mid,)).fetchall()
        extra_time = any((m or 0) > 90 and not ex for m, ex, *_ in tl) or any(
            "extra" in str(et or "").lower() or "prorrog" in str(et or "").lower() for *_, et, _ in tl)
        end = 120 if extra_time else 90
        sin, sout, reds = {}, {}, {}
        for m, _ex, pin, pout, et, det in tl:
            if m is None:
                continue
            et_l = str(et or "").lower()
            if "substitut" in et_l or "substitui" in et_l:
                if pin:
                    sin[pin] = min(int(m), sin.get(pin, 999))
                if pout:
                    sout[pout] = max(int(m), sout.get(pout, -1))
            elif ("card" in et_l or "cart" in et_l) and ("red" in str(det or "").lower()
                                                         or "vermelho" in str(det or "").lower()) and pin:
                reds[pin] = min(int(m), reds.get(pin, 999))
        by_team: Dict[str, Dict[str, Set[str]]] = {}
        for team, name, st in lu:
            d = by_team.setdefault(team, {"s": set(), "b": set()})
            (d["s"] if st else d["b"]).add(name)
        mins: Dict[tuple, int] = {}
        for team, d in by_team.items():
            for n, v in played(d["s"], d["b"], {k: v for k, v in sin.items() if k in d["b"]},
                               sout, reds, end).items():
                mins[(team, n)] = v
        rows = conn.execute("SELECT team_name, player_name, minutes FROM match_player_stats WHERE match_id = ?", (mid,)).fetchall()
        listed = _lineup_team(rows, {team: d["s"] | d["b"] for team, d in by_team.items()})
        for team, name, known in rows:
            v = mins.get((listed.get(team), name)) if known is None else None
            if v is None:
                continue
            conn.execute("UPDATE match_player_stats SET minutes = ? WHERE match_id = ? AND team_name = ? "
                         "AND player_name = ? AND minutes IS NULL", (v, mid, team, name))
            filled += 1
    return {"jogos": len(todo), "linhas": filled}


def repair_all(db=None) -> Dict[str, int]:
    """Junta nomes da narração à escalação e completa os minutos pela súmula em TODA a base (idempotente)."""
    from src.data_hub.db import DataHubDB
    from src.data_hub.sources import espn_commentary as NARR

    db = db or DataHubDB()
    with db.connect() as conn:
        out = {**{f"nomes_{k}": v for k, v in NARR.repair_names(conn, commit_every=2000).items()},
               **fill_from_timeline(conn, commit_every=300)}
        conn.commit()
    return out


if __name__ == "__main__":
    print(f"Minutos pela súmula: {repair_all()}")
