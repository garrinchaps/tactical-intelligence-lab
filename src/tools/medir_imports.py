"""
UX-PERF-004a (Mesa) — quanto tempo cada TELA leva só para CARREGAR o código (antes de ler qualquer dado).

Cada módulo é importado num processo Python NOVO (`-X importtime`), então o número não depende do que já estava na
memória. Mostra o tempo total e os 5 módulos internos mais caros de cada tela. É a primeira medição do plano UX-PERF:
separa "código pesado para importar" de "consulta lenta ao banco" (essa fica no data/perf.jsonl).

    python -m src.tools.medir_imports                 # todas as telas
    python -m src.tools.medir_imports --telas scout,squad
    python -m src.tools.medir_imports --json saida.json

Nada aqui abre o banco nem a rede.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Optional

PAGES_DIR = Path("src/ui/pages")
LINE = re.compile(r"^import time:\s+(\d+)\s+\|\s+(\d+)\s+\|(\s*)(\S.*)$")
SLOW_MS = 1500


def page_modules(only: Optional[List[str]] = None) -> List[str]:
    names = sorted(p.stem for p in PAGES_DIR.glob("*.py") if p.stem != "__init__")
    if only:
        want = {o.strip() for o in only if o.strip()}
        names = [n for n in names if n in want]
    return [f"src.ui.pages.{n}" for n in names]


def parse_importtime(stderr: str) -> List[Dict]:
    """Linhas do `-X importtime`: (próprio µs, acumulado µs, nível, módulo)."""
    rows = []
    for line in stderr.splitlines():
        m = LINE.match(line)
        if m:
            self_us, cum_us, indent, mod = m.groups()
            rows.append({"modulo": mod.strip(), "proprio_ms": int(self_us) / 1000, "acumulado_ms": int(cum_us) / 1000,
                         "nivel": len(indent) // 2})
    return rows


def measure(module: str, python: str = sys.executable, timeout: int = 180) -> Dict:
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "AUTO_SYNC": "0"}
    try:
        r = subprocess.run([python, "-X", "importtime", "-c", f"import {module}"], capture_output=True, text=True,
                           timeout=timeout, env=env)
    except subprocess.TimeoutExpired:
        return {"tela": module, "ok": False, "erro": f"passou de {timeout} s"}
    rows = parse_importtime(r.stderr)
    if r.returncode != 0:
        last = (r.stderr.strip().splitlines() or ["?"])[-1]
        return {"tela": module, "ok": False, "erro": last[:200]}
    total = next((x["acumulado_ms"] for x in reversed(rows) if x["modulo"] == module), None)
    heavy = sorted((x for x in rows if x["modulo"] != module), key=lambda x: -x["proprio_ms"])[:5]
    return {"tela": module, "ok": True, "total_ms": round(total, 1) if total is not None else None,
            "mais_caros": [{"modulo": x["modulo"], "ms": round(x["proprio_ms"], 1)} for x in heavy]}


def run(only: Optional[List[str]] = None, progress=print) -> List[Dict]:
    out = []
    for mod in page_modules(only):
        res = measure(mod)
        out.append(res)
        if res["ok"]:
            flag = "  ⚠️ lenta" if (res["total_ms"] or 0) > SLOW_MS else ""
            progress(f"{mod:<40} {res['total_ms']:>8.0f} ms{flag}")
        else:
            progress(f"{mod:<40}   falhou: {res['erro']}")
    return sorted(out, key=lambda r: -(r.get("total_ms") or 0))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Tempo para carregar o código de cada tela (processo novo por tela).")
    ap.add_argument("--telas", default="", help="lista separada por vírgula (nome do arquivo em src/ui/pages)")
    ap.add_argument("--json", default="", help="grava o resultado neste arquivo")
    a = ap.parse_args(argv)
    res = run(a.telas.split(",") if a.telas else None)
    ok = [r for r in res if r["ok"]]
    if ok:
        print(f"\nMais lenta: {ok[0]['tela']} ({ok[0]['total_ms']:.0f} ms). Módulos mais caros dela: "
              + ", ".join(f"{x['modulo']} {x['ms']:.0f} ms" for x in ok[0]["mais_caros"]))
    if a.json:
        Path(a.json).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0 if all(r["ok"] for r in res) else 1


if __name__ == "__main__":
    sys.exit(main())
