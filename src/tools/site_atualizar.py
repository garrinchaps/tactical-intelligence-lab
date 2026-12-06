"""
Rodada 27x — ATUALIZAÇÃO DIÁRIA DO SITE (roda no GitHub Actions, sem o PC):

  1. baixa o pacote publicado (só a base núcleo) do dataset privado;
  2. roda a mesma recuperação do PC (`sync_silencioso.catch_up`): resultados de cada dia desde a última partida
     (FotMob, 1 pedido por dia, até 30 dias) + ESPN do ano + detalhes desses jogos (estatísticas, escalações, notas);
  3. reenvia a base (os artefatos publicados pelo PC continuam valendo).

    python -m src.tools.site_atualizar               # tudo
    python -m src.tools.site_atualizar --sem-enviar  # testa sem publicar

Se nenhuma tabela publicada mudou (impressão digital do conteúdo, não só a contagem), não envia.
Os artefatos (Scout) NÃO são refeitos aqui: o manifest guarda `atualizado_em_scout` separado.
"""

from __future__ import annotations

import argparse
import os
import sqlite3

from src.tools.sqlite_util import closing_connect
import sys
import time
from pathlib import Path


import hashlib
import re

# tabelas de controle das fontes (o que já foi tentado, estado do sync…) não são dado publicado
_BOOKKEEPING = re.compile(r"(^sqlite_|state|tried|_log$|^sync|cache|_queue$)", re.I)


def fingerprint(db: Path) -> dict:
    """Impressão digital do CONTEÚDO de cada tabela publicada (revisão do ChatGPT #7430788944): nº de linhas, maior rowid
    e sha256 das linhas em ordem de rowid. Pega inserção, remoção E correção no lugar (placar, escalação, estatística)
    — a contagem antiga perdia a correção sem linha nova."""
    out = {}
    with closing_connect(f"file:{db}?mode=ro", uri=True) as c:
        names = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
        for t in names:
            if _BOOKKEEPING.search(t):
                continue
            q = t.replace('"', '""')
            h = hashlib.sha256()
            try:
                cur = c.execute(f'SELECT rowid, * FROM "{q}" ORDER BY rowid')
            except sqlite3.Error:                     # tabela WITHOUT ROWID: ordena pela 1ª coluna
                cur = c.execute(f'SELECT * FROM "{q}" ORDER BY 1')
            n, last = 0, None
            for row in cur:
                h.update(repr(row).encode("utf-8", "surrogatepass"))
                n, last = n + 1, row[0]
            out[t] = (n, last, h.hexdigest())
    return out


def changed_tables(before: dict, after: dict) -> list:
    return sorted(t for t in set(before) | set(after) if before.get(t) != after.get(t))


def _summary(fp: dict) -> tuple:
    return (fp.get("matches", (0,))[0], fp.get("match_team_stats", (0,))[0])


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
    if str(man.get("perfil") or "B").upper() == "A":
        # rodada 27y (licenças): o site PÚBLICO só leva fontes abertas; a recuperação diária usa FotMob/ESPN, que não
        # podem entrar nele. Atualização do perfil público = republicar do PC (`publicar_site.ps1 -Perfil A`).
        print("Perfil PÚBLICO: a atualização automática (FotMob/ESPN) não se aplica — nada foi alterado.")
        return 0
    before = fingerprint(db)
    b0 = _summary(before)
    print(f"Base publicada: versão {man['versao']} · {b0[0]} partidas · {b0[1]} linhas de estatística")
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
    after = fingerprint(db)
    a0 = _summary(after)
    diff = changed_tables(before, after)
    print(f"Agora: {a0[0]} partidas (+{a0[0] - b0[0]}) · {a0[1]} linhas de estatística (+{a0[1] - b0[1]})")
    if not diff:
        print("Nada novo (nenhuma tabela publicada mudou) — não reenviei.")
        return 0
    print("Tabelas que mudaram: " + ", ".join(diff))
    with closing_connect(db) as c:                 # arquivo menor e sem diário pendente antes de compactar
        c.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        c.execute("PRAGMA journal_mode=DELETE")
        c.execute("VACUUM")
    SP.build(None, man.get("anos_com_detalhes", 3), with_artifacts=False, out_dir=work, origin="github-actions",
             nucleo_ready=db, profile=str(man.get("perfil") or "B"))
    if not a.sem_enviar:
        SP.send(work)
    print(f"Concluído em {time.time() - t0:.0f} s.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
