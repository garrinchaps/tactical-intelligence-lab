r"""Rodada 34 — o código compila no Python 3.11 (o CI testa 3.11 e 3.13; o 3.13 aceita f-strings que o 3.11 recusa).

Regressão minha de d6b818d: em `matchups.py`, uma f-string com `\"` dentro da expressão de outra deixou o CI do 3.11 vermelho em cinco commits, com a suíte
verde aqui. No 3.12+ o próprio interpretador separa as partes da f-string, e dá para acusar sem ter o 3.11."""
import io
import shutil
import subprocess
import sys
import tokenize
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def not_in_311(source: str) -> list:
    """Linhas com f-string que só o Python 3.12+ aceita."""
    if sys.version_info < (3, 12):                                                         # aqui o próprio compilador recusa
        try:
            compile(source, "x", "exec")
        except SyntaxError as exc:
            return [exc.lineno]
        return []
    found, stack = [], []                                                                  # pilha: (aspa que abriu a f-string)
    lines = source.splitlines()
    for t in tokenize.generate_tokens(io.StringIO(source).readline):
        if t.type == tokenize.FSTRING_START:
            quote = t.string.lstrip("rRbBfFuU")
            if stack and stack[-1][0] == quote[0] and len(stack[-1]) == len(quote):
                found.append(t.start[0])
            stack.append(quote)
        elif t.type == tokenize.FSTRING_END:
            stack.pop()
        elif t.type == tokenize.FSTRING_MIDDLE:
            if len(stack) > 1 and "\\" in t.string:                                       # texto da f-string de dentro: para a de fora, é expressão
                found.append(t.start[0])
        elif stack:
            single = len(stack[-1]) == 1
            if t.type == tokenize.COMMENT or "\\" in t.string or (t.type == tokenize.STRING and t.string.lstrip("rRbBfFuU").startswith(stack[-1])) \
                    or (single and t.type == tokenize.NL) or (single and lines[t.start[0] - 1].rstrip().endswith("\\") and t.end[0] > t.start[0]):
                found.append(t.start[0])
    return sorted(set(found))


@pytest.mark.parametrize("source, bad", [
    ("x = f\"{'a\\'b'}\"", True), ("x = f'{d['k']}'", True), ("x = f\"{'\\n'.join(v)}\"", True), ("x = f'{f'{1}'}'", True),
    ('x = f"""SELECT {", ".join(f"a.\\"{k}" for k in v)}"""', True), ('x = f"""SELECT {", ".join(f"a.{k}" for k in v)}"""', False),
    ('x = f"""SELECT {", ".join("a." + k for k in v)}"""', False),
    ("x = f\"{d['k']}\\n\"", False), ("x = f'''{d['k']}'''", False), ("x = f\"a{v:>{n}}b\"", False), ("x = f\"{v!r} {{}}\"", False)])
def test_o_detector_acha_o_que_o_311_recusa(source, bad):
    assert bool(not_in_311(source)) is bad


def test_todo_o_codigo_compila_no_311():
    files = [p for d in ("src", "scripts", "apps", "tests") for p in (ROOT / d).rglob("*.py") if "node_modules" not in p.parts] + list(ROOT.glob("*.py"))
    bad = {str(p.relative_to(ROOT)): lines for p in files if (lines := not_in_311(p.read_text(encoding="utf-8")))}
    assert len(files) > 200 and not bad, bad


@pytest.mark.skipif(not shutil.which("python3.11"), reason="sem o Python 3.11 nesta máquina (o CI tem)")
def test_o_detector_concorda_com_o_311_de_verdade():
    cases = next(m for m in test_o_detector_acha_o_que_o_311_recusa.pytestmark if m.name == "parametrize").args[1]
    for source, bad in cases:
        code = subprocess.run(["python3.11", "-I", "-c", "import sys; compile(sys.stdin.read(), 'x', 'exec')"], input=source, text=True, capture_output=True).returncode
        assert bool(code) is bad, source
