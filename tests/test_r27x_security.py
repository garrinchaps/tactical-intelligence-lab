"""Rodada 27x — correções da auditoria multi-IA: trava de senha no servidor, app só no próprio PC, arquivos locais
fora do Git."""
import subprocess
import tomllib
from pathlib import Path


def test_throttle_locks_after_five_failures_and_reload_does_not_reset(tmp_path):
    from src.ui import accounts as A

    db = tmp_path / "contas.db"
    t0 = 1_000_000.0
    for _ in range(4):
        assert A.throttle_fail("gate", path=db, now=t0) == 0
    assert A.throttle_wait("gate", path=db, now=t0) == 0
    assert A.throttle_fail("gate", path=db, now=t0) == 60            # 5º erro: 1 min
    assert A.throttle_wait("gate", path=db, now=t0 + 10) == 50        # nova sessão lê o mesmo banco
    assert A.throttle_fail("gate", path=db, now=t0 + 61) == 120      # dobra
    for _ in range(10):
        w = A.throttle_fail("gate", path=db, now=t0 + 200)
    assert w == 900                                                   # teto de 15 min
    A.throttle_clear("gate", path=db)
    assert A.throttle_wait("gate", path=db, now=t0 + 200) == 0


def test_throttle_keys_are_independent(tmp_path):
    from src.ui import accounts as A

    db = tmp_path / "contas.db"
    for _ in range(5):
        A.throttle_fail("email:a@x.com", path=db, now=0)
    assert A.throttle_wait("email:a@x.com", path=db, now=1) > 0
    assert A.throttle_wait("email:b@x.com", path=db, now=1) == 0


def test_server_listens_only_on_this_pc():
    cfg = tomllib.loads(Path(".streamlit/config.toml").read_text(encoding="utf-8"))
    assert cfg["server"]["address"] == "127.0.0.1"


def test_spoofed_local_host_behind_a_tunnel_is_still_a_visitor():
    from src.ui import gate

    assert gate.is_visitor({"host": "localhost:8501", "x-forwarded-for": "8.8.8.8"})
    assert not gate.is_visitor({"host": "localhost:8501"})


def test_local_databases_and_logs_are_ignored_by_git():
    for f in ("data/qualquer.db", "backups/x.sqlite", "database/tactical_lab.db-wal",
              "data/erros_tela.log", "data/contas.db"):
        assert subprocess.run(["git", "check-ignore", "-q", f]).returncode == 0, f
