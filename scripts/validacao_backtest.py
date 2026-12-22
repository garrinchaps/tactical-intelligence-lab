"""Rodada 29 — roda o backtest fora da amostra na base REAL do site (GitHub Actions, `site-diagnostico.yml`).

    cd app && python ../tool/scripts/validacao_backtest.py

O código do backtest vem do checkout `tool` (este arquivo); a base é baixada pelo `ensure_site` para a pasta atual.
Só números AGREGADOS vão para o resumo do GitHub Actions (no máximo os nomes dos 10 maiores erros de contratação);
nenhum dado bruto, nenhuma credencial. O relatório completo fica em data/processed/validacao.json do runner (não é
enviado como artefato).
"""
from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))      # src/ do checkout `tool` (código novo)


def main() -> int:
    logging.disable(logging.WARNING)
    from src.tools import baixar_nucleo as B

    B.ensure_site()
    from src.validation import backtest as V

    args = ["--bootstrap", os.environ.get("TIL_VALIDACAO_BOOTSTRAP", "300")]
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        args += ["--resumo-md", summary]
    return V.main(args)


if __name__ == "__main__":
    raise SystemExit(main())
