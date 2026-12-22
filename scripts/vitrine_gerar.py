"""Rodada 29 — gera `public/vitrine_publica.json` na base REAL (GitHub Actions, `site-diagnostico.yml`, vitrine=sim).

    cd app && python ../tool/scripts/vitrine_gerar.py

Usa a base cheia já baixada pela validação (data/publicacao/site/nucleo.db) ou, se não houver, a base do site
(`ensure_site`). O arquivo gerado só tem CONTAGENS agregadas e resultados de fontes abertas (o `sanitize` da
`vitrine_publica` corta qualquer fonte barrada) e vai como artefato do workflow para o dono/integração conferir e
gravar no repositório. Nada de credencial é impresso.
"""
from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main() -> int:
    logging.disable(logging.WARNING)
    base = Path("data/publicacao/site/nucleo.db")
    if not base.exists():
        from src.tools import baixar_nucleo as B
        from src.data_hub.db import DataHubDB

        B.ensure_site()
        base = Path(DataHubDB().db_path)
    from src.tools import vitrine_publica as V

    out = Path("vitrine_publica.json")
    rc = V.main(["--base", str(base), "--saida", str(out)])
    data = json.loads(out.read_text(encoding="utf-8"))
    print(f"Base: {base.name} · chaves: {sorted(data)} · {out.stat().st_size} bytes")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
