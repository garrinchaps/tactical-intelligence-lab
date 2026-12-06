"""Rodada 28b: o bloco `if __name__ == "__main__":` precisa vir depois de todas as funções do módulo.

Em src/scout/snapshot.py ele vinha antes de `attach_club_metadata`, e `python -m src.scout.snapshot` caía com
NameError. Este teste confere todos os módulos de src/ e scripts/.
"""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _late_defs(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    idx = [i for i, n in enumerate(tree.body)
           if isinstance(n, ast.If) and "__name__" in ast.unparse(n.test)]
    if not idx:
        return []
    return [n.name for n in tree.body[idx[0] + 1:]
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]


def test_main_block_is_last_everywhere():
    bad = {}
    for base in ("src", "scripts"):
        for p in (ROOT / base).rglob("*.py"):
            late = _late_defs(p)
            if late:
                bad[str(p.relative_to(ROOT))] = late
    assert not bad, f"funções definidas depois do bloco __main__: {bad}"


def test_snapshot_defines_attach_before_main():
    assert _late_defs(ROOT / "src" / "scout" / "snapshot.py") == []
