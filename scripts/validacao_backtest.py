"""Rodada 29 — roda o backtest fora da amostra na base REAL do site (GitHub Actions, `site-diagnostico.yml`).

    cd app && python ../tool/scripts/validacao_backtest.py

O código do backtest vem do checkout `tool` (este arquivo); a base e o cadastro são preparados por `_base_real.py`.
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
sys.path.insert(0, str(Path(__file__).resolve().parent))         # _base_real (preparação única)


def main() -> int:
    logging.disable(logging.WARNING)
    # rodada 29: a base do SITE tem ~1 GB (detalhes antigos cortados) e deu "inconclusivo" (sem histórico antes e
    # depois de um corte). Primeiro tenta a base CHEIA (3 anos, a mesma do robô diário); se não houver, a do site.
    # rodada 34 (3ª conferência): o pacote de artefatos agora é ABERTO — sem ele não havia valor, transferências nem idade.
    import _base_real as BR

    info = BR.prepare()
    txt = BR.banner(info)
    print(txt)
    BR.write_summary(txt)
    from src.validation import backtest as V

    args = ["--bootstrap", os.environ.get("TIL_VALIDACAO_BOOTSTRAP", "300"),
            "--corte-exato", os.environ.get("TIL_VALIDACAO_EXATO", "40")]       # revisão do PR #52 (P1-2)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        args += ["--resumo-md", summary]
    return V.main(args)


if __name__ == "__main__":
    raise SystemExit(main())
