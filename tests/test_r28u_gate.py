"""Rodada 28u — TIL-SEC-044 (PR #44): a senha vem antes de qualquer preparação da base."""

# ---------------------------------------------------------------- TIL-SEC-044 / PR #44: senha antes da preparação
def _main_calls():
    import ast
    from pathlib import Path

    tree = ast.parse(Path("app.py").read_text(encoding="utf-8"))
    main = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "main")
    order = []
    for node in ast.walk(main):
        if isinstance(node, ast.Call):
            f = node.func
            name = f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "")
            order.append((node.lineno, name))
    return [n for _, n in sorted(order)]


def test_senha_vem_antes_de_qualquer_preparacao_da_base():
    calls = _main_calls()
    assert "require" in calls and "prefetch" in calls and "first_run_gate" in calls
    assert calls.index("require") < calls.index("prefetch") < calls.index("first_run_gate")


def test_visitante_barrado_nao_dispara_download(monkeypatch):
    """Simula a sequência do app: se a senha interrompe (st.stop), o download nunca começa."""
    from src.tools import baixar_nucleo as BN

    started = []
    monkeypatch.setattr(BN, "_boot_start", lambda: started.append(1))
    monkeypatch.setattr(BN, "site_repo", lambda: "dono/base")
    monkeypatch.setattr(BN, "active_db", lambda: None)
    monkeypatch.setitem(BN._GATE, "done", False)

    class Barrado(Exception):
        pass

    def require():
        raise Barrado

    try:
        require()
        BN.prefetch()
    except Barrado:
        pass
    assert started == []
    BN.prefetch()                  # sessão autorizada chega aqui
    assert started == [1]


def test_sessao_autorizada_prepara_uma_vez_so(monkeypatch):
    from src.tools import baixar_nucleo as BN

    threads = []

    class T:
        def __init__(self, target=None, name=None, daemon=None, args=(), kwargs=None):
            threads.append(name)

        def start(self):
            pass
    import threading
    monkeypatch.setattr(threading, "Thread", T)
    monkeypatch.setattr(BN, "site_repo", lambda: "dono/base")
    monkeypatch.setattr(BN, "active_db", lambda: None)
    monkeypatch.setitem(BN._GATE, "done", False)
    monkeypatch.setattr(BN, "_BOOT", {"started": False, "done": False, "progress": 0.0, "msg": None, "error": None})
    for _ in range(5):             # cinco abas/cliques
        BN.prefetch()
    assert threads == ["til-site-base"]
