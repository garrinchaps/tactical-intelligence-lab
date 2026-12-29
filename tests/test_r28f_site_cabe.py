"""Rodada 28f — o site no plano grátis do Streamlit caía ~40 s depois de começar a abrir a base de 3,4 GB.

Agora: a base do site tem teto (os detalhes mais antigos saem, os placares ficam), o download descompacta no caminho
(sem guardar o .gz), a base cheia vai à parte só para o robô diário, os requisitos da nuvem não levam XGBoost/Gemini, e as
telas de IA/ML ficam escondidas (TIL_MOSTRAR_IA=1 mostra)."""
import gzip
import hashlib
import importlib.util
import json
import sqlite3
from datetime import date, timedelta
from pathlib import Path

import pytest

from tests.test_r27x_site import _site_isolated, hf  # noqa: F401  (fixtures)


def _big_db(path: Path, n_old=400, n_new=100, pad=2000):
    c = sqlite3.connect(path)
    c.execute("CREATE TABLE matches (match_id INTEGER PRIMARY KEY, match_date TEXT, home_team_name TEXT, "
              "away_team_name TEXT, home_score INTEGER, away_score INTEGER)")
    for t in ("match_team_stats", "match_player_stats", "match_lineups"):
        c.execute(f"CREATE TABLE {t} (match_id INTEGER, k TEXT, v TEXT)")
    old = (date.today() - timedelta(days=900)).isoformat()
    new = (date.today() - timedelta(days=20)).isoformat()
    for i in range(n_old + n_new):
        d = old if i < n_old else new
        c.execute("INSERT INTO matches VALUES (?,?,?,?,?,?)", (i, d, "A", "B", 1, 0))
        for t in ("match_team_stats", "match_player_stats", "match_lineups"):
            c.execute(f"INSERT INTO {t} VALUES (?,?,?)", (i, "x", "y" * pad))
    c.commit()
    c.close()


def test_shrink_cuts_old_details_and_keeps_every_score(tmp_path):
    from src.tools import publicar_nucleo as PN

    db = tmp_path / "n.db"
    _big_db(db)
    before = db.stat().st_size
    limit_mb = max(1, int(before * 0.4 / 1e6))
    info = PN.shrink_to(db, limit_mb, progress=lambda *_: None)
    assert db.stat().st_size <= limit_mb * 1_000_000 < before
    c = sqlite3.connect(db)
    assert c.execute("SELECT COUNT(*) FROM matches").fetchone()[0] == 500            # placares de TODAS as partidas
    kept = c.execute("SELECT MIN(m.match_date) FROM match_team_stats s JOIN matches m USING(match_id)").fetchone()[0]
    assert kept >= info["detalhes_desde"] and c.execute("PRAGMA quick_check").fetchone()[0] == "ok"


def test_shrink_does_nothing_when_it_already_fits(tmp_path):
    from src.tools import publicar_nucleo as PN

    db = tmp_path / "n.db"
    _big_db(db, n_old=5, n_new=5, pad=10)
    size = db.stat().st_size
    assert PN.shrink_to(db, 1000, progress=lambda *_: None)["detalhes_desde"] is None and db.stat().st_size == size


class _Resp:
    def __init__(self, data: bytes, status=200):
        self.data, self.status_code, self.headers = data, status, {"content-length": str(len(data))}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return self.data

    def iter_bytes(self, n):
        for i in range(0, len(self.data), 7):                       # pedaços pequenos e desalinhados
            yield self.data[i:i + 7]


def _repo(data: bytes):
    from src.tools.hf_http import HFRepo

    r = HFRepo.__new__(HFRepo)
    r.repo, r.kind, r.rev, r._tok = "u/d", "dataset", "main", ""

    class _H:
        def stream(self, *a, **k):
            return _Resp(data)

    r.http = _H()
    return r


def test_download_gunzip_writes_only_the_open_file_with_both_hashes(tmp_path):
    raw = b"SQLite format 3\x00" + bytes(range(256)) * 300
    gz = gzip.compress(raw)
    out = tmp_path / "base.db"
    got = _repo(gz).download_gunzip("site/nucleo.db.gz", out)
    assert out.read_bytes() == raw and list(tmp_path.iterdir()) == [out]            # nenhum .gz no disco
    assert got["sha256"] == hashlib.sha256(gz).hexdigest()
    assert got["sha256_descompactado"] == hashlib.sha256(raw).hexdigest() and got["bytes_descompactado"] == len(raw)


@pytest.mark.parametrize("payload,msg", [(gzip.compress(b"abc" * 5000)[:-40], "incompleto"),
                                         (b"<!doctype html>login", "sha256")])
def test_download_gunzip_refuses_bad_payload_and_leaves_nothing(tmp_path, payload, msg):
    from src.tools.hf_http import HFError

    out = tmp_path / "base.db"
    with pytest.raises(HFError, match=msg):
        _repo(payload).download_gunzip("site/nucleo.db.gz", out)
    assert not out.exists()


def test_site_never_downloads_the_full_work_base(tmp_path, monkeypatch, hf):
    """A base cheia (trabalho.db.gz) é só do robô: o site ignora — nem baixa, nem confere."""
    from tests.test_r27x_site import _site_ready

    BN, man = _site_ready(tmp_path, monkeypatch, hf)
    man["arquivos"]["trabalho.db.gz"] = {"sha256": "0" * 64, "bytes": 10 ** 10}
    man["versao"] = "99990101T000000Z"
    hf.files["site/manifest.json"] = json.dumps(man).encode()
    seen = []
    from src.tools import hf_http as H

    real = H.HFRepo.download_gunzip

    def spy(self, path, dest, progress=None):
        seen.append(path)
        return real(self, path, dest, progress)

    monkeypatch.setattr(H.HFRepo, "download_gunzip", spy)
    BN.ensure_site(force_check=True)
    assert not any("trabalho" in p for p in seen)


def test_package_keeps_full_base_for_the_robot_and_a_small_one_for_the_site(tmp_path, monkeypatch):
    from src.tools import site_pacote as SP

    monkeypatch.chdir(tmp_path)
    full = tmp_path / "full.db"
    _big_db(full)
    limit = max(1, int(full.stat().st_size * 0.4 / 1e6))
    man = SP.build(None, 3, with_artifacts=False, out_dir=tmp_path / "out", progress=lambda *_: None,
                   nucleo_ready=full, max_mb=limit)
    files = man["arquivos"]
    assert set(files) == {"nucleo.db.gz", "trabalho.db.gz"} and man["teto_mb"] == limit and man["detalhes_desde"]
    assert files["nucleo.db.gz"]["bytes_descompactado"] <= limit * 1_000_000 < files["trabalho.db.gz"]["bytes_descompactado"]
    assert not (tmp_path / "out" / "nucleo_site.db").exists()                       # cópia cortada não sobra


def test_cloud_requirements_leave_out_what_the_site_does_not_use():
    spec = importlib.util.spec_from_file_location("cfg", "scripts/site_config_nuvem.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    site = m.cloud_requirements(Path("requirements.txt").read_text(encoding="utf-8"))
    pkgs = {m._pkg(l) for l in site.splitlines() if l.strip() and not l.startswith("#")}
    assert not pkgs & {"xgboost", "google-genai", "pytest", "fastapi", "uvicorn"}
    assert {"streamlit", "pandas", "numpy", "scikit-learn", "httpx", "authlib"} <= pkgs
    assert m.cloud_requirements(site) == site


def test_supervised_module_imports_without_xgboost(monkeypatch):
    import builtins
    import sys

    real = builtins.__import__

    def no_xgb(name, *a, **k):
        if name.split(".")[0] == "xgboost":
            raise ImportError("sem xgboost (site)")
        return real(name, *a, **k)

    monkeypatch.setattr(builtins, "__import__", no_xgb)
    monkeypatch.delitem(sys.modules, "src.machine_learning.supervised", raising=False)
    import src.machine_learning.supervised as S

    assert S.XGBClassifier is None
    monkeypatch.delitem(sys.modules, "src.machine_learning.supervised", raising=False)


def test_ai_pages_are_hidden_unless_asked(monkeypatch):
    from src.ui import ai_visibility as A

    class P:
        def __init__(self, u):
            self.url_path = u

    pages = [P(u) for u in ("como-a-ia-aprende", "ml", "analista-tecnico", "dados", "laboratorio")]
    monkeypatch.delenv("TIL_MOSTRAR_IA", raising=False)
    assert [p.url_path for p in A.menu_pages(pages)] == ["dados", "laboratorio"]
    monkeypatch.setenv("TIL_MOSTRAR_IA", "1")
    assert len(A.menu_pages(pages)) == 5


def test_site_uses_light_sqlite_memory_but_the_robot_does_not(monkeypatch):
    from src.data_hub import db as D

    for k in ("TIL_SITE_REPO", "TIL_SITE", "TIL_POUCA_MEMORIA", "GITHUB_ACTIONS"):
        monkeypatch.delenv(k, raising=False)
    assert not D.light_memory()
    monkeypatch.setenv("TIL_SITE_REPO", "u/d")
    assert D.light_memory()
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    assert not D.light_memory()


def test_boot_log_never_prints_secrets(monkeypatch, capsys):
    from src.tools import baixar_nucleo as BN

    monkeypatch.setenv("HF_TOKEN", "hf_" + "s" * 34)
    BN.boot_log("abrindo o site")
    out = capsys.readouterr().out
    assert out.startswith("[site]") and "disco livre" in out and "hf_" not in out


def _daily(monkeypatch, tmp_path, man, run_ok=True):
    from src.tools import site_atualizar as SA
    from src.tools import site_pacote as SP
    from tests.test_r27x_site import _db

    monkeypatch.setattr(SP, "OUT_DIR", tmp_path)

    def fake_fetch(dest_dir=None, **k):
        _db(Path(dest_dir) / "nucleo.db")
        return dict(man)

    monkeypatch.setattr(SP, "fetch", fake_fetch)
    import src.tools.sync_silencioso as SS

    monkeypatch.setattr(SS, "catch_up", lambda **k: {"dias": 0})
    calls, built, sent = [], [], []
    monkeypatch.setattr(SA, "_run", lambda args, label, t: calls.append(args[1]) or {
        "etapa": label, "estado": SA.COM_DADOS if run_ok else SA.FALHOU, "codigo": 0 if run_ok else 1})
    monkeypatch.setattr(SP, "build", lambda *a, **k: built.append(k))
    monkeypatch.setattr(SP, "send", lambda *a, **k: sent.append(1))
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("HF_TOKEN", "teste-sem-valor")             # r28n: sem o segredo o robô para (SKIPPED)
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path / "resumo.md"))
    # r28n: todas as etapas falharam e nada mudou = FAILED (saída 1); senão PUBLISHED/NO_NEW_DATA (saída 0)
    assert SA.main([]) == (0 if run_ok else 1)
    return calls, built, sent


def test_daily_robot_rebuilds_scout_and_uses_espn(monkeypatch, tmp_path):
    from datetime import datetime, timezone

    old = datetime(2026, 1, 1, tzinfo=timezone.utc).isoformat()
    calls, built, sent = _daily(monkeypatch, tmp_path, {"versao": "v", "perfil": "B", "teto_mb": 900,
                                                        "atualizado_em_scout": old})
    assert "src.data_hub.sync" in calls and "src.scout.snapshot" in calls and "src.scout.evaluation" in calls
    assert built and built[0]["with_artifacts"] is True and built[0]["max_mb"] == 900 and sent


def test_daily_robot_rebuilds_an_old_package_without_cap_even_with_nothing_new(monkeypatch, tmp_path):
    from datetime import datetime, timezone

    now = datetime.now(timezone.utc).isoformat()
    calls, built, sent = _daily(monkeypatch, tmp_path, {"versao": "v", "perfil": "B", "atualizado_em_scout": now})
    assert "src.scout.snapshot" not in calls                      # Scout de hoje: não refaz
    assert built and built[0]["with_artifacts"] is False and sent  # mas a base de 3,4 GB ganha o teto já


def test_daily_robot_keeps_old_scout_when_rebuild_fails(monkeypatch, tmp_path):
    calls, built, sent = _daily(monkeypatch, tmp_path, {"versao": "v", "perfil": "B", "teto_mb": 900}, run_ok=False)
    assert "src.scout.snapshot" in calls and not built and not sent   # nada novo e Scout falhou: o publicado continua
