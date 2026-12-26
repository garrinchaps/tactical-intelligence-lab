"""
Backup local de segurança (biblioteca padrão): copia data/ e os bancos SQLite para backups/<data-hora>/.

    python -m src.tools.backup_local            # faz o backup
    python -m src.tools.backup_local --listar   # mostra os backups existentes
    python -m src.tools.backup_local --conferir backups/<data-hora>                        # soma de verificação + banco abre inteiro
    python -m src.tools.backup_local --restaurar backups/<data-hora> --destino <pasta nova>  # nunca escreve por cima

O banco é copiado pela API de backup do SQLite (cópia consistente mesmo com o app aberto).
Toda cópia sai com CONFERENCIA.json (tamanho e sha256 de cada arquivo) e é conferida na hora.
Para reverter: feche o app, restaure numa pasta nova, confira e só então troque as pastas.
A pasta backups/ está no .gitignore e nunca vai para o Git.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKIP_DIRS = {"__pycache__"}
MANIFEST = "CONFERENCIA.json"


def backup(root: Path = ROOT, dest_root: Path | None = None) -> Path:
    dest = (dest_root or root / "backups") / datetime.now().strftime("%Y%m%d_%H%M%S")
    dest.mkdir(parents=True, exist_ok=False)
    data = root / "data"
    if data.exists():
        shutil.copytree(data, dest / "data", ignore=shutil.ignore_patterns(*SKIP_DIRS))
    dbs = sorted((root / "database").glob("*.db")) if (root / "database").exists() else []
    (dest / "database").mkdir(exist_ok=True)
    for db in dbs:
        src = sqlite3.connect(str(db))
        out = sqlite3.connect(str(dest / "database" / db.name))
        with out:
            src.backup(out)
        src.close()
        out.close()
    n_files = sum(1 for p in dest.rglob("*") if p.is_file())
    size = sum(p.stat().st_size for p in dest.rglob("*") if p.is_file())
    (dest / "LEIA-ME.txt").write_text(
        f"Backup de {datetime.now():%d/%m/%Y %H:%M}\n{n_files} arquivos, {size / 1e6:.1f} MB\n"
        "Para reverter: feche o app; copie data/ e database/*.db desta pasta de volta para a raiz do projeto.\n",
        encoding="utf-8")
    files = {p.relative_to(dest).as_posix(): {"bytes": p.stat().st_size, "sha256": _sha256(p)} for p in sorted(dest.rglob("*")) if p.is_file()}
    (dest / MANIFEST).write_text(json.dumps(files, ensure_ascii=False, indent=1), encoding="utf-8")
    return dest


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def verify(folder: Path) -> list:
    """Problemas da cópia ([] = tudo certo): arquivo que falta ou mudou e banco que não abre inteiro."""
    folder = Path(folder)
    try:
        files = json.loads((folder / MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return [f"{MANIFEST} ausente ou ilegível: cópia sem conferência possível"]
    out = []
    for name, want in files.items():
        p = folder / name
        if not p.is_file():
            out.append(f"{name}: falta na cópia")
        elif p.stat().st_size != want["bytes"] or _sha256(p) != want["sha256"]:
            out.append(f"{name}: conteúdo diferente do gravado")
        elif p.suffix == ".db":
            c = sqlite3.connect(f"{p.resolve().as_uri()}?mode=ro&immutable=1", uri=True)
            try:
                ok = c.execute("PRAGMA quick_check").fetchone()[0]
            except sqlite3.DatabaseError as exc:
                ok = str(exc)
            finally:
                c.close()
            if ok != "ok":
                out.append(f"{name}: banco com defeito ({ok})")
    return out


def restore(folder: Path, dest: Path) -> Path:
    """Restaura numa pasta NOVA (ou vazia), conferindo antes e depois. Nunca escreve por cima do que existe."""
    folder, dest = Path(folder), Path(dest)
    if dest.exists() and any(dest.iterdir()):
        raise FileExistsError(f"{dest} já tem arquivos: escolha uma pasta nova")
    bad = verify(folder)
    if bad:
        raise RuntimeError("cópia com problema, nada foi restaurado: " + "; ".join(bad))
    shutil.copytree(folder, dest, dirs_exist_ok=True)
    bad = verify(dest)
    if bad:
        raise RuntimeError("a restauração não confere: " + "; ".join(bad))
    return dest


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--listar", action="store_true")
    ap.add_argument("--conferir", metavar="PASTA")
    ap.add_argument("--restaurar", metavar="PASTA")
    ap.add_argument("--destino", metavar="PASTA NOVA")
    a = ap.parse_args(argv)
    if a.conferir:
        bad = verify(Path(a.conferir))
        print("Cópia íntegra: arquivos conferem e os bancos abrem inteiros." if not bad else "PROBLEMAS:\n" + "\n".join(bad))
        return 1 if bad else 0
    if a.restaurar:
        if not a.destino:
            ap.error("--restaurar precisa de --destino (uma pasta nova)")
        print(f"Restaurado e conferido em {restore(Path(a.restaurar), Path(a.destino))}")
        return 0
    if a.listar:
        for p in sorted((ROOT / "backups").glob("*")):
            print(p.name)
        return 0
    d = backup()
    bad = verify(d)
    print(f"Backup criado em {d}" + (" e conferido." if not bad else "\nPROBLEMAS:\n" + "\n".join(bad)))
    return 1 if bad else 0


if __name__ == "__main__":
    try:  # lê o .env (OPENPLAY_PATH, CBF_SUMULAS_PATH, caminho do banco...) também quando rodado direto
        from dotenv import load_dotenv

        load_dotenv()
    except ImportError:
        pass
    sys.exit(main())
