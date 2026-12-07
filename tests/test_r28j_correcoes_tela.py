"""Rodada 28j: erros que derrubavam telas no PC (NameError no Scout e no Comparar) e coluna mista do Arrow."""
import ast
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


def _free_names(path: Path, func: str) -> set:
    """Nomes LIDOS dentro da função `func` que não são definidos nela, nos parâmetros, no módulo nem nos builtins."""
    import builtins

    tree = ast.parse(path.read_text(encoding="utf-8"))
    module_names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef)):
            module_names.add(node.name)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            module_names |= {(a.asname or a.name).split(".")[0] for a in node.names}
    fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == func)
    local = {a.arg for a in ast.walk(fn) if isinstance(a, ast.arg)}
    for n in ast.walk(fn):
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
            local.add(n.id)
        elif isinstance(n, (ast.FunctionDef, ast.ClassDef)):
            local.add(n.name)
        elif isinstance(n, (ast.Import, ast.ImportFrom)):
            local |= {(a.asname or a.name).split(".")[0] for a in n.names}
        elif isinstance(n, ast.ExceptHandler) and n.name:
            local.add(n.name)
    used = {n.id for n in ast.walk(fn) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}
    return used - local - module_names - set(dir(builtins))


def test_scout_e_comparar_sem_nome_indefinido():
    scout = ROOT / "src" / "ui" / "pages" / "scout.py"
    src = scout.read_text(encoding="utf-8")
    # o NameError: `votes` era usado fora da função interna que o definia
    line = next(x for x in src.splitlines() if "apply_votes(_not_ours(base_rank" in x)
    assert "player_votes(" in line
    assert "unit" not in _free_names(ROOT / "src" / "ui" / "pages" / "compare.py", "_any_players")


def test_coluna_valor_sempre_texto():
    from src.ui.pages.scout import _fmt_cell

    vals = [None, float("nan"), 3, 2.5, 0.123456, "x"]
    out = [_fmt_cell(v) for v in vals]
    assert out == ["—", "—", "3", "2.5", "0.123", "x"]
    assert pd.DataFrame({"Valor": out})["Valor"].map(type).eq(str).all()
