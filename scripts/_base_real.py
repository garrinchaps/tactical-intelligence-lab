"""Rodada 34 (3ª conferência do PR #52) — preparação ÚNICA da base REAL para os scripts do GitHub Actions.

Antes cada script tinha a sua, e duas mentiam sem querer:
* a bateria dos motores e o raio-X preparavam a base cheia e anunciavam "Base: cheia", mas o app, ao abrir, via
  `TIL_SITE_REPO` e trocava para a base REDUZIDA do site (≈ 1,4 GB, números por jogador de 2 meses em vez de 3 anos);
* o backtest baixava o pacote de artefatos e não o abria: sem `data/lake`, dizia que valor de mercado, transferências e
  idade eram "indisponíveis nesta base".

`prepare()` baixa, ABRE os dois, prende o app na base preparada e devolve a identidade dela (tamanho, períodos,
contagens, tabelas do cadastro). `check_app_base()` confere, pelo mesmo caminho do app, qual arquivo ele abre. Nenhuma
credencial é impressa: de um erro sai só o tipo.
"""
from __future__ import annotations

import json
import os
import sqlite3
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
SITE_VARS = ("TIL_SITE_REPO", "TIL_SITE", "DATABASE_PATH")
LAKE = ("tm_valores", "tm_transferencias", "tm_jogadores", "tm_aparicoes", "tm_escalacoes")


def pin(path: Path) -> None:
    """Prende o app nesta base: sem o apontador do site, `ensure_database()` usa o arquivo indicado."""
    os.environ["TACTICAL_DB_PATH"] = str(Path(path).resolve())
    for k in SITE_VARS:
        os.environ.pop(k, None)


def _query(con: sqlite3.Connection, sql: str) -> tuple:
    try:
        return tuple(con.execute(sql).fetchone() or ())
    except sqlite3.Error:
        return ()


def identity(path: Path) -> Dict[str, Any]:
    """O que há na base, contado nela mesma (leitura apenas)."""
    con = sqlite3.connect(f"file:{Path(path).resolve()}?mode=ro", uri=True)
    try:
        m = _query(con, "SELECT COUNT(*), MIN(match_date), MAX(match_date) FROM matches") or (0, None, None)
        p = _query(con, "SELECT COUNT(*), MIN(m.match_date), MAX(m.match_date), COUNT(DISTINCT p.match_id) FROM "
                        "match_player_stats p JOIN matches m ON m.match_id = p.match_id WHERE COALESCE(p.minutes, 0) > 0"
                   ) or (0, None, None, 0)
        j = _query(con, "SELECT COUNT(DISTINCT player_name) FROM match_player_stats WHERE COALESCE(minutes, 0) > 0") or (0,)
        e = _query(con, "SELECT COUNT(*) FROM match_lineups") or (0,)
    finally:
        con.close()
    day = lambda v: str(v)[:10] if v else None
    return {"mb": round(os.path.getsize(path) / 1e6), "partidas": int(m[0]), "periodo_partidas": [day(m[1]), day(m[2])],
            "atuacoes": int(p[0]), "periodo_atuacoes": [day(p[1]), day(p[2])], "partidas_com_atuacoes": int(p[3]),
            "nomes_de_jogador": int(j[0]), "linhas_de_escalacao": int(e[0])}


def lake_tables(root: Path = Path("data/lake")) -> Dict[str, int]:
    """Linhas das tabelas do cadastro (Transfermarkt) no lugar; tabela ausente = não aparece (nunca zero)."""
    out: Dict[str, int] = {}
    for name in LAKE:
        files = sorted(root.glob(f"**/{name}.parquet"))
        if files:
            try:
                import pyarrow.parquet as pq

                out[name] = int(sum(pq.ParquetFile(f).metadata.num_rows for f in files))
            except Exception:                          # noqa: BLE001 — só a contagem
                out[name] = -1
    return out


def prepare(prefer: str = "cheia", say: Callable[[str], None] = print) -> Dict[str, Any]:
    """`prefer`: "cheia" (a de trabalho do robô, 3 anos de detalhes — a situação do PC) ou "site" (a reduzida)."""
    from src.tools import baixar_nucleo as BN
    from src.tools import site_pacote as SP

    fixed = (os.getenv("TIL_BASE_VERSAO") or "").strip()  # medir de novo na mesma amostra, mesmo depois de o robô publicar outra
    path: Optional[Path] = None
    label = "reduzida do site (nucleo.db)"
    mark = SP.OUT_DIR / "_base_real.json"                # outro passo do MESMO trabalho já preparou: não baixa 5 GB de novo
    if prefer == "cheia" and mark.exists():
        done = json.loads(mark.read_text(encoding="utf-8"))
        db = SP.OUT_DIR / "nucleo.db"
        if db.exists() and done.get("bytes") == db.stat().st_size and done.get("pasta") == str(Path(".").resolve()):
            path, label = db, done["rotulo"]
            say("Base e artefatos já preparados neste trabalho.")
    if path is None and prefer == "cheia" and (os.getenv("HF_TOKEN") or "").strip():
        try:
            man = SP.fetch(dest_dir=SP.OUT_DIR, with_artifacts=True, **({"version": fixed} if fixed else {}))
            db = SP.OUT_DIR / "nucleo.db"
            if db.exists():
                path = db
                label = "cheia (trabalho.db)" if SP.WORK_GZ in (man.get("arquivos") or {}) else label
            tgz = SP.OUT_DIR / SP.ART_TGZ                # fotografia do Scout, cadastro do Transfermarkt e réguas
            if tgz.exists():
                staging = SP.OUT_DIR / "_artefatos"
                BN._extract_to_staging(tgz, staging)
                say(f"Artefatos no lugar: {BN._promote_artifacts(staging)} arquivos")
            if path is not None:
                mark.write_text(json.dumps({"rotulo": label, "bytes": path.stat().st_size,
                                            "pasta": str(Path(".").resolve())}), encoding="utf-8")
        except BaseException as e:                       # noqa: BLE001 — nunca imprime credencial: só o tipo do erro
            if fixed:
                raise SystemExit(f"A base {fixed} pedida não pôde ser aberta ({type(e).__name__}): medição cancelada, sem trocar de amostra.")
            say(f"Base cheia indisponível ({type(e).__name__}); usando a do site.")
            path = None
    if path is None:
        label = "reduzida do site (nucleo.db)"
        BN.ensure_site()                                 # baixa, confere, põe os artefatos no lugar e aponta o app
        path = Path(os.environ["TACTICAL_DB_PATH"])
    pin(path)
    return {"rotulo": label, "caminho": str(Path(path).resolve()), **identity(path), "cadastro": lake_tables()}


def check_app_base(info: Dict[str, Any]) -> None:
    """O arquivo que o APP abre (mesmo caminho de `get_service`) tem de ser o que o script preparou."""
    from scripts.fetch_db import ensure_database

    got = Path(ensure_database()).resolve()
    if got != Path(info["caminho"]).resolve():
        raise SystemExit(f"O app abriu OUTRA base ({got.name}, {got.stat().st_size / 1e6:.0f} MB) — medição cancelada.")


def _n(v: Any) -> str:
    return f"{int(v):,}".replace(",", ".")


def machine() -> str:
    """Processador e versões: a ordem dos empatados dependia deles (ver `src/scout/ordering.py`)."""
    import numpy as np
    import pandas as pd

    try:
        cpu = next(ln.split(":", 1)[1].strip() for ln in open("/proc/cpuinfo", encoding="utf-8")
                   if ln.startswith("model name"))
    except Exception:                                    # noqa: BLE001
        cpu = "?"
    return f"{cpu} · numpy {np.__version__} · pandas {pd.__version__}"


def banner(info: Dict[str, Any]) -> str:
    """Identidade da medição, para o registro e para o relatório: SHA, execução, base, períodos, contagens, máquina."""
    lake: List[str] = [f"{k} {_n(v)}" for k, v in (info.get("cadastro") or {}).items()]
    sha, run = os.environ.get("GITHUB_SHA", ""), os.environ.get("GITHUB_RUN_ID", "")
    return "\n".join([
        f"Base: **{info['rotulo']}** · {_n(info['mb'])} MB · {_n(info['partidas'])} partidas "
        f"({info['periodo_partidas'][0]} a {info['periodo_partidas'][1]}) · {_n(info['atuacoes'])} atuações com minutos em "
        f"{_n(info['partidas_com_atuacoes'])} partidas ({info['periodo_atuacoes'][0]} a {info['periodo_atuacoes'][1]}) · "
        f"{_n(info['nomes_de_jogador'])} nomes de jogador · {_n(info['linhas_de_escalacao'])} linhas de escalação",
        f"Cadastro no lugar: {', '.join(lake) if lake else 'nenhuma tabela (lacuna declarada)'}",
        f"Código: {sha[:7] or 'local'} · execução {run or 'local'} · {machine()}"])


def write_summary(text: str) -> None:
    dest = os.environ.get("GITHUB_STEP_SUMMARY")
    if dest:
        with open(dest, "a", encoding="utf-8") as fh:
            fh.write(text + "\n\n")
