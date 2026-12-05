"""
Rodada 27x — PACOTE DO SITE: tudo o que o app publicado precisa, num dataset PRIVADO do Hugging Face.

Arquivos (pasta `site/` do dataset):

  * `nucleo.db.gz`      — base núcleo (todas as partidas + estatísticas/escalações dos últimos N anos, sem lances);
  * `artefatos.tar.gz`  — prontos que a nuvem não consegue refazer sozinha: fotografia do Scout, avaliações, índice de
                          jogadores, réguas, modelos da IA (data/learning, models/registry) e o lake do Transfermarkt;
  * `manifest.json`     — versão, data, sha256 e tamanho de cada arquivo, nº de partidas e a última data com jogo.

Comandos (no PC, com o app FECHADO; ou no GitHub Actions):

    python -m src.tools.site_pacote                       # monta em data/publicacao/site/
    python -m src.tools.site_pacote --enviar              # monta e envia (precisa de HF_TOKEN de escrita)
    python -m src.tools.site_pacote --so-base --enviar    # só a base (atualização diária; artefatos ficam)
    python -m src.tools.site_pacote --baixar              # baixa o pacote publicado para este computador/runner

Nada aqui imprime o token. Licenças: FotMob/ESPN são de uso pessoal — o dataset deve continuar PRIVADO.
"""

from __future__ import annotations

import argparse
import gzip
import json
import os
import shutil
import sqlite3
import sys
import tarfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

OUT_DIR = Path("data/publicacao/site")
REPO_DEFAULT = "garrinchaps/tactical-intelligence-db"
PREFIX = "site"
MANIFEST = "manifest.json"
DB_GZ = "nucleo.db.gz"
ART_TGZ = "artefatos.tar.gz"

# o que vai nos artefatos (relativo à raiz do projeto)
ART_GLOBS = [
    "data/processed/*.parquet", "data/processed/*.json", "data/processed/*.csv.gz", "data/processed/*.pkl",
    "data/learning/*.json", "data/learning/intent_nn/**/*", "data/learning/**/*.npz",
    "models/registry/**/*", "data/lake/**/*.parquet", "data/crests/**/*",
]
# o que NÃO vai (refeito na nuvem, temporário, pessoal ou antigo)
ART_SKIP_PREFIX = ("data/processed/catalogo_", "data/processed/elo_", "data/processed/xt_summary_",
                   "data/processed/clustering_", "data/processed/diagnostics_", "data/processed/sem_dados")
ART_SKIP_SUFFIX = (".tmp", ".baixando", ".partial", ".log", ".jsonl")
MAX_FILE = 1_500_000_000


def repo_name() -> str:
    return os.getenv("TIL_SITE_REPO") or REPO_DEFAULT


def _scout_current() -> Optional[str]:
    try:
        from src.scout.snapshot import SNAP_PATH

        return SNAP_PATH.as_posix()
    except Exception:
        return None


def artifact_files(root: Path = Path(".")) -> List[Path]:
    from src.tools.hf_http import iter_files

    snap = _scout_current()
    out = []
    for p in iter_files(root, ART_GLOBS):
        rel = p.relative_to(root).as_posix()
        if rel.startswith(ART_SKIP_PREFIX) or rel.endswith(ART_SKIP_SUFFIX) or p.stat().st_size > MAX_FILE:
            continue
        if "/scout_universe_v" in rel and snap and not rel.startswith(snap.rsplit(".", 1)[0]):
            continue                                       # só a fotografia do Scout em uso (e seu .json)
        out.append(p)
    return out


def _gzip(src: Path, dst: Path) -> None:
    with open(src, "rb") as a, gzip.open(dst, "wb", compresslevel=6) as b:
        shutil.copyfileobj(a, b, 1 << 22)


def _db_facts(db: Path) -> dict:
    with sqlite3.connect(f"file:{db}?mode=ro", uri=True) as c:
        n = c.execute("SELECT COUNT(*) FROM matches").fetchone()[0]
        last = c.execute("SELECT MAX(match_date) FROM matches WHERE COALESCE(home_score, -1) >= 0").fetchone()[0]
    return {"partidas": int(n), "ultimo_jogo_com_placar": last}


def build(src_db: Optional[Path], years: int = 3, with_artifacts: bool = True, out_dir: Path = OUT_DIR,
          origin: str = "pc", progress=print, nucleo_ready: Optional[Path] = None) -> dict:
    """Monta o pacote. `nucleo_ready`: usa um núcleo já pronto (atualização diária) em vez de cortar o banco cheio."""
    from src.tools.hf_http import sha256_file

    out_dir.mkdir(parents=True, exist_ok=True)
    files: Dict[str, dict] = {}
    if nucleo_ready is not None:
        db = Path(nucleo_ready)
    else:
        from src.tools import publicar_nucleo as PN

        db = out_dir / "nucleo.db"
        PN.build(Path(src_db), db, years, progress=progress)
    facts = _db_facts(db)
    progress("Conferindo a base inteira (PRAGMA quick_check)…")   # validação INTEGRAL só na publicação
    with sqlite3.connect(f"file:{db.resolve()}?mode=ro", uri=True) as c:
        ok = c.execute("PRAGMA quick_check").fetchone()[0]
        uv = int(c.execute("PRAGMA user_version").fetchone()[0])
    if ok != "ok":
        raise SystemExit(f"A base não passou na conferência ({ok}) — nada foi montado.")
    progress("Compactando a base…")
    gz = out_dir / DB_GZ
    _gzip(db, gz)
    files[DB_GZ] = {"sha256": sha256_file(gz), "bytes": gz.stat().st_size, "bytes_descompactado": db.stat().st_size,
                    "sha256_descompactado": sha256_file(db), "user_version": uv}
    if with_artifacts:
        arts = artifact_files()
        tgz = out_dir / ART_TGZ
        progress(f"Empacotando {len(arts)} artefatos…")
        with tarfile.open(tgz, "w:gz", compresslevel=6) as tf:
            for p in arts:
                tf.add(p, arcname=p.as_posix())
        files[ART_TGZ] = {"sha256": sha256_file(tgz), "bytes": tgz.stat().st_size, "arquivos": len(arts)}
    now = datetime.now(timezone.utc)
    man = {"versao": now.strftime("%Y%m%dT%H%M%SZ"), "criado_em": now.isoformat(timespec="seconds"),
           "origem": origin, "anos_com_detalhes": years, **facts, "arquivos": files}
    (out_dir / MANIFEST).write_text(json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8")
    progress(f"Pacote pronto em {out_dir}: " + ", ".join(f"{k} {v['bytes'] / 1e6:.0f} MB" for k, v in files.items()))
    return man


def send(out_dir: Path = OUT_DIR, repo: Optional[str] = None, progress=print) -> None:
    from src.tools.hf_http import HFRepo, token

    if not token():
        raise SystemExit("HF_TOKEN (com permissão de escrita) não está definido — nada foi enviado.")
    man = json.loads((out_dir / MANIFEST).read_text(encoding="utf-8"))
    r = HFRepo(repo or repo_name())
    up = {f"{PREFIX}/{name}": out_dir / name for name in man["arquivos"]}
    if ART_TGZ not in man["arquivos"]:                    # só a base: mantém os artefatos já publicados
        try:
            old = json.loads(r.read_text(f"{PREFIX}/{MANIFEST}"))
            if ART_TGZ in (old.get("arquivos") or {}):
                man["arquivos"][ART_TGZ] = old["arquivos"][ART_TGZ]
                (out_dir / MANIFEST).write_text(json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8")
        except Exception:
            pass
    up[f"{PREFIX}/{MANIFEST}"] = out_dir / MANIFEST          # manifest por último no mesmo commit
    r.upload(up, f"site: pacote {man['versao']} ({man.get('partidas', 0)} partidas)", log=progress)
    progress(f"Enviado para {r.repo}/{PREFIX} — versão {man['versao']}.")


def fetch(repo: Optional[str] = None, dest_dir: Path = OUT_DIR, with_artifacts: bool = False,
          progress=print) -> dict:
    """Baixa o pacote publicado (usado pelo GitHub Actions na atualização diária)."""
    from src.tools.hf_http import HFRepo, sha256_file

    r = HFRepo(repo or repo_name())
    man = json.loads(r.read_text(f"{PREFIX}/{MANIFEST}"))
    dest_dir.mkdir(parents=True, exist_ok=True)
    names = [DB_GZ] + ([ART_TGZ] if with_artifacts and ART_TGZ in man["arquivos"] else [])
    for name in names:
        p = r.download(f"{PREFIX}/{name}", dest_dir / name)
        if sha256_file(p) != man["arquivos"][name]["sha256"]:
            raise SystemExit(f"{name}: sha256 não confere — download corrompido.")
        progress(f"  {name} baixado e conferido")
    with gzip.open(dest_dir / DB_GZ, "rb") as a, open(dest_dir / "nucleo.db", "wb") as b:
        shutil.copyfileobj(a, b, 1 << 22)
    (dest_dir / MANIFEST).write_text(json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8")
    return man


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Monta/envia/baixa o pacote do site (dataset privado no Hugging Face).")
    ap.add_argument("--origem", default=None, help="banco cheio de origem (padrão: o do app)")
    ap.add_argument("--anos", type=int, default=int(os.getenv("TIL_SITE_ANOS", "3")))
    ap.add_argument("--so-base", action="store_true", help="não empacota os artefatos")
    ap.add_argument("--nucleo-pronto", default=None, help="usa este núcleo (já atualizado) em vez de cortar o banco")
    ap.add_argument("--enviar", action="store_true")
    ap.add_argument("--baixar", action="store_true")
    ap.add_argument("--com-artefatos", action="store_true", help="com --baixar: baixa também os artefatos")
    ap.add_argument("--repo", default=None)
    ap.add_argument("--origem-rotulo", default="pc")
    a = ap.parse_args(argv)
    t0 = time.time()
    if a.baixar:
        man = fetch(a.repo, with_artifacts=a.com_artefatos)
        print(f"Pacote {man['versao']} baixado ({man.get('partidas')} partidas) em {time.time() - t0:.0f} s.")
        return 0
    src = None
    if not a.nucleo_pronto:
        from src.data_hub.db import DEFAULT_DB

        src = Path(a.origem or os.getenv("TACTICAL_DB_PATH") or os.getenv("DATABASE_PATH") or DEFAULT_DB)
        if not src.exists():
            print(f"Não achei o banco {src}.")
            return 1
    build(src, a.anos, with_artifacts=not a.so_base, origin=a.origem_rotulo,
          nucleo_ready=Path(a.nucleo_pronto) if a.nucleo_pronto else None)
    if a.enviar:
        send(repo=a.repo)
    print(f"Concluído em {time.time() - t0:.0f} s.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
