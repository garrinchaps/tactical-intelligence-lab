"""
Rodada 27x — cliente MÍNIMO do Hugging Face Hub por HTTP (httpx), sem `huggingface_hub`.

Por quê: `huggingface_hub` puxa a biblioteca de YAML, proibida no projeto. Aqui só o necessário para o site:

  * listar arquivos de um repositório (dataset privado);
  * baixar um arquivo (com o token no cabeçalho — nunca impresso);
  * enviar arquivos num commit: arquivos pequenos vão em base64; grandes pelo protocolo LFS (envio simples ou em
    partes, quando o servidor pede), como o cliente oficial faz.

O token vem de `HF_TOKEN` (ambiente ou Secrets do Streamlit). Nenhuma função imprime ou registra o token.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import time
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional

ENDPOINT = os.getenv("HF_ENDPOINT", "https://huggingface.co").rstrip("/")
SMALL = 5 * 1024 * 1024            # texto até 5 MB vai direto no commit (base64)
TEXT_SUFFIXES = (".json", ".md", ".txt", ".csv")


class HFError(RuntimeError):
    pass


def token() -> str:
    v = os.getenv("HF_TOKEN", "")
    if v:
        return "".join(ch for ch in v if ch > " ")        # tira espaço/quebra/caractere de controle colado junto
    try:
        import streamlit as st

        return str(st.secrets.get("HF_TOKEN", "") or "").strip()
    except Exception:
        return ""


def sha256_file(path: Path, chunk: int = 1 << 22) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for b in iter(lambda: fh.read(chunk), b""):
            h.update(b)
    return h.hexdigest()


class HFRepo:
    def __init__(self, repo: str, tok: Optional[str] = None, kind: str = "dataset", revision: str = "main",
                 client=None):
        if "/" not in repo:
            raise HFError("repositório deve ser 'usuario/nome'")
        self.repo, self.kind, self.rev = repo, kind, revision
        self._tok = tok if tok is not None else token()
        import httpx

        self.http = client or httpx.Client(timeout=httpx.Timeout(60, read=300), follow_redirects=True,
                                           headers={"User-Agent": "tactical-lab-site/1"})

    # ------------------------------------------------------------------ básicos
    @property
    def _plural(self) -> str:
        return {"dataset": "datasets", "model": "models", "space": "spaces"}[self.kind]

    def _auth(self, extra: Optional[dict] = None) -> dict:
        h = dict(extra or {})
        if self._tok:
            h["Authorization"] = "Bearer " + self._tok
        return h

    def _check(self, r, what: str):
        if r.status_code >= 400:
            # nunca ecoa os cabeçalhos do PEDIDO (têm o token); da resposta só os de erro do HF, que explicam o motivo
            # quando o corpo vem vazio (rodada 28d: "LFS batch: HTTP 400 ''" não dizia nada)
            raise HFError(f"{what}: HTTP {r.status_code} {_why(r)}")
        return r

    # ------------------------------------------------------------------ conferência antes de enviar
    def whoami(self) -> dict:
        """Conta dona do token e se ele pode gravar. Nunca devolve o token."""
        t = self._tok or ""
        bad_fmt = HFError(f"o token recebido não tem o formato do Hugging Face (chegaram {len(t)} caracteres; ele "
                          "começa com 'hf_' e tem ~37). No PowerShell, Ctrl+V na caixa de senha não cola: copie o token "
                          "e só aperte Enter, ou cole com o botão direito do mouse.")
        try:
            r = self.http.get(f"{ENDPOINT}/api/whoami-v2", headers=self._auth())
        except Exception:
            if not t.startswith("hf_") or len(t) < 30:
                raise bad_fmt
            raise
        if r.status_code in (400, 401) and (not t.startswith("hf_") or len(t) < 30):
            raise bad_fmt
        if r.status_code == 404:                 # espelho/servidor sem essa rota: não dá para conferir a conta
            return {}
        if r.status_code in (400, 401):
            raise HFError("o token do Hugging Face foi recusado (colado errado, apagado ou vencido). Crie outro em "
                          "huggingface.co → Settings → Access Tokens, tipo 'Write'.")
        self._check(r, "conferir o token")
        j = r.json() or {}
        tok = ((j.get("auth") or {}).get("accessToken") or {})
        orgs = [o.get("name") for o in (j.get("orgs") or []) if o.get("name")]
        return {"conta": j.get("name") or "", "organizacoes": orgs, "tipo": tok.get("role") or "",
                "permissoes": tok.get("fineGrained") or {}}

    def preflight(self, log: Callable[[str], None] = print) -> dict:
        """Confere token, dono e repositório ANTES de gastar minutos enviando. Mensagens em português."""
        who = self.whoami()
        if not who:
            log("  (este servidor não informa a conta do token; seguindo sem conferir)")
            return {}
        owner = self.repo.split("/", 1)[0]
        log(f"  token da conta '{who['conta']}' (tipo {who['tipo'] or '?'})")
        if who["tipo"] == "read":
            raise HFError("o token é só de LEITURA. Para publicar crie um token do tipo 'Write' "
                          "(o de leitura fica para o Streamlit).")
        if owner not in [who["conta"], *who["organizacoes"]]:
            raise HFError(f"o repositório é de '{owner}', mas o token é da conta '{who['conta']}'. Rode com "
                          f"-Repo \"{who['conta']}/{self.repo.split('/', 1)[1]}\" ou use um token da conta '{owner}'.")
        r = self.http.get(f"{ENDPOINT}/api/{self._plural}/{self.repo}", headers=self._auth())
        if r.status_code in (401, 404):
            raise HFError(f"o dataset '{self.repo}' não existe (ou o token não enxerga). Crie em huggingface.co → "
                          f"New Dataset, nome exatamente '{self.repo.split('/', 1)[1]}', Private.")
        self._check(r, "conferir o repositório")
        info = r.json() or {}
        log(f"  dataset '{self.repo}' encontrado ({'privado' if info.get('private') else 'PÚBLICO'})")
        return {**who, "privado": bool(info.get("private"))}

    def resolve_url(self, path: str) -> str:
        pre = "" if self.kind == "model" else f"{self._plural}/"
        return f"{ENDPOINT}/{pre}{self.repo}/resolve/{self.rev}/{path}"

    # ------------------------------------------------------------------ leitura
    def list_files(self, prefix: str = "") -> List[dict]:
        url = f"{ENDPOINT}/api/{self._plural}/{self.repo}/tree/{self.rev}"
        if prefix:
            url += "/" + prefix.strip("/")
        r = self._check(self.http.get(url, params={"recursive": "1"}, headers=self._auth()), "listar arquivos")
        return [x for x in r.json() if x.get("type") == "file"]

    def revisions(self, pages: int = 3) -> List[str]:
        """Os envios guardados no histórico do repositório, do mais novo ao mais antigo."""
        out: List[str] = []
        for k in range(pages):
            r = self._check(self.http.get(f"{ENDPOINT}/api/{self._plural}/{self.repo}/commits/main", params={"p": k}, headers=self._auth()),
                            "ler o histórico")
            got = [x["id"] for x in r.json() or [] if x.get("id")]
            out += got
            if not got:
                break
        return out

    def read_text(self, path: str) -> str:
        r = self._check(self.http.get(self.resolve_url(path), headers=self._auth()), f"ler {path}")
        return r.text

    def download(self, path: str, dest: Path, progress: Optional[Callable[[int, int], None]] = None) -> Path:
        dest = Path(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_name(dest.name + ".baixando")
        with self.http.stream("GET", self.resolve_url(path), headers=self._auth()) as r:
            if r.status_code >= 400:
                r.read()
                self._check(r, f"baixar {path}")
            total, done = int(r.headers.get("content-length") or 0), 0
            with open(tmp, "wb") as fh:
                for chunk in r.iter_bytes(1 << 20):
                    fh.write(chunk)
                    done += len(chunk)
                    if progress:
                        progress(done, total)
        os.replace(tmp, dest)
        return dest

    def download_gunzip(self, path: str, dest: Path, progress: Optional[Callable[[int, int], None]] = None) -> dict:
        """Rodada 28f: baixa um .gz e DESCOMPACTA no caminho, direto para `dest` — o arquivo compactado nunca fica no
        disco (no plano grátis do Streamlit a base compactada + a aberta passavam do limite). Devolve o sha256 do que
        veio pela rede (compactado) e do arquivo aberto, calculados durante o download. Erro = `dest` apagado."""
        import hashlib
        import zlib

        dest = Path(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        h_gz, h_raw = hashlib.sha256(), hashlib.sha256()
        dec = zlib.decompressobj(16 + zlib.MAX_WBITS)          # cabeçalho gzip
        n_raw = 0
        try:
            with self.http.stream("GET", self.resolve_url(path), headers=self._auth()) as r:
                if r.status_code >= 400:
                    r.read()
                    self._check(r, f"baixar {path}")
                total, done = int(r.headers.get("content-length") or 0), 0
                with open(dest, "wb") as fh:
                    bad = False
                    for chunk in r.iter_bytes(1 << 20):
                        h_gz.update(chunk)
                        done += len(chunk)
                        if bad:                                 # não é gzip: só termina o sha256 (para o aviso)
                            continue
                        try:
                            data = dec.decompress(chunk)
                        except zlib.error:
                            bad = True
                            continue
                        while dec.unused_data and dec.eof:      # gzip com vários membros
                            rest = dec.unused_data
                            dec = zlib.decompressobj(16 + zlib.MAX_WBITS)
                            data += dec.decompress(rest)   # (erro aqui cai no zlib.error lá embaixo)
                        if data:
                            h_raw.update(data)
                            fh.write(data)
                            n_raw += len(data)
                        if progress:
                            progress(done, total)
                    if bad:
                        raise HFError("o arquivo baixado não é a base compactada (sha256 não confere) — "
                                      "mantive a base anterior")
                    tail = dec.flush()
                    if tail:
                        h_raw.update(tail)
                        fh.write(tail)
                        n_raw += len(tail)
                    if not dec.eof:
                        raise HFError("arquivo compactado incompleto (a conexão caiu no meio?)")
                    fh.flush()
                    try:
                        os.fsync(fh.fileno())
                        os.posix_fadvise(fh.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)   # devolve o cache à memória
                    except (AttributeError, OSError):
                        pass
        except zlib.error as exc:
            Path(dest).unlink(missing_ok=True)
            raise HFError(f"arquivo compactado inválido ({exc})")
        except BaseException:
            Path(dest).unlink(missing_ok=True)
            raise
        return {"sha256": h_gz.hexdigest(), "sha256_descompactado": h_raw.hexdigest(), "bytes_descompactado": n_raw}

    # ------------------------------------------------------------------ envio
    def _preupload(self, rpath: str, size: int, sample: bytes) -> None:
        """Como o cliente oficial: avisa o servidor do arquivo antes do LFS (falha aqui não impede o envio)."""
        try:
            self.http.post(f"{ENDPOINT}/api/{self._plural}/{self.repo}/preupload/{self.rev}",
                           content=json.dumps({"files": [{"path": rpath, "size": size,
                                                          "sample": base64.b64encode(sample).decode()}]}),
                           headers=self._auth({"Content-Type": "application/json"}))
        except Exception:
            pass

    def _batch(self, oid: str, size: int):
        pre = "" if self.kind == "model" else f"{self._plural}/"
        batch = f"{ENDPOINT}/{pre}{self.repo}.git/info/lfs/objects/batch"
        lfs = {"Accept": "application/vnd.git-lfs+json", "Content-Type": "application/vnd.git-lfs+json"}
        full = {"operation": "upload", "transfers": ["basic", "multipart"], "hash_algo": "sha256",
                "objects": [{"oid": oid, "size": size}], "ref": {"name": self.rev}}
        bare = {"operation": "upload", "transfers": ["basic", "multipart"], "objects": [{"oid": oid, "size": size}]}
        basic = dict(lfs)
        if self._tok:            # o git-lfs manda usuário + token em Basic; alguns servidores só aceitam assim
            basic["Authorization"] = "Basic " + base64.b64encode(f"hf_user:{self._tok}".encode()).decode()
        first = None
        for body, hdr in ((full, self._auth(lfs)), (bare, self._auth(lfs)), (full, basic)):
            r = self.http.post(batch, content=json.dumps(body), headers=hdr)
            if r.status_code < 400:
                return r
            first = first or r
            if r.status_code not in (400, 401, 422):
                break
        return self._check(first, "LFS batch")

    def _lfs_upload(self, path: Path, oid: str, size: int, log: Callable[[str], None]) -> None:
        r = self._batch(oid, size)
        obj = (r.json().get("objects") or [{}])[0]
        if obj.get("error"):
            raise HFError(f"LFS recusou {path.name}: {obj['error']}")
        actions = obj.get("actions") or {}
        up = actions.get("upload")
        if up:
            header = up.get("header") or {}
            chunk = int(header.get("chunk_size") or 0)
            if chunk:                                                   # envio em partes
                parts = sorted((k for k in header if k.isdigit()), key=int)
                etags = []
                with open(path, "rb") as fh:
                    for i, k in enumerate(parts, 1):
                        fh.seek((i - 1) * chunk)
                        data = fh.read(chunk)
                        rr = self._check(self.http.put(header[k], content=data), f"parte {i}/{len(parts)}")
                        etags.append({"partNumber": i, "etag": rr.headers.get("etag", "")})
                        log(f"    parte {i}/{len(parts)} enviada")
                self._check(self.http.post(up["href"], content=json.dumps({"oid": oid, "parts": etags}),
                                           headers={"Content-Type": "application/vnd.git-lfs+json"}),
                            "concluir envio em partes")
            else:
                hdr = {k: v for k, v in header.items() if not k.isdigit()}
                hdr["Content-Length"] = str(size)           # lê do disco aos pedaços (não carrega 600 MB na memória)
                self._check(self.http.put(up["href"], content=_chunks(path), headers=hdr), "envio LFS")
        ver = actions.get("verify")
        if ver:
            self._check(self.http.post(ver["href"], content=json.dumps({"oid": oid, "size": size}),
                                       headers=self._auth({"Content-Type": "application/vnd.git-lfs+json",
                                                           **(ver.get("header") or {})})), "verificar LFS")

    def upload(self, files: Dict[str, Path], message: str, log: Callable[[str], None] = print) -> dict:
        """files: {caminho_no_repo: arquivo_local}. Um commit só, com todos."""
        ops = []
        for rpath, local in files.items():
            local = Path(local)
            size = local.stat().st_size
            if size <= SMALL and local.suffix.lower() in TEXT_SUFFIXES:   # binário sempre por LFS (.gitattributes do HF)
                ops.append({"key": "file", "value": {"path": rpath, "encoding": "base64",
                                                     "content": base64.b64encode(local.read_bytes()).decode()}})
                continue
            oid = sha256_file(local)
            log(f"  enviando {rpath} ({size / 1e6:.1f} MB)…")
            with open(local, "rb") as fh:
                self._preupload(rpath, size, fh.read(512))
            t0 = time.time()
            self._lfs_upload(local, oid, size, log)
            log(f"  {rpath} ok em {time.time() - t0:.0f} s")
            ops.append({"key": "lfsFile", "value": {"path": rpath, "algo": "sha256", "oid": oid, "size": size}})
        lines = [{"key": "header", "value": {"summary": message[:200], "description": ""}}] + ops
        nd = "\n".join(json.dumps(x) for x in lines)
        url = f"{ENDPOINT}/api/{self._plural}/{self.repo}/commit/{self.rev}"
        r = self._check(self.http.post(url, content=nd, headers=self._auth({"Content-Type": "application/x-ndjson"})),
                        "commit")
        return r.json() if r.headers.get("content-type", "").startswith("application/json") else {}


def _chunks(path: Path, size: int = 1 << 22):
    with open(path, "rb") as fh:
        for b in iter(lambda: fh.read(size), b""):
            yield b


def _why(r) -> str:
    """Motivo do erro: cabeçalhos X-Error-* do HF (quando o corpo vem vazio) + trecho do corpo. Sem dados do pedido."""
    bits = []
    for h in ("x-error-code", "x-error-message"):
        v = (r.headers.get(h) or "").strip()
        if v:
            bits.append(v[:200])
    try:
        body = (r.text or "").strip()
    except Exception:
        body = ""
    if body:
        bits.append(body[:200])
    hint = {400: "pedido recusado — confira o nome do dataset e se o token é da conta dona",
            401: "token recusado", 403: "o token não pode gravar neste repositório (precisa ser 'Write')",
            404: "repositório não encontrado"}.get(r.status_code, "")
    return " · ".join(bits) if bits else (hint or "sem detalhes")


def iter_files(root: Path, patterns: Iterable[str]) -> List[Path]:
    out: List[Path] = []
    for pat in patterns:
        out += [p for p in root.glob(pat) if p.is_file()]
    return sorted(set(out))
