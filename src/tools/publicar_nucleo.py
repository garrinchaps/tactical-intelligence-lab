"""
Rodada 22 — BASE NÚCLEO para publicar o app 24 h sem o PC (ver docs/PLANO_PUBLICACAO.md, seção 7).

A base inteira tem ~11 GB (muito do peso são lances e anos antigos). O núcleo leva o que o app usa no dia a dia:

  * TODAS as partidas (o catálogo inteiro, ~440 mil linhas, leve);
  * estatísticas por time, por jogador, escalações, chutes, linha do tempo e extras dos últimos N anos (padrão 3);
  * calendário, elencos (FotMob/ESPN), apelidos de times, empréstimos e votos/planos do Scout;
  * NÃO leva os lances (eventos) — StatsBomb e OpenPlay são baixados das fontes públicas quando alguém abre o jogo.

    python -m src.tools.publicar_nucleo                     # gera data/publicacao/nucleo.db (app FECHADO)
    python -m src.tools.publicar_nucleo --anos 2            # menor ainda
    python -m src.tools.publicar_nucleo --tamanho           # só estima o tamanho, não grava

Nada aqui envia arquivo para a internet: o envio (Hugging Face, privado) é um comando à parte, explicado no plano.
"""

from __future__ import annotations

import argparse
import os
import sqlite3

from src.tools.sqlite_util import closing_connect
import sys
import time
from datetime import date, timedelta
from pathlib import Path

OUT = Path("data/publicacao/nucleo.db")
BY_MATCH = ["match_team_stats", "match_player_stats", "match_lineups", "match_shots", "match_timeline", "match_extra"]
WHOLE = ["fixtures", "fotmob_rosters", "fotmob_teams_v2", "fotmob_loans", "espn_rosters", "team_aliases", "frozen_matches",
         "scout_feedback", "scout_plans", "scout_manual_loans", "scout_player_votes", "competition_sync_state"]
SKIP = {"events", "sqlite_sequence", "sqlite_stat1", "api_usage", "sync_runs", "tactical_diagnostics_log", "fotmob_tried",
        "player_merge_candidates", "fotmob_teams"}


def _tables(c: sqlite3.Connection) -> list:
    return [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")]


def estimate(src: Path, years: int) -> dict:
    cut = (date.today() - timedelta(days=365 * years)).isoformat()
    with closing_connect(f"file:{src}?mode=ro", uri=True) as c:
        n_all = c.execute("SELECT COUNT(*) FROM matches").fetchone()[0]
        n_recent = c.execute("SELECT COUNT(*) FROM matches WHERE match_date >= ?", (cut,)).fetchone()[0]
        rows = {}
        for t in BY_MATCH:
            if t in _tables(c):
                rows[t] = c.execute(f"SELECT COUNT(*) FROM {t} WHERE match_id IN (SELECT match_id FROM matches WHERE match_date >= ?)",
                                    (cut,)).fetchone()[0]
    return {"partidas": n_all, "partidas_recentes": n_recent, "linhas": rows, "corte": cut}


def build(src: Path, out: Path = OUT, years: int = 3, progress=print, profile: str = "B") -> dict:
    """`profile="B"` (privado, só o dono): tudo, como no PC. `profile="A"` (público): só partidas de fontes de licença
    aberta (`license_policy.public_sources()`) e as tabelas por partida DESSAS partidas; nada mais."""
    public = str(profile).upper() == "A"
    if public:
        from src.data_hub import license_policy as lic

        pub = lic.public_sources()
        pub_sql, pub_params = f"LOWER(data_source) IN ({','.join('?' * len(pub))})", tuple(pub)
    cut = (date.today() - timedelta(days=365 * years)).isoformat()
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp")
    if tmp.exists():
        tmp.unlink()
    t0 = time.time()
    with closing_connect(f"file:{src}?mode=ro", uri=True) as s:
        schema = [r for r in s.execute("SELECT type, name, sql FROM sqlite_master WHERE sql IS NOT NULL "
                                       "AND name NOT LIKE 'sqlite_%'")]
        tables = _tables(s)
    d = sqlite3.connect(f"file:{tmp.resolve()}", uri=True)          # uri=True: permite ATTACH só leitura
    d.execute("PRAGMA journal_mode=OFF")
    d.execute("PRAGMA synchronous=OFF")
    for typ, name, sql in schema:                       # tabelas primeiro; índices e gatilhos no fim
        if typ == "table" and name not in SKIP:
            d.execute(sql)
    d.execute("ATTACH DATABASE ? AS src", (f"file:{Path(src).resolve()}?mode=ro",))
    if public:
        d.execute(f"INSERT INTO matches SELECT * FROM src.matches WHERE {pub_sql}", pub_params)
    else:
        d.execute("INSERT INTO matches SELECT * FROM src.matches")
    progress(f"  partidas: {d.execute('SELECT COUNT(*) FROM matches').fetchone()[0]:,}".replace(",", "."))
    for t in BY_MATCH:
        if t in tables:
            if public:                             # só filhos das partidas públicas já copiadas
                d.execute(f"INSERT INTO {t} SELECT * FROM src.{t} WHERE match_id IN "
                          f"(SELECT match_id FROM main.matches WHERE match_date >= ?)", (cut,))
            else:
                d.execute(f"INSERT INTO {t} SELECT * FROM src.{t} WHERE match_id IN "
                          f"(SELECT match_id FROM src.matches WHERE match_date >= ?)", (cut,))
            progress(f"  {t}: {d.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0]:,}".replace(",", "."))
    for t in (() if public else WHOLE):            # perfil público: cadastros/elencos (FotMob/ESPN/TM) ficam fora
        if t in tables:
            d.execute(f"INSERT INTO {t} SELECT * FROM src.{t}")
    # rodada 27x (site): as demais tabelas não ficam mais VAZIAS — com coluna match_id seguem o corte de data; sem ela
    # (cadastros, elencos, apelidos, avaliações…) vão inteiras. Lances (events) e registros internos continuam fora.
    done = {"matches", "source_state", *BY_MATCH, *WHOLE}
    for t in (() if public else tables):
        if t in done or t in SKIP or t.startswith("sqlite_"):
            continue
        cols = [r[1] for r in d.execute(f"PRAGMA src.table_info({t})")]
        try:
            if "match_id" in cols:
                d.execute(f"INSERT INTO {t} SELECT * FROM src.{t} WHERE match_id IN "
                          f"(SELECT match_id FROM src.matches WHERE match_date >= ?)", (cut,))
            else:
                d.execute(f"INSERT INTO {t} SELECT * FROM src.{t}")
        except sqlite3.Error as exc:
            progress(f"  {t}: pulada ({exc})")
    d.execute("CREATE TABLE IF NOT EXISTS site_license (chave TEXT PRIMARY KEY, valor TEXT)")
    d.execute("INSERT OR REPLACE INTO site_license VALUES ('perfil', ?)", ("A" if public else "B",))
    if public:
        d.execute("INSERT OR REPLACE INTO site_license VALUES ('fontes', ?)", (",".join(pub),))
    if "source_state" in tables and not public:
        d.execute("INSERT INTO source_state SELECT * FROM src.source_state WHERE source IN ('cache')")
    d.commit()
    d.execute("DETACH DATABASE src")
    for typ, name, sql in schema:
        if typ in ("index", "trigger"):
            try:
                d.execute(sql)
            except sqlite3.Error:
                pass
    d.commit()
    d.execute("VACUUM")
    d.close()
    os.replace(tmp, out)
    size = out.stat().st_size
    progress(f"Pronto: {out} · {size / 1e9:.2f} GB · {time.time() - t0:.0f} s (jogos com estatísticas desde {cut})")
    return {"arquivo": str(out), "bytes": size, "corte": cut, "perfil": "A" if public else "B"}


# ---------------------------------------------------------------- rodada 28f: a base do site precisa CABER
# O plano grátis do Streamlit tem ~2,7 GB de memória para tudo (bibliotecas + base + app) e o servidor caiu ~40 s depois
# de começar a abrir os 3,4 GB. O núcleo do site agora tem um TETO de tamanho: se passar, os detalhes por partida
# (estatísticas, escalações, chutes…) dos jogos mais antigos saem até caber. Placares de TODAS as partidas ficam.
MAX_MB_DEFAULT = int(os.getenv("TIL_SITE_MAX_MB", "1000"))
WINDOWS_MONTHS = [36, 30, 24, 18, 15, 12, 9, 6, 4, 3, 2]
OPTIONAL_LAST = ["match_timeline", "match_extra"]       # só se nem 2 meses couberem


def table_sizes(db: Path) -> dict:
    """Bytes de cada tabela COM os seus índices (dbstat). Sem dbstat: {}."""
    out: dict = {}
    with closing_connect(f"file:{Path(db).resolve()}?mode=ro", uri=True) as c:
        try:
            owner = {n: t for n, t in c.execute("SELECT name, tbl_name FROM sqlite_master WHERE type IN ('table','index')")}
            for name, size in c.execute("SELECT name, SUM(pgsize) FROM dbstat GROUP BY name"):
                t = owner.get(name, name)
                out[t] = out.get(t, 0) + int(size or 0)
        except sqlite3.Error:
            return {}
    return out


def size_report(db: Path, progress=print, top: int = 12) -> None:
    sizes = table_sizes(db)
    total = Path(db).stat().st_size
    progress(f"  tamanho da base: {total / 1e6:.0f} MB")
    for t, b in sorted(sizes.items(), key=lambda kv: -kv[1])[:top]:
        progress(f"    {t:<28} {b / 1e6:8.0f} MB")


def _cut_months(months: int) -> str:
    return (date.today() - timedelta(days=int(round(30.44 * months)))).isoformat()


def shrink_to(db: Path, max_mb: int = MAX_MB_DEFAULT, progress=print) -> dict:
    """Corta os detalhes por partida mais antigos até a base ficar ≤ `max_mb`. Devolve o que fez (para o manifest)."""
    db = Path(db)
    limit = int(max_mb) * 1_000_000
    done = {"teto_mb": int(max_mb), "detalhes_desde": None, "tabelas_tiradas": []}
    if db.stat().st_size <= limit:
        return done
    progress(f"A base ({db.stat().st_size / 1e6:.0f} MB) passa do teto do site ({max_mb} MB) — cortando os detalhes "
             "dos jogos mais antigos (os placares de todas as partidas ficam).")
    size_report(db, progress)
    for months in WINDOWS_MONTHS:
        cut = _cut_months(months)
        sizes = table_sizes(db)
        with closing_connect(str(db)) as c:
            tables = set(_tables(c))
            by = [t for t in BY_MATCH if t in tables]
            # estimativa antes de apagar: fração das linhas que ficariam em cada tabela por partida
            est = db.stat().st_size
            for t in by:
                n_all = c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] or 0
                if not n_all:
                    continue
                keep = c.execute(f"SELECT COUNT(*) FROM {t} WHERE match_id IN "
                                 f"(SELECT match_id FROM matches WHERE match_date >= ?)", (cut,)).fetchone()[0]
                est -= int(sizes.get(t, 0) * (1 - keep / n_all))
            if est > limit * 0.97 and months != WINDOWS_MONTHS[-1]:
                continue                               # nem cortando aqui cabe: tenta uma janela menor
            for t in by:
                c.execute(f"DELETE FROM {t} WHERE match_id NOT IN "
                          f"(SELECT match_id FROM matches WHERE match_date >= ?)", (cut,))
            c.commit()
            c.execute("VACUUM")
        done["detalhes_desde"] = cut
        progress(f"  detalhes por partida desde {cut} ({months} meses): {db.stat().st_size / 1e6:.0f} MB")
        if db.stat().st_size <= limit:
            return done
    for t in OPTIONAL_LAST:
        with closing_connect(str(db)) as c:
            if t in _tables(c):
                c.execute(f"DELETE FROM {t}")
                c.commit()
                c.execute("VACUUM")
                done["tabelas_tiradas"].append(t)
        progress(f"  sem {t}: {db.stat().st_size / 1e6:.0f} MB")
        if db.stat().st_size <= limit:
            return done
    progress(f"AVISO: mesmo cortando, a base ficou com {db.stat().st_size / 1e6:.0f} MB (teto {max_mb} MB).")
    return done


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Gera a base núcleo (sem lances, últimos N anos) para publicar o app.")
    ap.add_argument("--anos", type=int, default=3)
    ap.add_argument("--tamanho", action="store_true", help="só estima, não grava")
    ap.add_argument("--origem", default=None, help="banco de origem (padrão: o do app)")
    ap.add_argument("--perfil", default="B", choices=["A", "B"], help="A = público (só fontes abertas); B = privado")
    a = ap.parse_args(argv)
    from src.data_hub.db import DEFAULT_DB

    src = Path(a.origem or os.getenv("TACTICAL_DB_PATH") or os.getenv("DATABASE_PATH") or DEFAULT_DB)
    if not src.exists():
        print(f"Não achei o banco {src}.")
        return 1
    if a.tamanho:
        e = estimate(src, a.anos)
        print(f"Partidas no catálogo: {e['partidas']:,} · com detalhes desde {e['corte']}: {e['partidas_recentes']:,}".replace(",", "."))
        for t, n in e["linhas"].items():
            print(f"  {t}: {n:,} linhas".replace(",", "."))
        return 0
    build(src, OUT, a.anos, profile=a.perfil)
    return 0


if __name__ == "__main__":
    sys.exit(main())
