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


def boot_log(msg: str) -> None:
    """Rodada 28f: uma linha no registro do servidor (Manage app → logs) a cada passo do início do site, com a memória
    usada e o disco livre — se o servidor cair, o registro mostra em que passo foi. Nunca escreve segredo."""
    try:
        import shutil

        free = shutil.disk_usage(".").free / 1e9
        rss = ""
        try:
            with open("/proc/self/status", encoding="ascii", errors="replace") as fh:
                for line in fh:
                    if line.startswith("VmRSS:"):
                        rss = f" · memória {int(line.split()[1]) / 1024:.0f} MB"
                        break
        except OSError:
            pass
        print(f"[site] {time.strftime('%H:%M:%S')} {msg}{rss} · disco livre {free:.1f} GB", flush=True)
    except Exception:
        pass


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
        # rodada 28: `with sqlite3.connect()` NÃO fecha a conexão (só faz commit) — no Windows o arquivo ficava preso e o
        # os.replace/unlink seguinte dava WinError 32. Fecha explicitamente.
        c = sqlite3.connect(f"file:{path.resolve()}?mode=ro", uri=True)
        try:
            n = int(c.execute("SELECT COUNT(*) FROM matches").fetchone()[0])
            uv = int(c.execute("PRAGMA user_version").fetchone()[0])
        finally:
            c.close()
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


_BOOT: dict = {"started": False, "done": False, "progress": 0.0, "msg": None, "error": None}
_BOOT_LOCK = __import__("threading").Lock()


def _boot_download(state: Optional[dict] = None) -> None:
    """Rodada 28s: o download da base roda numa THREAD do servidor, não dentro da tela de quem chegou primeiro.
    Antes: recarregar a página no meio interrompia o download (recomeçava do zero) e a 2ª aba encontrava a trava,
    seguia SEM base e marcava o site como pronto — o app ficava vazio até o servidor reiniciar.
    Revisão 28v: a thread escreve só no estado com que nasceu (`state`) — uma thread antiga que termina depois de um
    novo preparo não marca o novo como pronto."""
    _BOOT = state if state is not None else globals()["_BOOT"]   # noqa: N806 — mesmo nome, estado desta execução
    try:
        for _ in range(3):                             # trava de outro preparo (refresher): espera e tenta de novo
            msg = ensure_site(progress=lambda f: _BOOT.__setitem__("progress", float(f)), force_check=True)
            if active_db() is not None:
                _BOOT["msg"] = msg
                break
            time.sleep(20)
        else:
            _BOOT["error"] = "a base não ficou pronta (outro preparo em andamento ou download incompleto)"
    except Exception as exc:                           # noqa: BLE001 — a tela mostra e oferece tentar de novo
        # rodada 28v (TIL-OPS-088): o visitante vê só o tipo do erro e um CÓDIGO de incidente; a mensagem completa
        # (que pode ter caminho local ou endereço) vai só para o registro do servidor, com o mesmo código.
        inc = __import__("uuid").uuid4().hex[:8]
        _BOOT["error"] = f"falha ao preparar ({type(exc).__name__})"
        _BOOT["incident"] = inc
        try:                                       # o registro vem antes de "pronto" (finally): a tela e o log batem
            boot_log(f"falha no preparo da base [incidente {inc}]: {type(exc).__name__}: {exc}")
        except Exception:                          # noqa: BLE001 — registro nunca derruba o preparo
            pass
    finally:
        _BOOT["done"] = True


def _boot_start() -> None:
    with _BOOT_LOCK:
        if _BOOT["started"] and not _BOOT["done"]:
            return
        if _BOOT["started"] and _BOOT["done"] and not _BOOT["error"]:
            return
        _BOOT.update(started=True, done=False, progress=0.0, msg=None, error=None, incident=None)
        import threading

        threading.Thread(target=_boot_download, args=(_BOOT,), name="til-site-base", daemon=True).start()


# rodada 28v (TIL-OPS-088): rótulos FIXOS dos estados da base — o monitor do site (scripts/manter_site_acordado.py)
# reconhece a tela por eles, e o visitante nunca vê uma página quebrada sem explicação.
BASE_PREPARING = "⏳ Base em preparação"
BASE_UNAVAILABLE = "⚠️ Base indisponível no momento"


def boot_error_text() -> str:
    """Texto da tela quando o preparo falhou: estado claro, tipo do erro e código do incidente (o mesmo do registro
    do servidor). Sem caminho, endereço ou segredo."""
    inc = _BOOT.get("incident")
    tail = f" Código do incidente: {inc} (o mesmo aparece no registro do servidor)." if inc else ""
    return (f"{BASE_UNAVAILABLE}: não consegui preparar a base do laboratório — {_BOOT.get('error') or 'motivo desconhecido'}."
            f"{tail} Tente de novo em alguns minutos.")


def first_run_gate() -> None:
    """Chamado no topo do app: mostra uma barra enquanto baixa (só na 1ª abertura do servidor)."""
    if site_repo():                                    # rodada 27x: pacote do site (manifest) tem prioridade
        if _GATE.get("done"):
            return
        import streamlit as st

        if active_db() is not None:
            boot_log("abrindo o site")
            msg = boot_promote()                       # versão preparada pela thread: troca AGORA, no início
            try:                                       # rodada 28s: arquivo deixado por uma troca ao vivo sai aqui
                cur = _state().get("db")
                if cur:
                    _cleanup_old_versions({str(cur)})
            except Exception:                          # noqa: BLE001
                pass
            if msg:
                st.caption(msg)
            boot_log(f"base pronta ({msg or 'em dia'})")
            _GATE["done"] = True
            start_refresher()
            return
        if not _BOOT["started"]:
            boot_log("abrindo o site (sem base: baixando em segundo plano)")
        if not (_BOOT["done"] and _BOOT["error"]):    # revisão 28v: com erro, mostra o erro; só o botão tenta de novo
            _boot_start()                              # (antes recomeçava sozinho a cada recarga e o erro sumia)
        if _BOOT["done"] and active_db() is not None:
            boot_promote()                             # já foi promovida pela thread; só aponta o banco
            boot_log(f"base pronta ({_BOOT.get('msg') or 'baixada'})")
            _GATE["done"] = True
            start_refresher()
            st.rerun()
        if _BOOT["done"] and _BOOT["error"]:
            st.error(boot_error_text())
            if st.button("Tentar de novo", key="til_boot_retry"):
                _boot_start()
                st.rerun()
            st.stop()
        st.info(f"{BASE_PREPARING}: preparando a base de dados do laboratório (só na primeira abertura do servidor, "
                "1–3 min). Pode deixar esta aba aberta — recarregar ou abrir outra aba não atrapalha.")
        st.progress(min(1.0, max(0.0, float(_BOOT.get("progress") or 0.0))))
        time.sleep(1.5)
        st.rerun()
        return
    if not _secret("TIL_NUCLEO_URL") or (target_path().exists() and target_path().stat().st_size > 1_000_000):
        return
    import streamlit as st

    st.info(f"{BASE_PREPARING}: preparando a base de dados do laboratório (só na primeira abertura do servidor)…")
    bar = st.progress(0.0)
    msg = ensure_database(progress=lambda f: bar.progress(min(1.0, f)))
    if msg:
        st.caption(msg)


# ====================================================================== rodada 27x — PACOTE DO SITE (manifest)
# Ativo quando `TIL_SITE_REPO` (ou TIL_SITE=1, que usa o dataset padrão) está definido.
#
# Ordem da troca (revisão do ChatGPT #7430781534/#7430788944/#7430986411):
#   1. baixa TUDO o que mudou e confere o sha256 de cada arquivo;
#   2. a base vai para um ARQUIVO PRÓPRIO DA VERSÃO (`<base>_<versao>.db`, com o seu próprio -wal) e é validada;
#      os artefatos são extraídos numa pasta de preparação (`data/publicacao/_staging/<versao>`), conferindo caminho,
#      lista explícita e sha256 de cada arquivo contra o `_artefatos.json` de dentro do pacote;
#   3. o estado ganha `pendente` (nada do que o app usa mudou até aqui — falhou antes, nada muda);
#   4. PROMOÇÃO só ao iniciar o processo (antes de qualquer conexão): artefatos copiados da preparação, depois o estado
#      aponta para o arquivo da versão nova (ponteiro) e `TACTICAL_DB_PATH` passa a ser ele. Falha no meio: o estado
#      continua na versão anterior e o próximo início refaz a promoção a partir da preparação.
#   A thread de 6 h só prepara (passos 1–3); conexões abertas nunca têm o arquivo trocado por baixo nem o -wal apagado.
#   Arquivos de versões antigas são apagados no início seguinte. Uma trava de arquivo impede dois preparos ao mesmo tempo.
_GATE: dict = {}                                       # o que já aconteceu NESTE processo (promoção, portão)
SITE_STATE = Path("data/site_versao.json")
STAGING = Path("data/publicacao/_staging")
LOCK = Path("data/publicacao/site_refresh.lock")
LOCK_STALE_S = 2 * 3600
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


def _write_state(st_: dict) -> None:
    import json

    SITE_STATE.parent.mkdir(parents=True, exist_ok=True)
    tmp = SITE_STATE.with_name(SITE_STATE.name + ".tmp")
    tmp.write_text(json.dumps(st_, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, SITE_STATE)                       # estado nunca fica pela metade


def _site_base() -> Path:
    """Caminho configurado (antes de o ponteiro mudar `TACTICAL_DB_PATH`)."""
    return Path(os.getenv("TIL_SITE_DB_BASE") or target_path())


def version_db_path(versao: str) -> Path:
    base = _site_base()
    safe = "".join(ch for ch in str(versao) if ch.isalnum()) or "v"
    return base.with_name(f"{base.stem}_{safe}{base.suffix or '.db'}")


def active_db() -> Optional[Path]:
    d = _state().get("db")
    p = Path(d) if d else None
    return p if p is not None and p.is_file() and p.stat().st_size > MIN_DB_BYTES else None


def _pointer_db() -> Optional[Path]:
    d = _state().get("db")
    return Path(d) if d and Path(d).is_file() else None


def apply_pointer() -> Optional[Path]:
    """Faz o app abrir o arquivo da versão ativa. Chamar ANTES de qualquer conexão com o banco."""
    p = _pointer_db()
    if p is None:
        return None
    os.environ.setdefault("TIL_SITE_DB_BASE", str(target_path()))
    os.environ["TACTICAL_DB_PATH"] = str(p)
    return p


class _Lock:
    """Trava de arquivo: um preparo por servidor. Trava velha (> 2 h, processo morto) é retomada."""

    def __init__(self, path: Path = None):
        self.path, self.ok = path or LOCK, False

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            if self.path.exists() and (time.time() - self.path.stat().st_mtime > LOCK_STALE_S or self._dead_owner()):
                self.path.unlink(missing_ok=True)
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode())
            os.close(fd)
            self.ok = True
        except FileExistsError:
            self.ok = False
        return self

    def _dead_owner(self) -> bool:
        """Rodada 28s: trava deixada por um processo que já morreu (servidor reiniciado no meio do download) é
        retomada na hora — antes o site ficava até 2 h sem conseguir baixar a base."""
        try:
            pid = int(self.path.read_text().strip() or 0)
        except (OSError, ValueError):
            return False
        if not pid or pid == os.getpid() or os.name == "nt":   # no Windows os.kill(pid, 0) ENCERRA o processo
            return False
        try:
            os.kill(pid, 0)
            return False
        except ProcessLookupError:
            return True
        except Exception:                              # noqa: BLE001 — sem permissão = vivo
            return False

    def __exit__(self, *a):
        if self.ok:
            self.path.unlink(missing_ok=True)
        return False


def _extract_to_staging(tgz: Path, dest: Path) -> dict:
    """Extrai TODO o pacote de artefatos para a preparação, ou nada. Recusa o pacote inteiro se: faltar a lista interna,
    algum membro não for arquivo comum, sair do projeto, não estiver na lista explícita, não estiver na lista interna,
    o sha256 não conferir, ou um arquivo da lista interna não vier."""
    import json
    import shutil
    import tarfile

    from src.tools import site_pacote as SP
    from src.tools.hf_http import sha256_file

    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    root = dest.resolve()
    try:
        with tarfile.open(tgz, "r:gz") as tf:
            members = tf.getmembers()
            inner_m = next((m for m in members if m.name == SP.INNER_MANIFEST and m.isfile()), None)
            if inner_m is None:
                raise RuntimeError("pacote de artefatos sem a lista interna (_artefatos.json) — recusado")
            inner = json.loads(tf.extractfile(inner_m).read().decode("utf-8"))
            seen = set()
            for m in members:
                if m.name == SP.INNER_MANIFEST:
                    continue
                name = m.name.replace("\\", "/")
                target = (root / name).resolve()
                if not m.isfile() or root not in target.parents or name.startswith("/") or ".." in name.split("/"):
                    raise RuntimeError(f"membro inválido no pacote ({name!r}) — recusado")
                if not SP.is_allowed(name, "B"):
                    raise RuntimeError(f"arquivo fora da lista explícita ({name}) — recusado")
                if name not in inner:
                    raise RuntimeError(f"arquivo fora da lista interna ({name}) — recusado")
                target.parent.mkdir(parents=True, exist_ok=True)
                with tf.extractfile(m) as src, open(target, "wb") as out:
                    shutil.copyfileobj(src, out)
                if sha256_file(target) != inner[name]:
                    raise RuntimeError(f"{name}: sha256 não confere — recusado")
                seen.add(name)
            missing = set(inner) - seen
            if missing:
                raise RuntimeError(f"faltam {len(missing)} arquivo(s) da lista interna — recusado")
    except Exception:
        shutil.rmtree(dest, ignore_errors=True)
        raise
    (dest / ".pronto").write_text("ok", encoding="utf-8")
    return inner


def _promote_artifacts(staging: Path) -> int:
    """Copia a preparação para o projeto (cada arquivo: cópia temporária + os.replace). A preparação só é apagada depois
    que o estado aponta para a versão nova — se cair no meio, o próximo início copia tudo de novo."""
    import shutil

    if not (staging / ".pronto").exists():
        raise RuntimeError("preparação incompleta — nada promovido")
    n = 0
    for p in sorted(staging.rglob("*")):
        if not p.is_file() or p.name == ".pronto":
            continue
        rel = p.relative_to(staging)
        target = Path(".") / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_name(target.name + ".novo")
        shutil.copyfile(p, tmp)
        os.replace(tmp, target)
        n += 1
    return n


def _cleanup_old_versions(keep: set) -> None:
    base = _site_base()
    for p in base.parent.glob(f"{base.stem}_*{base.suffix or '.db'}*"):
        core = Path(str(p).replace("-wal", "").replace("-shm", ""))
        if str(core) not in keep:
            try:
                p.unlink()
            except OSError:
                pass                                   # ainda aberto (Windows): fica para o próximo início


def promote_pending(keep_also: Optional[set] = None) -> Optional[str]:
    """Passo 4 — ao iniciar o processo, antes de qualquer conexão com o banco (ou ao vivo com o site parado,
    `live_promote`, mantendo o arquivo anterior até o próximo início)."""
    import shutil

    st_ = _state()
    pend = st_.get("pendente")
    if not pend:
        return None
    db = Path(pend.get("db") or "")
    if not db.is_file():                               # validado no preparo (validate_sqlite)
        st_.pop("pendente", None)
        _write_state(st_)
        return None
    staging = Path(pend["staging"]) if pend.get("staging") else None
    n = _promote_artifacts(staging) if staging else 0
    for old in Path("data/processed").glob("catalogo_*.parquet"):   # cópia do catálogo da base velha
        old.unlink(missing_ok=True)
    new = {k: v for k, v in st_.items() if k != "pendente"}
    new.update({k: pend[k] for k in ("versao", "criado_em", "partidas", "ultimo_jogo_com_placar", "sha", "db",
                                     "atualizado_em_base", "atualizado_em_scout") if k in pend})
    new["promovido_em"] = time.time()
    _write_state(new)                                  # o ponteiro muda AQUI, de uma vez
    if staging:
        shutil.rmtree(staging, ignore_errors=True)
    apply_pointer()
    _cleanup_old_versions({str(db)} | set(keep_also or ()))
    try:
        from src.data_hub.db import DataHubDB

        getattr(DataHubDB, "catalog_reset", lambda: None)()
    except Exception:
        pass
    return f"base do site atualizada para a versão {new.get('versao')}" + (f" ({n} artefatos)" if n else "")


def boot_promote() -> Optional[str]:
    """Promove a versão preparada UMA vez por processo (no início, antes de qualquer conexão) e aponta o banco."""
    if _GATE.get("promoted"):
        apply_pointer()
        return None
    _GATE["promoted"] = True
    msg = promote_pending()
    apply_pointer()
    return msg


def ensure_site(progress=None, force_check: bool = False, live: bool = False) -> Optional[str]:
    """Prepara a versão publicada e (se `live` for False, isto é, no início do processo) promove.
    Devolve uma frase curta do que fez (ou None se já estava em dia)."""
    repo = site_repo()
    if not repo:
        return None
    with _Lock() as lk:
        if not lk.ok:
            return None                                # outro preparo em andamento neste servidor
        msg = _prepare(repo, progress, force_check)
        if live or _GATE.get("promoted"):
            return msg                                 # já houve o início deste processo: só prepara
        done = boot_promote()
        return done or msg


def _prepare(repo: str, progress, force_check: bool) -> Optional[str]:
    import json

    from src.tools import site_pacote as SP
    from src.tools.hf_http import HFRepo, sha256_file

    st_ = _state()
    have_db = active_db() is not None
    if have_db and not force_check and time.time() - float(st_.get("checado_em") or 0) < CHECK_EVERY_S:
        return None
    r = HFRepo(repo)
    man = json.loads(r.read_text(f"{SP.PREFIX}/{SP.MANIFEST}"))
    versao = str(man.get("versao") or "")
    from src.data_hub import license_policy as lic

    if lic.site_profile() == lic.PROFILE_PUBLIC and str(man.get("perfil") or "B").upper() != lic.PROFILE_PUBLIC:
        # rodada 27y (licenças): site PÚBLICO nunca instala um pacote do perfil privado (FotMob/ESPN/Transfermarkt)
        raise RuntimeError("este site está no perfil PÚBLICO, mas o pacote publicado é do perfil privado — "
                           "nada foi instalado (publique com --perfil A ou mude TIL_SITE_PERFIL)")
    cur = (st_.get("pendente") or {}).get("versao") or st_.get("versao")
    if have_db and cur and versao < str(cur):
        # nunca volta para uma versão MAIS ANTIGA sozinho (rollback é decisão do dono: recolocar o manifest antigo
        # no dataset E apagar data/site_versao.json)
        return f"o site publicado ({versao}) é mais antigo que a base daqui ({cur}) — mantive a atual"
    files = {k: v for k, v in (man.get("arquivos") or {}).items() if k in SP.SITE_FILES}   # 28f: base cheia fica fora
    known = (st_.get("pendente") or {}).get("sha") or st_.get("sha") or {}
    todo = [n for n, info in files.items() if not (have_db and known.get(n) == info.get("sha256"))]
    if not todo:
        st_["checado_em"] = time.time()
        _write_state(st_)
        return None
    work = Path("data/publicacao/_baixando")
    work.mkdir(parents=True, exist_ok=True)
    got = {}
    db_new = Path((st_.get("db") or "")) if SP.DB_GZ not in todo else version_db_path(versao)
    staging = None
    boot_log(f"versão {versao}: baixando {', '.join(todo)}")
    try:
        if SP.DB_GZ in todo:                           # 1a. base: baixa e descompacta NO CAMINHO (rodada 28f)
            info = files[SP.DB_GZ]
            db_new.parent.mkdir(parents=True, exist_ok=True)
            tmp = db_new.with_name(db_new.name + ".novo")
            try:
                got_db = r.download_gunzip(f"{SP.PREFIX}/{SP.DB_GZ}", tmp,
                                           progress=(lambda d, t: progress(d / t)) if progress else None)
                if got_db["sha256"] != info.get("sha256"):
                    raise RuntimeError(f"{SP.DB_GZ}: o arquivo baixado não confere (sha256) — mantive a base anterior")
                if info.get("sha256_descompactado") and got_db["sha256_descompactado"] != info["sha256_descompactado"]:
                    raise RuntimeError("o banco aberto não confere (sha256) — mantive a base anterior")
                boot_log(f"base baixada e aberta ({got_db['bytes_descompactado'] / 1e6:.0f} MB)")
                validate_sqlite(tmp, {"partidas": man.get("partidas"), "user_version": info.get("user_version"),
                                      "bytes_descompactado": info.get("bytes_descompactado")})
                os.replace(tmp, db_new)                # arquivo NOVO: ninguém tem conexão aberta nele
            finally:
                tmp.unlink(missing_ok=True)
        for name in todo:                              # 1b. demais arquivos (artefatos): baixa e confere
            if name == SP.DB_GZ:
                continue
            p = r.download(f"{SP.PREFIX}/{name}", work / name)
            if sha256_file(p) != files[name].get("sha256"):
                raise RuntimeError(f"{name}: o arquivo baixado não confere (sha256) — mantive a base anterior")
            got[name] = p
        if SP.ART_TGZ in got:                          # 2b. artefatos na preparação, conferidos um a um
            staging = STAGING / ("".join(ch for ch in versao if ch.isalnum()) or "v")
            _extract_to_staging(got[SP.ART_TGZ], staging)
            boot_log("artefatos (Scout, réguas, modelos) conferidos")
    except BaseException:
        if SP.DB_GZ in todo and db_new.exists() and str(db_new) != str(st_.get("db") or ""):
            db_new.unlink(missing_ok=True)             # base nova sem o resto: não fica ocupando espaço
        raise
    finally:
        for p in got.values():
            p.unlink(missing_ok=True)
        for p in work.glob("*.baixando"):
            p.unlink(missing_ok=True)
    st_["pendente"] = {"versao": versao, "criado_em": man.get("criado_em"), "partidas": man.get("partidas"),
                       "ultimo_jogo_com_placar": man.get("ultimo_jogo_com_placar"), "db": str(db_new),
                       "staging": str(staging) if staging else None,
                       "atualizado_em_base": man.get("atualizado_em_base") or man.get("criado_em"),
                       "atualizado_em_scout": man.get("atualizado_em_scout"),
                       "sha": {k: v.get("sha256") for k, v in files.items()}}
    st_["checado_em"] = time.time()
    _write_state(st_)                                  # 3. pendente (o app ainda usa a versão anterior)
    return f"versão {versao} preparada ({', '.join(todo)})"


_REFRESHER = {"on": False}


LIVE_IDLE_S = int(os.getenv("TIL_SITE_TROCA_PARADO_S", "900"))


def live_promote(idle_s: Optional[int] = None) -> Optional[str]:
    """Rodada 28s: com o site sempre acordado (visita automática), o processo quase nunca reinicia — a versão nova
    preparada pelo robô diário ficaria esperando para sempre. Troca AO VIVO quando ninguém usa o site há `idle_s`:
    artefatos copiados, ponteiro na versão nova, conexões livres fechadas, catálogo e caches da tela limpos. O arquivo
    anterior FICA no disco (alguma consulta antiga ainda pode estar lendo) e sai no próximo início."""
    st_ = _state()
    if not st_.get("pendente"):
        return None
    try:
        from src.data_hub import activity

        if activity.ui_active(LIVE_IDLE_S if idle_s is None else idle_s):
            return None
    except Exception:                                  # noqa: BLE001
        return None
    old = st_.get("db")
    msg = promote_pending(keep_also={str(old)} if old else None)
    try:
        from src.data_hub import db as D

        D.close_pool()
        with D.DataHubDB._CAT.setdefault("__lock__", {"l": __import__("threading").Lock()})["l"]:
            for k in [k for k in D.DataHubDB._CAT if k != "__lock__"]:
                D.DataHubDB._CAT.pop(k, None)
    except Exception:                                  # noqa: BLE001
        pass
    try:
        import streamlit as st

        st.cache_data.clear()
        st.cache_resource.clear()
    except Exception:                                  # noqa: BLE001
        pass
    boot_log(f"troca ao vivo: {msg or 'nada pendente'}")
    return msg


def start_refresher() -> None:
    """Thread que confere a versão nova a cada 6 h (só no site) e troca ao vivo com o site parado."""
    if _REFRESHER["on"] or not site_repo():
        return
    import threading

    _REFRESHER["on"] = True

    def loop():
        last = time.time()
        while True:
            time.sleep(600)
            try:
                if time.time() - last >= max(600, CHECK_EVERY_S):
                    last = time.time()
                    ensure_site(force_check=True, live=True)   # só prepara; a troca é com o site parado
                with _Lock() as lk:
                    if lk.ok:
                        live_promote()
            except Exception:
                pass

    threading.Thread(target=loop, name="til-site-refresh", daemon=True).start()


def prefetch() -> None:
    """Rodada 28s: começa a baixar a base na thread do servidor. Rodada 28u (TIL-SEC-044, PR #44): só é chamada DEPOIS
    da senha — visita sem login (nem o robô que mantém o site acordado) não dispara download nem preparo da base."""
    try:
        if site_repo() and not _GATE.get("done") and active_db() is None:
            _boot_start()
    except Exception:                                  # noqa: BLE001
        pass


def site_status() -> dict:
    """Versão ativa, datas da base e do Scout e se há versão nova esperando o próximo início."""
    if not site_repo():
        return {}
    st_ = _state()
    return {"versao": st_.get("versao"), "atualizado_em_base": st_.get("atualizado_em_base"),
            "atualizado_em_scout": st_.get("atualizado_em_scout"),
            "pendente": (st_.get("pendente") or {}).get("versao")}
