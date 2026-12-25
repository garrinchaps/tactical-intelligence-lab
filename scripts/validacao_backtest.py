"""Rodada 29 — roda o backtest fora da amostra na base REAL do site (GitHub Actions, `site-diagnostico.yml`).

    cd app && python ../tool/scripts/validacao_backtest.py

O código do backtest vem do checkout `tool` (este arquivo); a base e o cadastro são preparados por `_base_real.py`.
Só números AGREGADOS vão para o resumo do GitHub Actions (com nome, no máximo os 10 maiores erros e 12 casos em que o
corte mudou a decisão); nenhum valor de mercado, taxa ou contrato de atleta, nenhum dado bruto, nenhuma credencial. O
relatório completo fica numa pasta temporária do runner, uma por execução (não é enviado como artefato).
"""
from __future__ import annotations

import json
import logging
import os
import sys
import tempfile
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

    report = Path(tempfile.mkdtemp(prefix="validacao_")) / "validacao.json"        # desta execução, nunca o de outra
    args = ["--saida", str(report), "--bootstrap", os.environ.get("TIL_VALIDACAO_BOOTSTRAP", "300"),
            # revisão do PR #52 (P1-2) e 3ª conferência: -1 = corte EXATO em todas as contratações (N = amostra de N datas)
            "--corte-exato", os.environ.get("TIL_VALIDACAO_EXATO", "-1"),
            "--processos", os.environ.get("TIL_VALIDACAO_PROCESSOS", "3")]
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        args += ["--resumo-md", summary]
    code = V.main(args)
    if not report.exists():
        print("::error::o backtest terminou sem relatório: nenhum número desta execução pode ser citado")
        return code or 1
    print("::group::números agregados com intervalos (JSON, sem nomes)")
    print(json.dumps(aggregated(json.loads(report.read_text(encoding="utf-8"))), ensure_ascii=False))
    print("::endgroup::")
    return code


def aggregated(rep: dict) -> dict:
    """Só as partes sem atleta nenhum: contextos, controles e contagens (os casos com nome ficam fora)."""
    drop = ("maiores_erros", "discordancias")
    con = {k: {a: b for a, b in (rep.get(k) or {}).items() if a not in drop} for k in ("contratacoes",
                                                                                      "contratacoes_pelos_jogos")}
    for c in con.values():
        if c.get("sensibilidade_do_corte"):
            c["sensibilidade_do_corte"] = {a: b for a, b in c["sensibilidade_do_corte"].items() if a not in drop}
    return {"base": rep.get("base"), "contextos": rep.get("contextos"), "por_funcao": rep.get("por_funcao"), **con}


if __name__ == "__main__":
    raise SystemExit(main())
