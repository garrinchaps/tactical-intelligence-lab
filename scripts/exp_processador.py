"""EXPERIMENTO (rodada 34, 3ª conferência do PR #52) — ramo descartável, nunca entra na main.

Perguntas, com o CÓDIGO ANTIGO (c772001) e a base real, no MESMO trabalho do GitHub Actions:
1. a mesma bateria, na mesma máquina, dá as mesmas listas duas vezes?
2. e com as instruções AVX-512 do NumPy desligadas (= outro processador)? Se mudar, quem decide o empate é a máquina;
3. qual base o app abre de verdade durante a bateria (o registro dizia "Base: cheia")?
4. quais tabelas do Transfermarkt existem no pacote de artefatos (o backtest dizia que não havia)?

Só contagens no registro público; nomes ficam no artefato de 1 dia.
"""
from __future__ import annotations

import os
import re
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[0]))
sys.path.insert(0, os.getcwd())
sys.path.insert(0, str(HERE))
OFF = "X86_V4 AVX512_ICL AVX512_SPR"


def parse(p: str) -> dict:
    out, club, role = {}, None, None
    for ln in Path(p).read_text(encoding="utf-8").split("\n"):
        m = re.match(r"## (.+?) \(pedido: (.+?)\)", ln)
        if m:
            club = m.group(2)
            continue
        m = re.match(r"### (.+)$", ln)
        if m and club:
            role = m.group(1).strip()
            continue
        m = re.match(r"- \*\*([ABCD]) .+?:\*\* (.*)$", ln)
        if m and club and role:
            txt = re.split(r"\s+- [BCD] sugere ", m.group(2))[0]
            out[(club, role, m.group(1))] = [x.strip() for x in txt.split(", ") if x.strip() and x.strip() != "—"]
    return out


def compare(a: str, b: str, label: str) -> None:
    x, y = parse(a), parse(b)
    print(f"\n#### {label}\n\n| motor | células | mesmos nomes | mesma ordem | nomes | nomes trocados |\n|---|---|---|---|---|---|")
    for e in "ABCD":
        ks = [k for k in x if k[2] == e]
        same = sum(set(x[k]) == set(y.get(k, [])) for k in ks)
        order = sum(x[k] == y.get(k, []) for k in ks)
        n = sum(len(x[k]) for k in ks)
        ch = sum(len(set(x[k]) - set(y.get(k, []))) for k in ks)
        print(f"| {e} | {len(ks)} | {same} | {order} | {n} | {ch} |")


def identity(path: str) -> str:
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        m = con.execute("SELECT COUNT(*), MIN(match_date), MAX(match_date) FROM matches").fetchone()
        p = con.execute("SELECT COUNT(*) FROM match_player_stats WHERE COALESCE(minutes,0) > 0").fetchone()[0]
        s = con.execute("SELECT MIN(m.match_date), MAX(m.match_date), COUNT(DISTINCT m.match_id) FROM match_player_stats p "
                        "JOIN matches m ON m.match_id = p.match_id WHERE COALESCE(p.minutes,0) > 0").fetchone()
        l = con.execute("SELECT COUNT(*) FROM match_lineups").fetchone()[0]
    finally:
        con.close()
    return (f"{os.path.getsize(path) / 1e6:.0f} MB · {m[0]} partidas ({str(m[1])[:10]} a {str(m[2])[:10]}) · {p} atuações "
            f"com minutos em {s[2]} partidas ({str(s[0])[:10]} a {str(s[1])[:10]}) · {l} linhas de escalação")


RUN = ("import sys,os; sys.path.insert(0, {here!r}); import raio_x_clubes as R; R._base = lambda: 'já pronta'; "
       "import motores_scout as M; sys.exit(M.main())")


def main() -> int:
    import raio_x_clubes as R

    print("Base (rótulo antigo):", R._base())
    full = os.environ.get("TACTICAL_DB_PATH", "")
    print("Base que o script preparou:", identity(full))
    cpu = next((ln.split(":", 1)[1].strip() for ln in open("/proc/cpuinfo") if ln.startswith("model name")), "?")
    print("Processador:", cpu)
    import numpy as np
    from numpy._core._multiarray_umath import __cpu_features__ as f

    print("NumPy", np.__version__, "· AVX512_SKX", f.get("AVX512_SKX"), "· AVX2", f.get("AVX2"))
    print("\n#### Tabelas do lake no pacote de artefatos\n\n| tabela | linhas | MB | período | colunas |\n|---|---|---|---|---|")
    import pandas as pd
    import pyarrow.parquet as pq

    for p in sorted(Path("data/lake").glob("**/*.parquet")):
        md = pq.ParquetFile(p)
        cols = md.schema_arrow.names
        span = ""
        if "data" in cols:
            d = pd.read_parquet(p, columns=["data"])["data"].astype(str).str[:10]
            d = d[d.str.match(r"\d{4}-\d{2}-\d{2}")]
            span = f"{d.min()} a {d.max()}" if len(d) else "sem data"
        print(f"| {p.stem} | {md.metadata.num_rows} | {p.stat().st_size / 1e6:.1f} | {span} | {', '.join(cols[:14])} |")
    # qual base o app abre quando a bateria pede o elenco (o mesmo caminho do AppProvider)
    code = ("import sys,os; sys.path.insert(0, os.getcwd()); from src.ui.context import get_service; "
            "s = get_service(); print('ABERTA=' + str(s.db.db_path if hasattr(s.db, 'db_path') else s.db.path))")
    env = dict(os.environ, PYTHONPATH=str(HERE.parent))
    r = subprocess.run([sys.executable, "-W", "ignore", "-c", code], env=env, capture_output=True, text=True)
    got = [ln for ln in r.stdout.splitlines() if ln.startswith("ABERTA=")]
    if got:
        path = got[-1][7:]
        print("\nBase que o APP abre durante a bateria:", "a mesma" if os.path.realpath(path) == os.path.realpath(full)
              else "OUTRA", "·", identity(path))
    else:
        print("\nBase que o app abre: não consegui medir ·", r.stderr.strip().splitlines()[-1:] )
    for tag, extra in (("a", {}), ("b", {"NPY_DISABLE_CPU_FEATURES": OFF}), ("c", {})):
        e = dict(env, **extra)
        e.pop("GITHUB_STEP_SUMMARY", None)
        p = subprocess.run([sys.executable, "-W", "ignore", "-c", RUN.format(here=str(HERE))], env=e, capture_output=True, text=True)
        print(f"execução {tag}: saída {p.returncode}" + ("" if p.returncode == 0 else " · " + p.stderr.strip()[-300:]))
        shutil.copy("motores_scout.md", f"motores_{tag}.md")
    compare("motores_a.md", "motores_c.md", "Mesma máquina, duas vezes (a × c)")
    compare("motores_a.md", "motores_b.md", "AVX-512 ligado × desligado (a × b)")
    txt = "\n\n".join(f"<!-- {t} -->\n" + Path(f"motores_{t}.md").read_text(encoding="utf-8") for t in "abc")
    Path("motores_scout.md").write_text(txt, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
