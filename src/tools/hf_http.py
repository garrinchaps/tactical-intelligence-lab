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
        return v.strip()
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
            # nunca ecoa cabeçalhos (têm o token); só o código e um trecho curto da resposta
            raise HFError(f"{what}: HTTP {r.status_code} {r.text[:200]!r}")
        return r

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

    # ------------------------------------------------------------------ envio
    def _lfs_upload(self, path: Path, oid: str, size: int, log: Callable[[str], None]) -> None:
        pre = "" if self.kind == "model" else f"{self._plural}/"
        batch = f"{ENDPOINT}/{pre}{self.repo}.git/info/lfs/objects/batch"
        body = {"operation": "upload", "transfers": ["basic", "multipart"], "hash_algo": "sha256",
                "objects": [{"oid": oid, "size": size}], "ref": {"name": self.rev}}
        hdr = self._auth({"Accept": "application/vnd.git-lfs+json", "Content-Type": "application/vnd.git-lfs+json"})
        r = self._check(self.http.post(batch, content=json.dumps(body), headers=hdr), "LFS batch")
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
                with open(path, "rb") as fh:
                    self._check(self.http.put(up["href"], content=fh.read(), headers={
                        k: v for k, v in header.items() if not k.isdigit()}), "envio LFS")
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


def iter_files(root: Path, patterns: Iterable[str]) -> List[Path]:
    out: List[Path] = []
    for pat in patterns:
        out += [p for p in root.glob(pat) if p.is_file()]
    return sorted(set(out))
