"""
Rodada 27y — "OS DADOS ESTÃO EM DIA?" (prioridade 4 do consenso da Mesa: monitorar o frescor dos dados).

Para cada fonte: último jogo com placar, última gravação e há quantos dias. As fontes que deveriam se atualizar
sozinhas (FotMob, ESPN) ganham um selo:

  * "em dia"    — jogo novo há até 3 dias;
  * "atrasada"  — 4 a 10 dias;
  * "parada"    — mais de 10 dias (a atualização automática provavelmente falhou).

As bases históricas (StatsBomb, Wyscout, football-data.co.uk...) aparecem como "histórica": não se espera jogo novo.
No site, junta a versão do pacote baixado (base e Scout com datas separadas). Nada aqui grava no banco.

    python -m src.data_hub.freshness          # mesmo relatório no terminal
"""

from __future__ import annotations

import sqlite3
import sys
from datetime import date, datetime
from typing import Dict, List, Optional

LIVE_SOURCES = {"fotmob", "espn"}           # as que a atualização automática (PC ou GitHub) deve manter em dia
FRESH_DAYS, LATE_DAYS = 3, 10


def _days(day: Optional[str], today: date) -> Optional[int]:
    if not day:
        return None
    try:
        return (today - datetime.fromisoformat(str(day)[:10]).date()).days
    except ValueError:
        return None


def status_for(source: str, days_since_game: Optional[int]) -> str:
    if source not in LIVE_SOURCES:
        return "histórica"
    if days_since_game is None:
        return "sem jogos"
    if days_since_game <= FRESH_DAYS:
        return "em dia"
    if days_since_game <= LATE_DAYS:
        return "atrasada"
    return "parada"


def report(conn: sqlite3.Connection, today: Optional[date] = None) -> List[Dict]:
    """Uma linha por fonte, das que precisam de atenção primeiro."""
    today = today or date.today()
    iso = today.isoformat()
    rows = conn.execute(
        "SELECT LOWER(COALESCE(data_source,'')), COUNT(*), "
        "MAX(CASE WHEN home_score IS NOT NULL AND match_date <= ? THEN match_date END), MAX(last_synced) "
        "FROM matches GROUP BY 1", (iso,)).fetchall()
    out = []
    for src, n, last_game, last_sync in rows:
        if not src:
            continue
        d_game = _days(last_game, today)
        out.append({"fonte": src, "partidas": int(n), "ultimo_jogo": (last_game or "")[:10] or None,
                    "dias_sem_jogo": d_game, "ultima_gravacao": (last_sync or "")[:16] or None,
                    "dias_sem_gravar": _days(last_sync, today), "situacao": status_for(src, d_game)})
    order = {"parada": 0, "atrasada": 1, "sem jogos": 2, "em dia": 3, "histórica": 4}
    return sorted(out, key=lambda r: (order.get(r["situacao"], 9), -r["partidas"]))


def headline(rows: List[Dict]) -> str:
    """Uma frase para o topo do painel."""
    live = [r for r in rows if r["fonte"] in LIVE_SOURCES]
    if not live:
        return "Nenhuma fonte de atualização diária (FotMob/ESPN) na base — só bases históricas."
    bad = [r for r in live if r["situacao"] in ("parada", "atrasada")]
    if not bad:
        best = min((r["dias_sem_jogo"] for r in live if r["dias_sem_jogo"] is not None), default=None)
        return ("Dados em dia" + (f": jogo mais recente há {best} dia(s)." if best is not None else "."))
    names = ", ".join(f"{r['fonte']} ({r['situacao']}, {r['dias_sem_jogo']} dias)" for r in bad)
    return f"Atenção: {names}. Rode a atualização (no PC: atualizar_tudo.ps1 -Rapido; no site: o workflow diário)."


def site_versions() -> Dict:
    """Versão do pacote do site (só existe no site); vazio no PC."""
    try:
        from src.tools.baixar_nucleo import site_status

        return site_status() or {}
    except Exception:
        return {}


def main(argv=None) -> int:
    from src.data_hub.db import DataHubDB

    db = DataHubDB()
    with db.connect() as c:
        rows = report(c)
    print(headline(rows))
    for r in rows:
        print(f"  {r['fonte']:<14} {r['situacao']:<10} último jogo {r['ultimo_jogo'] or '—'} "
              f"({r['dias_sem_jogo'] if r['dias_sem_jogo'] is not None else '—'} d) · {r['partidas']} partidas")
    return 0


if __name__ == "__main__":
    sys.exit(main())
