"""Rodada 28l — mede a memória de CADA passo da preparação do site (fora do Streamlit), com a base real.

    cd app && python ../tool/scripts/diagnostico_passos.py

Prepara a base como o site (`baixar_nucleo.ensure_site`), depois roda os passos do pré-aquecimento um a um (todos, até os
que o site deixa para quando a tela abrir) e anota a memória antes/depois. Não imprime dado nenhum.
"""
from __future__ import annotations

import gc
import logging
import os
import sys
import time

sys.path.insert(0, os.getcwd())


def rss() -> float:
    import psutil

    return psutil.Process().memory_info().rss / 1e6


def main() -> int:
    logging.disable(logging.WARNING)
    linhas = []
    t = time.time()
    from src.tools import baixar_nucleo as B

    B.ensure_site()
    linhas.append(("base pronta", time.time() - t, rss()))
    from src.ui import warmup as W

    W._site_light = lambda: False                       # mede todos os passos
    for nome, fn in W._plan():
        t = time.time()
        try:
            fn()
            est = "ok"
        except Exception as exc:                        # noqa: BLE001
            est = f"{type(exc).__name__}"
        gc.collect()
        linhas.append((f"{nome} [{est}]", time.time() - t, rss()))
        print(f"{nome}: {time.time() - t:.0f} s · {rss():.0f} MB · {est}", flush=True)
    out = ["## Memória por passo (processo único)", "", "| Passo | Segundos | Memória depois (MB) |", "|---|---|---|"]
    out += [f"| {n} | {s:.0f} | {m:.0f} |" for n, s, m in linhas]
    rep = "\n".join(out)
    print(rep)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(rep + "\n\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
