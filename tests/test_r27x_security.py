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
