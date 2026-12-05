"""
Rodada 27x — ATUALIZAÇÃO DIÁRIA DO SITE (roda no GitHub Actions, sem o PC):

  1. baixa o pacote publicado (só a base núcleo) do dataset privado;
  2. roda a mesma recuperação do PC (`sync_silencioso.catch_up`): resultados de cada dia desde a última partida
     (FotMob, 1 pedido por dia, até 30 dias) + ESPN do ano + detalhes desses jogos (estatísticas, escalações, notas);
  3. reenvia a base (os artefatos publicados pelo PC continuam valendo).

    python -m src.tools.site_atualizar               # tudo
    python -m src.tools.site_atualizar --sem-enviar  # testa sem publicar

Se nada novo entrou, não envia (economiza espaço no histórico do dataset).
"""

from __future__ import annotations

import argparse
import os
import sqlite3
import sys
import time
from pathlib import Path


def _count(db: Path) -> tuple:
    with sqlite3.connect(f"file:{db}?mode=ro", uri=True) as c:
        n = c.execute("SELECT COUNT(*) FROM matches").fetchone()[0]
        try:
            d = c.execute("SELECT COUNT(DISTINCT match_id) FROM match_team_stats").fetchone()[0]
        except sqlite3.Error:
            d = 0
    return int(n), int(d)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Atualiza a base do site (GitHub Actions).")
    ap.add_argument("--sem-enviar", action="store_true")
    ap.add_argument("--detalhes", type=int, default=int(os.getenv("TIL_SITE_DETALHES", "600")))
    a = ap.parse_args(argv)
    from src.tools import site_pacote as SP

    t0 = time.time()
    work = SP.OUT_DIR
    man = SP.fetch(dest_dir=work)
    db = work / "nucleo.db"
    before = _count(db)
    print(f"Base publicada: versão {man['versao']} · {before[0]} partidas · {before[1]} com estatísticas")
    os.environ["TACTICAL_DB_PATH"] = str(db.resolve())
    os.environ.setdefault("ENABLE_FOTMOB", "true")
    os.environ.setdefault("ENABLE_ESPN_PUBLIC_FEED", "true")
    os.environ["AUTO_SYNC"] = "0"
    from src.tools.sync_silencioso import catch_up

    try:
        r = catch_up(detail_limit=a.detalhes)
        print(f"Atualização: {r}")
    except Exception as exc:                       # noqa: BLE001 — uma fonte fora do ar não derruba o resto
        print(f"Atualização parcial: {type(exc).__name__}: {exc}")
    after = _count(db)
    print(f"Agora: {after[0]} partidas (+{after[0] - before[0]}) · {after[1]} com estatísticas (+{after[1] - before[1]})")
    if after == before:
        print("Nada novo — não reenviei.")
        return 0
    with sqlite3.connect(db) as c:                 # arquivo menor e sem diário pendente antes de compactar
        c.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        c.execute("PRAGMA journal_mode=DELETE")
        c.execute("VACUUM")
    SP.build(None, man.get("anos_com_detalhes", 3), with_artifacts=False, out_dir=work, origin="github-actions",
             nucleo_ready=db)
    if not a.sem_enviar:
        SP.send(work)
    print(f"Concluído em {time.time() - t0:.0f} s.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
