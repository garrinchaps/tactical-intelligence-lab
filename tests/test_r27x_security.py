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
    for f in ("data/qualquer.db", "backups/x.sqlite", "database/tactical_lab.db-wal", "x.db-journal", "y.sqlite3-wal",
              "z.sqlite-journal", "data/erros_tela.log", "data/contas.db"):
        assert subprocess.run(["git", "check-ignore", "-q", f]).returncode == 0, f


def test_api_rate_limit_window():
    import pytest
    from fastapi import HTTPException

    from apps.api.main import _RateLimiter

    lim = _RateLimiter(per_minute=3)
    for _ in range(3):
        lim.check("1.2.3.4", now=0)
    with pytest.raises(HTTPException) as e:
        lim.check("1.2.3.4", now=1)
    assert e.value.status_code == 429
    lim.check("5.6.7.8", now=1)                   # outro endereço não é afetado
    lim.check("1.2.3.4", now=61)                  # a janela de 60 s passou
    _RateLimiter(per_minute=0).check("x")         # 0 desliga


def test_api_lab_ask_uses_the_app_brain(tmp_path, monkeypatch):
    import sqlite3

    from fastapi.testclient import TestClient

    from apps.api.main import create_app
    from src.intelligence.lab_ai import brain

    db = tmp_path / "lab.db"
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE matches (match_id INTEGER, home_team_name TEXT, away_team_name TEXT, data_level TEXT, "
              "data_source TEXT, competition_name TEXT, match_date TEXT)")
    c.execute("INSERT INTO matches VALUES (1, 'A', 'B', 'BOXSCORE', 'fotmob', 'Liga', '2026-11-21')")
    c.execute("CREATE TABLE match_team_stats (match_id INTEGER, team_name TEXT, stats_json TEXT)")
    c.execute("CREATE TABLE match_player_stats (match_id INTEGER, team_name TEXT, player_name TEXT, stats_json TEXT)")
    c.commit()
    c.close()
    seen = {}

    def fake(q, meta, df, box, focus=None, **kw):
        seen["q"] = q
        return {"markdown": "**Resposta direta:** A venceu.\n\n_Fonte: x._", "intent": "resultado"}

    monkeypatch.setattr(brain, "respond", fake)
    r = TestClient(create_app(db)).post("/api/v1/ai/lab/ask", json={"match_id": 1, "question": "quem venceu?"})
    assert r.status_code == 200 and seen["q"] == "quem venceu?"
    assert r.json()["engine"] == "lab_brain:resultado" and r.json()["markdown"].startswith("A venceu")


# ---------------------------------------------------------------- crítica cruzada do ChatGPT (PR #28): trava revisada
def test_lock_is_per_origin_so_one_visitor_cannot_lock_everyone(monkeypatch):
    from src.ui import gate

    monkeypatch.setattr(gate, "_headers", lambda: {"cf-connecting-ip": "1.1.1.1"})
    k_attacker = gate._tkey("gate")
    monkeypatch.setattr(gate, "_headers", lambda: {"cf-connecting-ip": "2.2.2.2"})
    k_guest = gate._tkey("gate")
    assert k_attacker != k_guest
    monkeypatch.setattr(gate, "_headers", lambda: {"x-forwarded-for": "3.3.3.3, 10.0.0.1"})
    assert gate._tkey("email", "a@x.com") == "email:a@x.com|3.3.3.3"      # e-mail + origem: não tranca a vítima


def test_failures_expire_after_the_window_and_table_is_capped(tmp_path, monkeypatch):
    from src.ui import accounts as A

    db = tmp_path / "contas.db"
    for _ in range(4):
        A.throttle_fail("k", path=db, now=0)
    assert A.throttle_fail("k", path=db, now=2000) == 0                    # 15 min depois, recomeça a contar
    monkeypatch.setattr(A, "THROTTLE_MAX_ROWS", 50)
    for i in range(200):                                                   # e-mails aleatórios não incham a tabela
        A.throttle_fail(f"email:rand{i}@x.com|9.9.9.9", path=db, now=10_000 + i)
    import sqlite3

    n = sqlite3.connect(db).execute("SELECT COUNT(*) FROM tentativas").fetchone()[0]
    assert n <= 51
    A.throttle_fail("velha", path=db, now=0)
    A.throttle_fail("nova", path=db, now=200_000)                          # linhas vencidas há 1 dia somem
    keys = {r[0] for r in sqlite3.connect(db).execute("SELECT chave FROM tentativas")}
    assert "velha" not in keys and "nova" in keys


def test_database_failure_falls_back_to_memory_limit(monkeypatch):
    from src.ui import accounts as A
    from src.ui import gate

    def boom(*a, **k):
        raise RuntimeError("banco ocupado")

    monkeypatch.setattr(A, "throttle_wait", boom)
    monkeypatch.setattr(A, "throttle_fail", boom)
    A.mem_clear("gate|x")
    for _ in range(5):
        gate._throttle_fail("gate|x")
    assert gate._throttle_wait("gate|x") > 0                                # nunca "sem limite" silencioso
    gate._throttle_clear("gate|x")
    assert gate._throttle_wait("gate|x") == 0


def test_old_throttle_table_gets_the_new_column(tmp_path):
    import sqlite3

    from src.ui import accounts as A

    db = tmp_path / "contas.db"
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE tentativas (chave TEXT PRIMARY KEY, falhas INTEGER, travado_ate REAL)")
    c.commit()
    c.close()
    assert A.throttle_fail("k", path=db, now=0) == 0


def test_jwt_requires_expiration(monkeypatch):
    import inspect

    from apps.api import auth

    assert '"exp"' in inspect.getsource(auth.current_user)


def test_presentation_script_checks_health_on_ipv4():
    txt = Path("scripts/apresentar.ps1").read_text(encoding="utf-8")
    assert "http://127.0.0.1:$Porta/_stcore/health" in txt and "localhost:$Porta/_stcore" not in txt
