"""
Rodada 22 — no SERVIDOR (ex.: Streamlit Community Cloud), baixa a base núcleo na primeira abertura.

Ativa só quando existe `TIL_NUCLEO_URL` (variável de ambiente ou `st.secrets`) e o banco ainda não está no disco.
Se o arquivo for privado (recomendado — ver licenças no plano), `HF_TOKEN` vai como cabeçalho de autorização.
O token nunca é impresso nem registrado. No PC do usuário nada disso roda (a variável não existe lá).
"""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Optional


def _secret(name: str) -> str:
    v = os.getenv(name, "")
    if v:
        return v
    try:
        import streamlit as st

        return str(st.secrets.get(name, "") or "")
    except Exception:
        return ""


def target_path() -> Path:
    from src.data_hub.db import DEFAULT_DB

    return Path(os.getenv("TACTICAL_DB_PATH") or os.getenv("DATABASE_PATH") or DEFAULT_DB)


MIN_DB_BYTES = 1_000_000          # base menor que isso = download incompleto (baixa de novo)
SQLITE_MAGIC = b"SQLite format 3\x00"
GZIP_MAGIC = b"\x1f\x8b"


def validate_sqlite(path: Path, expect: Optional[dict] = None) -> None:
    """Checagem RÁPIDA antes de qualquer troca (a integral — PRAGMA quick_check — roda na PUBLICAÇÃO, em
    site_pacote.build): cabeçalho do SQLite, abre só leitura, tabela `matches` com partidas e, se o manifest disser,
    o mesmo nº de partidas, o mesmo tamanho aberto e a mesma versão de esquema. Falhou → RuntimeError (nada é trocado)."""
    import sqlite3

    path = Path(path)
    with open(path, "rb") as fh:
        head = fh.read(16)
    if head != SQLITE_MAGIC:
        kind = "HTML" if head.lstrip().startswith(b"<") else ("gzip" if head[:2] == GZIP_MAGIC else "desconhecido")
        raise RuntimeError(f"o arquivo recebido não é um banco SQLite ({kind}) — mantive a base anterior")
    expect = expect or {}
    if expect.get("bytes_descompactado") and path.stat().st_size != int(expect["bytes_descompactado"]):
        raise RuntimeError("o banco aberto não tem o tamanho do manifest — mantive a base anterior")
    try:
        with sqlite3.connect(f"file:{path.resolve()}?mode=ro", uri=True) as c:
            n = int(c.execute("SELECT COUNT(*) FROM matches").fetchone()[0])
            uv = int(c.execute("PRAGMA user_version").fetchone()[0])
    except sqlite3.Error as exc:
        raise RuntimeError(f"o banco recebido está corrompido ({type(exc).__name__}) — mantive a base anterior")
    if n <= 0:
        raise RuntimeError("o banco recebido não tem partidas — mantive a base anterior")
    if expect.get("partidas") is not None and n != int(expect["partidas"]):
        raise RuntimeError("o banco recebido não tem as partidas do manifest — mantive a base anterior")
    if expect.get("user_version") is not None and uv != int(expect["user_version"]):
        raise RuntimeError("versão de esquema diferente do manifest — mantive a base anterior")


def _gunzip_to(src: Path, dst: Path) -> None:
    import gzip
    import shutil

    try:
        with gzip.open(src, "rb") as a, open(dst, "wb") as b:
            shutil.copyfileobj(a, b, 1 << 22)
    except (OSError, EOFError) as exc:                  # gzip truncado ou inválido
        Path(dst).unlink(missing_ok=True)
        raise RuntimeError(f"arquivo compactado incompleto ou inválido ({type(exc).__name__}) — mantive a base anterior")


def ensure_database(progress=None) -> Optional[str]:
    """Caminho ANTIGO (`TIL_NUCLEO_URL`), agora com o MESMO contrato do pacote do site: baixa para `.baixando`, se vier
    gzip descompacta por streaming para `.partial`, valida o SQLite e só então troca (os.replace). Só roda se não houver
    base válida no disco — nunca substitui uma base existente."""
    url = _secret("TIL_NUCLEO_URL")
    if not url:
        return None
    dest = target_path()
    if dest.exists() and dest.stat().st_size > MIN_DB_BYTES:
        return None
    import httpx

    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".baixando")
    part = dest.with_name(dest.name + ".partial")
    headers = {"User-Agent": "tactical-lab"}
    tok = _secret("HF_TOKEN")
    if tok:
        headers["Authorization"] = "Bearer " + tok
    t0, done = time.time(), 0
    try:
        with httpx.stream("GET", url, headers=headers, follow_redirects=True, timeout=60) as r:
            if r.status_code != 200:
                return f"não consegui baixar a base núcleo (HTTP {r.status_code})"
            total = int(r.headers.get("content-length") or 0)
            with open(tmp, "wb") as fh:
                for chunk in r.iter_bytes(1 << 20):
                    fh.write(chunk)
                    done += len(chunk)
                    if progress and total:
                        progress(done / total)
        with open(tmp, "rb") as fh:
            gz = fh.read(2) == GZIP_MAGIC
        if gz:
            _gunzip_to(tmp, part)
            tmp.unlink(missing_ok=True)
        else:
            os.replace(tmp, part)
        validate_sqlite(part)
        os.replace(part, dest)
    finally:
        tmp.unlink(missing_ok=True)
        part.unlink(missing_ok=True)
    return f"base núcleo baixada ({done / 1e9:.2f} GB em {time.time() - t0:.0f} s)"


def first_run_gate() -> None:
    """Chamado no topo do app: mostra uma barra enquanto baixa (só na 1ª abertura do servidor)."""
    if site_repo():                                    # rodada 27x: pacote do site (manifest) tem prioridade
        dest = target_path()
        if not (dest.exists() and dest.stat().st_size > 1_000_000):
            import streamlit as st

            st.info("Preparando a base de dados do laboratório (só na primeira abertura do servidor)…")
            bar = st.progress(0.0)
            msg = ensure_site(progress=lambda f: bar.progress(min(1.0, f)))
            if msg:
                st.caption(msg)
        start_refresher()
        return
    if not _secret("TIL_NUCLEO_URL") or (target_path().exists() and target_path().stat().st_size > 1_000_000):
        return
    import streamlit as st

    st.info("Preparando a base de dados do laboratório (só na primeira abertura do servidor)…")
    bar = st.progress(0.0)
    msg = ensure_database(progress=lambda f: bar.progress(min(1.0, f)))
    if msg:
        st.caption(msg)


# ====================================================================== rodada 27x — PACOTE DO SITE (manifest)
# Ativo quando `TIL_SITE_REPO` (ou TIL_SITE=1, que usa o dataset padrão) está definido. Baixa `site/manifest.json`, depois
# a base e os artefatos que mudaram (sha256 conferido), descompacta e grava a versão em data/site_versao.json. Uma
# thread confere a cada 6 h se há versão nova e troca a base sozinha (a troca é atômica: os.replace).
SITE_STATE = Path("data/site_versao.json")
CHECK_EVERY_S = int(os.getenv("TIL_SITE_CHECAR_S", str(6 * 3600)))


def site_repo() -> str:
    repo = _secret("TIL_SITE_REPO")
    if repo:
        return repo
    if _secret("TIL_SITE").strip().lower() in ("1", "true", "sim"):
        from src.tools.site_pacote import REPO_DEFAULT

        return REPO_DEFAULT
    return ""


def _state() -> dict:
    try:
        import json

        return json.loads(SITE_STATE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def ensure_site(progress=None, force_check: bool = False) -> Optional[str]:
    """Garante a base e os artefatos do site. Devolve uma frase curta do que fez (ou None se já estava em dia)."""
    import gzip
    import json
    import shutil
    import tarfile

    repo = site_repo()
    if not repo:
        return None
    from src.tools import site_pacote as SP
    from src.tools.hf_http import HFRepo, sha256_file

    st_ = _state()
    dest = target_path()
    have_db = dest.exists() and dest.stat().st_size > MIN_DB_BYTES
    if have_db and not force_check and time.time() - float(st_.get("checado_em") or 0) < CHECK_EVERY_S:
        return None
    r = HFRepo(repo)
    man = json.loads(r.read_text(f"{SP.PREFIX}/{SP.MANIFEST}"))
    if have_db and st_.get("versao") and str(man.get("versao") or "") < str(st_["versao"]):
        # nunca volta para uma versão MAIS ANTIGA sozinho (rollback é decisão do dono: recolocar o manifest antigo
        # no dataset E apagar data/site_versao.json)
        return f"o site publicado ({man.get('versao')}) é mais antigo que a base daqui ({st_['versao']}) — mantive a atual"
    done = []
    work = Path("data/publicacao/_baixando")
    work.mkdir(parents=True, exist_ok=True)
    files = man.get("arquivos") or {}
    for name, info in files.items():
        if have_db and (st_.get("sha") or {}).get(name) == info.get("sha256"):
            continue
        p = r.download(f"{SP.PREFIX}/{name}", work / name,
                       progress=(lambda d, t: progress(d / t)) if (progress and name == SP.DB_GZ) else None)
        if sha256_file(p) != info.get("sha256"):
            p.unlink(missing_ok=True)
            raise RuntimeError(f"{name}: o arquivo baixado não confere (sha256) — mantive a base anterior")
        if name == SP.DB_GZ:
            dest.parent.mkdir(parents=True, exist_ok=True)
            tmp = dest.with_name(dest.name + ".novo")
            try:
                _gunzip_to(p, tmp)
                if info.get("sha256_descompactado") and sha256_file(tmp) != info["sha256_descompactado"]:
                    raise RuntimeError("o banco aberto não confere (sha256) — mantive a base anterior")
                validate_sqlite(tmp, {"partidas": man.get("partidas"), "user_version": info.get("user_version"),
                                      "bytes_descompactado": info.get("bytes_descompactado")})
            except Exception:
                tmp.unlink(missing_ok=True)
                p.unlink(missing_ok=True)
                raise
            os.replace(tmp, dest)                    # conexões abertas seguem na base antiga até fechar
            for side in (dest.with_name(dest.name + "-wal"), dest.with_name(dest.name + "-shm")):
                side.unlink(missing_ok=True)
            for old in Path("data/processed").glob("catalogo_*.parquet"):   # cópia do catálogo da base velha
                old.unlink(missing_ok=True)
        elif name == SP.ART_TGZ:
            root = Path(".").resolve()
            with tarfile.open(p, "r:gz") as tf:
                for m in tf.getmembers():           # extração segura: só arquivos comuns dentro do projeto
                    target = (root / m.name).resolve()
                    if not m.isfile() or root not in target.parents:
                        continue
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with tf.extractfile(m) as src, open(target, "wb") as out:
                        shutil.copyfileobj(src, out)
        p.unlink(missing_ok=True)
        done.append(name)
    st_ = {"versao": man.get("versao"), "criado_em": man.get("criado_em"), "partidas": man.get("partidas"),
           "ultimo_jogo_com_placar": man.get("ultimo_jogo_com_placar"), "checado_em": time.time(),
           "sha": {k: v.get("sha256") for k, v in files.items()}}
    SITE_STATE.parent.mkdir(parents=True, exist_ok=True)
    SITE_STATE.write_text(json.dumps(st_, ensure_ascii=False), encoding="utf-8")
    if done:
        try:                                         # base nova → o catálogo em memória é relido
            from src.data_hub.db import DataHubDB

            getattr(DataHubDB, "catalog_reset", lambda: None)()
        except Exception:
            pass
        return f"base do site atualizada para a versão {man.get('versao')} ({', '.join(done)})"
    return None


_REFRESHER = {"on": False}


def start_refresher() -> None:
    """Thread que confere a versão nova a cada 6 h (só no site)."""
    if _REFRESHER["on"] or not site_repo():
        return
    import threading

    _REFRESHER["on"] = True

    def loop():
        while True:
            time.sleep(max(600, CHECK_EVERY_S))
            try:
                ensure_site(force_check=True)
            except Exception:
                pass

    threading.Thread(target=loop, name="til-site-refresh", daemon=True).start()


def site_status() -> dict:
    return _state() if site_repo() else {}
