"""Rodada 28s — "o app não carrega nada nunca": início do site, trava do download e reparos em lotes."""
from __future__ import annotations

import sqlite3
import sys
import time
import types

import pytest


# ------------------------------------------------------------------ site: download da base fora da tela
class _Stop(Exception):
    pass


def _fake_st(calls):
    st = types.SimpleNamespace()
    st.info = lambda *a, **k: calls.append("info")
    st.progress = lambda *a, **k: calls.append("progress")
    st.caption = lambda *a, **k: calls.append("caption")
    st.error = lambda *a, **k: calls.append("error")
    st.button = lambda *a, **k: False

    def rerun():
        calls.append("rerun")
        raise _Stop()

    def stop():
        calls.append("stop")
        raise _Stop()

    st.rerun, st.stop = rerun, stop
    return st


def _wait_done(BN, limit=5.0):
    """A thread do teste termina ANTES de desfazer os remendos (senão ela chama o remendo do próximo teste)."""
    deadline = time.time() + limit
    while not BN._BOOT["done"] and time.time() < deadline:
        pass
    assert BN._BOOT["done"]


@pytest.fixture
def boot(monkeypatch):
    from src.tools import baixar_nucleo as BN

    monkeypatch.setattr(BN, "_GATE", {})
    monkeypatch.setattr(BN, "_BOOT", {"started": False, "done": False, "progress": 0.0, "msg": None, "error": None})
    monkeypatch.setattr(BN, "site_repo", lambda: "dono/base")
    monkeypatch.setattr(BN, "start_refresher", lambda: None)
    monkeypatch.setattr(BN, "boot_promote", lambda: None)
    monkeypatch.setattr(BN, "boot_log", lambda msg: None)
    monkeypatch.setattr(BN.time, "sleep", lambda s: None)
    calls: list = []
    monkeypatch.setitem(sys.modules, "streamlit", _fake_st(calls))
    return BN, calls


def test_sem_base_a_tela_espera_e_nunca_marca_pronto(boot, monkeypatch):
    """Antes: a 2ª aba achava a trava, seguia SEM base e marcava o site como pronto (app vazio até reiniciar)."""
    BN, calls = boot
    gate = {"open": False}
    monkeypatch.setattr(BN, "active_db", lambda: None)

    def slow_ensure(progress=None, force_check=False, live=False):
        while not gate["open"]:
            time.sleep(0.01)
        return None

    monkeypatch.setattr(BN, "ensure_site", slow_ensure)
    for _ in range(3):                                  # várias abas/recargas durante o download
        with pytest.raises(_Stop):
            BN.first_run_gate()
    assert BN._GATE.get("done") is None
    assert calls.count("rerun") == 3 and "info" in calls
    gate["open"] = True
    _wait_done(BN)


def test_uma_so_thread_de_download_para_todas_as_abas(boot, monkeypatch):
    BN, _ = boot
    n = {"calls": 0}
    release = {"v": False}
    monkeypatch.setattr(BN, "active_db", lambda: None)

    def ensure(progress=None, force_check=False, live=False):
        n["calls"] += 1
        while not release["v"]:
            time.sleep(0.01)
        return None

    monkeypatch.setattr(BN, "ensure_site", ensure)
    BN._boot_start()
    BN._boot_start()
    BN._boot_start()
    deadline = time.time() + 2
    while n["calls"] == 0 and time.time() < deadline:
        time.sleep(0.01)
    assert n["calls"] == 1
    release["v"] = True
    _wait_done(BN)


def test_base_pronta_libera_o_app(boot, monkeypatch, tmp_path):
    BN, calls = boot
    db = tmp_path / "base.db"
    state = {"ready": False}
    monkeypatch.setattr(BN, "active_db", lambda: db if state["ready"] else None)

    def ensure(progress=None, force_check=False, live=False):
        progress(0.5)
        state["ready"] = True
        return "base baixada"

    monkeypatch.setattr(BN, "ensure_site", ensure)
    BN._boot_start()
    deadline = time.time() + 15                          # máquina de CI carregada: o preparo roda numa thread
    while not BN._BOOT["done"] and time.time() < deadline:
        time.sleep(0.01)
    assert BN._BOOT["done"] and not BN._BOOT["error"]
    BN.first_run_gate()                                 # base existe: segue direto, uma vez
    assert BN._GATE.get("done") is True


def test_falha_mostra_erro_e_nao_marca_pronto(boot, monkeypatch):
    BN, calls = boot
    monkeypatch.setattr(BN, "active_db", lambda: None)

    def broken(progress=None, force_check=False, live=False):
        raise RuntimeError("HTTP 500")

    monkeypatch.setattr(BN, "ensure_site", broken)
    BN._boot_start()
    deadline = time.time() + 2
    while not BN._BOOT["done"] and time.time() < deadline:
        time.sleep(0.01)
    with pytest.raises(_Stop):
        BN.first_run_gate()
    assert "error" in calls and "stop" in calls
    assert BN._GATE.get("done") is None


def test_trava_de_processo_morto_e_retomada(tmp_path):
    from src.tools import baixar_nucleo as BN

    lock = tmp_path / "site.lock"
    lock.write_text("999999999")                        # processo que não existe
    with BN._Lock(lock) as lk:
        assert lk.ok
    lock.write_text(str(__import__("os").getpid()))      # o próprio processo (outra thread baixando) = ocupado
    with BN._Lock(lock) as lk:
        assert not lk.ok


# ------------------------------------------------------------------ PC: reparo grava em lotes
def _base(tmp_path, n_matches=5):
    db = tmp_path / "b.db"
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE matches (match_id INTEGER PRIMARY KEY, data_source TEXT, match_date TEXT)")
    c.execute("CREATE TABLE match_player_stats (match_id INTEGER, team_name TEXT, player_name TEXT, minutes REAL, "
              "stats_json TEXT)")
    c.execute("CREATE TABLE match_lineups (match_id INTEGER, team_name TEXT, player_name TEXT, is_starter INTEGER)")
    c.execute("CREATE TABLE match_timeline (match_id INTEGER, minute INTEGER, extra_minute INTEGER, player_name TEXT, "
              "related_player TEXT, event_type TEXT, detail TEXT)")
    for m in range(1, n_matches + 1):
        c.execute("INSERT INTO matches VALUES (?, 'espn', '2026-10-01')", (m,))
        c.execute("INSERT INTO match_lineups VALUES (?, 'A', 'Titular', 1)", (m,))
        c.execute("INSERT INTO match_player_stats VALUES (?, 'A', 'Titular', NULL, '{}')", (m,))
    c.commit()
    return db, c


def test_minutos_gravam_aos_poucos_e_pausam_entre_lotes(tmp_path):
    from src.data_hub import minutes as MIN

    db, c = _base(tmp_path, 5)
    pauses = []
    seen = []

    def pause():
        other = sqlite3.connect(db)                     # entre lotes outra conexão GRAVA (a trava foi solta)
        other.execute("PRAGMA busy_timeout = 100")
        other.execute("CREATE TABLE IF NOT EXISTS marca (x)")
        other.execute("INSERT INTO marca VALUES (1)")
        other.commit()
        seen.append(other.execute("SELECT COUNT(*) FROM match_player_stats WHERE minutes IS NOT NULL").fetchone()[0])
        other.close()
        pauses.append(1)

    res = MIN.fill_from_timeline(c, commit_every=2, pause=pause)
    c.commit()
    assert res["linhas"] == 5
    assert len(pauses) == 2 and seen[0] >= 1           # o lote anterior já estava gravado de verdade
    assert c.execute("SELECT COUNT(*) FROM match_player_stats WHERE minutes = 90").fetchone()[0] == 5


def test_reparo_do_processo_de_fundo_espera_a_tela_parada(tmp_path, monkeypatch):
    from src.data_hub import activity
    from src.data_hub import worker as W

    db, c = _base(tmp_path, 3)
    c.close()
    waits = []
    monkeypatch.setattr(activity, "wait_idle", lambda *a, **k: waits.append(k.get("max_wait_s")))

    class DB:
        def connect(self):
            return sqlite3.connect(db)

    out = W.run_repairs(DB(), path=tmp_path / "reparos.json")
    assert waits, "o reparo pesado precisa esperar a tela ficar parada antes de começar"
    assert out["espn_minutos_sumula_r28r"]["linhas"] == 3


def test_thread_antiga_nao_marca_o_preparo_novo_como_pronto(monkeypatch):
    # revisão 28v: uma thread de preparo que termina DEPOIS de um novo começar escrevia no estado novo ("pronto" falso)
    from src.tools import baixar_nucleo as BN

    old = {"started": True, "done": False, "progress": 0.0, "msg": None, "error": None}
    new = {"started": True, "done": False, "progress": 0.0, "msg": None, "error": None}
    monkeypatch.setattr(BN, "_BOOT", new)
    monkeypatch.setattr(BN, "ensure_site", lambda **k: "ok")
    monkeypatch.setattr(BN, "active_db", lambda: "x.db")
    BN._boot_download(old)
    assert old["done"] is True and new["done"] is False


def test_tela_com_erro_nao_recomeca_sozinha(boot, monkeypatch):
    # revisão 28v: com o preparo em erro, abrir/recarregar a tela mostra o erro e NÃO dispara outro preparo
    BN, calls = boot
    monkeypatch.setattr(BN, "active_db", lambda: None)
    BN._BOOT.update(started=True, done=True, error="falha ao preparar (RuntimeError)")
    restarted = []
    monkeypatch.setattr(BN, "_boot_start", lambda: restarted.append(1))
    with pytest.raises(_Stop):
        BN.first_run_gate()
    assert "error" in calls and not restarted
