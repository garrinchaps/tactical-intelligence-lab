"""Rodada 34: nenhuma função do projeto usa um nome que não existe. O Python só descobre isso quando a linha roda, e
muita tela só roda no PC do dono (foi o caso do Scout na 28j, e quase foi de novo ao separar o comprador da aba)."""

import builtins
import symtable
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FILES = sorted(p for d in ("src", "scripts", "apps/api") for p in (ROOT / d).rglob("*.py")) + [ROOT / "app.py"]
IMPLICIT = set(dir(builtins)) | {"__file__", "__name__", "__doc__", "__spec__", "__package__", "__annotations__",
                                 "__class__", "__path__", "__conditional_annotations__"}


def undefined(source: str, name: str = "x.py") -> list:
    """(função, nome) usados sem definição: nem na função, nem no módulo, nem no Python."""
    table = symtable.symtable(source, name, "exec")
    known = {s.get_name() for s in table.get_symbols() if s.is_assigned() or s.is_imported() or s.is_namespace()}
    scopes, stack = [], [table]
    while stack:
        t = stack.pop()
        scopes.append(t)
        stack += t.get_children()
    known |= {s.get_name() for t in scopes for s in t.get_symbols() if s.is_declared_global() and s.is_assigned()}
    return sorted({(t.get_name(), s.get_name()) for t in scopes for s in t.get_symbols()
                   if s.is_referenced() and s.is_global() and s.get_name() not in known | IMPLICIT
                   and not (t is not table and s.is_local())})        # o symtable confunde uma função chamada "top"


def test_o_verificador_acha_o_erro():
    src = ("def a():\n    x = 1\n    return x\n\ndef b():\n    return x + len([y for y in (1, 2)])\n"
           "\ndef top(z):\n    return z\n")
    assert undefined(src) == [("b", "x")]


def test_nenhum_nome_indefinido():
    bad = {str(p.relative_to(ROOT)): u for p in FILES if (u := undefined(p.read_text(encoding="utf-8"), str(p)))}
    if any("import *" in p.read_text(encoding="utf-8") for p in FILES if str(p.relative_to(ROOT)) in bad):
        pytest.fail("import * esconde nomes: " + str(bad))
    assert bad == {}
