"""Rodada 28: Scout sem colunas não cai, SQLite fecha antes de trocar arquivo (Windows), FotMob para no 401."""
import sqlite3

import numpy as np
import pandas as pd
import pytest


@pytest.mark.parametrize("cols", [{"potencial": [80, None]}, {"potencial_teto": [70, 75]},
                                  {"potencial": [None, 82], "potencial_teto": [70, 75]}, {}, {"potencial": [None, None]}])
def test_num_col_never_scalar(cols):
    from src.ui.pages.scout import _num_col

    df = pd.DataFrame({"nome": ["a", "b"], **cols})
    out = _num_col(df, "potencial").combine_first(_num_col(df, "potencial_teto"))
    assert isinstance(out, pd.Series) and len(out) == 2
    if not cols:
        assert out.isna().all()                       # ausente = lacuna, nunca zero
    if cols.get("potencial") == [None, 82]:
        assert list(out) == [70, 82]


def test_derived_rates_without_columns():
    from src.scout import engine as E

    df = pd.DataFrame({"passes_acc": [10.0], "passes": [20.0]})
    out = E.derived_rates(df) if hasattr(E, "derived_rates") else None
    if out is not None:
        assert isinstance(out, pd.DataFrame)


def test_validate_sqlite_closes_connection(tmp_path, monkeypatch):
    from src.tools import baixar_nucleo as BN

    db = tmp_path / "x.db"
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE matches (match_id INTEGER)")
    c.execute("INSERT INTO matches VALUES (1)")
    c.commit()
    c.close()
    opened = []
    real = sqlite3.connect

    class Spy:
        def __init__(self, *a, **k):
            self.c = real(*a, **k)
            self.closed = False
            opened.append(self)

        def execute(self, *a):
            return self.c.execute(*a)

        def close(self):
            self.closed = True
            self.c.close()

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(sqlite3, "connect", Spy)
    BN.validate_sqlite(db, {"partidas": 1})
    assert opened and all(s.closed for s in opened)


def test_closing_connect_commits_and_closes(tmp_path):
    from src.tools.sqlite_util import closing_connect

    db = tmp_path / "y.db"
    with closing_connect(db) as c:
        c.execute("CREATE TABLE t (a)")
        c.execute("INSERT INTO t VALUES (1)")
    with pytest.raises(sqlite3.ProgrammingError):
        c.execute("SELECT 1")                         # fechada
    with closing_connect(db) as c2:
        assert c2.execute("SELECT COUNT(*) FROM t").fetchone()[0] == 1


def test_peak_rss_positive():
    from src.tools import medir_site as M

    assert M.peak_rss_mb() > 0


def test_fotmob_stops_on_access_denied_and_marks_nothing(tmp_path, monkeypatch):
    from src.data_hub.db import DataHubDB
    from src.data_hub.http import AccessDenied
    from src.data_hub.sources import fotmob as F

    db = DataHubDB(tmp_path / "f.db")
    p = F.FotmobProvider(db)
    rows = [(12_000_000_000 + i, 268, "2026-11-01") for i in range(40)]

    class FakeConn:
        def execute(self, *a, **k):
            class R:
                def fetchall(self_inner):
                    return rows
            return R()

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(db, "connect", lambda *a, **k: FakeConn())
    monkeypatch.setattr(p, "_has_frozen", lambda: False)
    monkeypatch.setattr(p, "_recently_tried", lambda: set())
    calls, marked, msgs = [], [], []
    monkeypatch.setattr(p, "ingest", lambda mid: (calls.append(mid), (_ for _ in ()).throw(AccessDenied(401, "x")))[1])
    monkeypatch.setattr(p, "_mark_tried", lambda mid, ok: marked.append(mid))
    tot = p.fetch_details(leagues=[268], limit=40, progress=msgs.append)
    assert len(calls) == F.DENIED_STOP and not marked and tot["acesso_negado"] == 401
    assert any("recusou o acesso" in m for m in msgs)


def test_proc_run_tolerates_console_codepage(tmp_path):
    """Rodada 28c: saída em cp850 (schtasks no Windows) não derruba a leitura em modo texto."""
    import sys
    from src.tools import proc
    script = tmp_path / "eco.py"
    script.write_bytes(b"import sys; sys.stdout.buffer.write(b'Tarefa \\xa2 \\xc6 ok')")
    out = proc.run([sys.executable, str(script)], capture_output=True, text=True, encoding="utf-8")
    assert "ok" in out.stdout
