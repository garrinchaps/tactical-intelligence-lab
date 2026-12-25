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
    # rodada 29: a base do SITE tem ~1 GB (detalhes antigos cortados) e deu "inconclusivo" (sem histórico antes e
    # depois de um corte). Primeiro tenta a base CHEIA (3 anos, a mesma do robô diário); se não houver, a do site.
    used = "site (reduzida)"
    try:
        from src.tools import site_pacote as SP

        if (os.getenv("HF_TOKEN") or "").strip():
            man = SP.fetch(dest_dir=SP.OUT_DIR, with_artifacts=True)
            db = SP.OUT_DIR / "nucleo.db"
            if db.exists():
                os.environ["TACTICAL_DB_PATH"] = str(db.resolve())
                used = "cheia (trabalho.db)" if SP.WORK_GZ in (man.get("arquivos") or {}) else "site (reduzida)"
    except SystemExit as e:
        print(f"Base cheia indisponível ({e}); usando a do site.")
    except Exception as e:                                  # nunca imprime credencial: só o tipo do erro
        print(f"Base cheia indisponível ({type(e).__name__}); usando a do site.")
    if "TACTICAL_DB_PATH" not in os.environ:
        from src.tools import baixar_nucleo as B

        B.ensure_site()
    print(f"Base usada no backtest: {used}")
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_path:
        with open(summary_path, "a", encoding="utf-8") as fh:
            fh.write(f"Base usada: **{used}**\n\n")
    from src.validation import backtest as V

    args = ["--bootstrap", os.environ.get("TIL_VALIDACAO_BOOTSTRAP", "300"),
            "--corte-exato", os.environ.get("TIL_VALIDACAO_EXATO", "40")]       # revisão do PR #52 (P1-2)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        args += ["--resumo-md", summary]
    return V.main(args)


if __name__ == "__main__":
    raise SystemExit(main())
