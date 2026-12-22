"""Rodada 27y — site independente do PC: perfis de licença (A público × B privado), trava do site privado,
frescor dos dados e registro de licenças."""
import sqlite3
from datetime import date
from pathlib import Path

import pytest


def _full_db(path: Path) -> None:
    c = sqlite3.connect(path)
    c.execute("CREATE TABLE matches (match_id INTEGER, match_date TEXT, home_team_name TEXT, away_team_name TEXT, "
              "home_score INTEGER, away_score INTEGER, data_source TEXT, last_synced TEXT)")
    c.execute("CREATE TABLE match_team_stats (match_id INTEGER, team_name TEXT, x REAL)")
    c.execute("CREATE TABLE fotmob_rosters (team TEXT, player TEXT)")
    c.execute("CREATE TABLE tm_clubes (nome TEXT)")
    rows = [(1, "2026-11-01", "openfootball"), (2, "2026-11-02", "fotmob"), (3, "2026-11-03", "espn"),
            (4, "2026-11-04", "wyscout"), (5, "2026-11-05", "statsbomb"), (6, "2026-11-06", "INTL"),
            (7, "2026-11-07", None)]
    for mid, d, src in rows:
        c.execute("INSERT INTO matches VALUES (?,?,?,?,?,?,?,?)", (mid, d, "A", "B", 1, 0, src, d))
        c.execute("INSERT INTO match_team_stats VALUES (?,?,?)", (mid, "A", 1.0))
    c.execute("INSERT INTO fotmob_rosters VALUES ('Cruzeiro','Kaiki')")
    c.execute("INSERT INTO tm_clubes VALUES ('Cruzeiro')")
    c.commit()
    c.close()


def test_public_profile_keeps_only_open_license_matches(tmp_path):
    from src.tools import publicar_nucleo as PN

    src, out = tmp_path / "full.db", tmp_path / "pub.db"
    _full_db(src)
    PN.build(src, out, years=3, progress=lambda *_: None, profile="A")
    c = sqlite3.connect(out)
    srcs = sorted(r[0].lower() for r in c.execute("SELECT data_source FROM matches"))
    assert srcs == ["intl", "openfootball", "wyscout"]                       # fotmob/espn/statsbomb/vazia fora
    assert sorted(r[0] for r in c.execute("SELECT match_id FROM match_team_stats")) == [1, 4, 6]
    names = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    for t in ("fotmob_rosters", "tm_clubes"):                                # existem (esquema), mas vazias
        assert t not in names or c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] == 0
    assert dict(c.execute("SELECT chave, valor FROM site_license"))["perfil"] == "A"


def test_private_profile_keeps_everything(tmp_path):
    from src.tools import publicar_nucleo as PN

    src, out = tmp_path / "full.db", tmp_path / "priv.db"
    _full_db(src)
    PN.build(src, out, years=3, progress=lambda *_: None)
    c = sqlite3.connect(out)
    assert c.execute("SELECT COUNT(*) FROM matches").fetchone()[0] == 7
    assert c.execute("SELECT COUNT(*) FROM fotmob_rosters").fetchone()[0] == 1
    assert dict(c.execute("SELECT chave, valor FROM site_license"))["perfil"] == "B"


def test_public_package_has_no_artifacts_and_says_its_profile(tmp_path, monkeypatch):
    from src.tools import site_pacote as SP

    src = tmp_path / "full.db"
    _full_db(src)
    monkeypatch.setattr(SP, "artifact_files", lambda root=Path("."), profile="B": [] if profile == "A" else ["x"])
    man = SP.build(src, 3, with_artifacts=True, out_dir=tmp_path / "pkg", progress=lambda *_: None, profile="A")
    assert man["perfil"] == "A" and man["partidas"] == 3
    assert man["arquivos"][SP.ART_TGZ]["arquivos"] == 0
    assert SP.allowed_patterns("A") == []                                   # nenhum derivado liberado no público


def test_public_site_refuses_private_package(tmp_path, monkeypatch):
    import json

    from src.tools import baixar_nucleo as BN
    from src.tools import hf_http as H

    class R:
        def __init__(self, *a, **k):
            pass

        def read_text(self, path):
            return json.dumps({"versao": "20261205T000000Z", "perfil": "B", "arquivos": {}})

    monkeypatch.setattr(H, "HFRepo", R)
    monkeypatch.setenv("TIL_SITE_PERFIL", "A")
    monkeypatch.chdir(tmp_path)
    with pytest.raises(RuntimeError, match="perfil PÚBLICO"):
        BN._prepare("dono/repo", None, True)


def test_daily_update_does_nothing_on_public_profile(monkeypatch, tmp_path, capsys):
    from src.tools import site_atualizar as SA
    from src.tools import site_pacote as SP

    monkeypatch.setattr(SP, "OUT_DIR", tmp_path)
    monkeypatch.setattr(SP, "fetch", lambda dest_dir=None, **k: {"versao": "v", "perfil": "A"})
    called = []
    monkeypatch.setattr(SP, "send", lambda *a, **k: called.append(1))
    assert SA.main(["--sem-enviar"]) == 0
    assert "Perfil PÚBLICO" in capsys.readouterr().out and not called


@pytest.mark.parametrize("env,expected", [
    ({"TIL_SITE_REPO": "dono/repo"}, True),                                   # site privado (padrão B)
    ({"TIL_SITE_REPO": "dono/repo", "TIL_SITE_PERFIL": "A"}, False),          # site público
    ({}, False),                                                              # PC do dono
    ({"TIL_NUCLEO_URL": "https://x/n.db.gz"}, True),                          # caminho antigo também é site
])
def test_private_site_requires_a_lock(monkeypatch, env, expected):
    from src.ui import gate

    for k in ("TIL_SITE_REPO", "TIL_SITE", "TIL_SITE_PERFIL", "TIL_NUCLEO_URL"):
        monkeypatch.delenv(k, raising=False)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    assert gate.site_requires_lock() is expected


def test_freshness_flags_stopped_live_sources():
    from src.data_hub.freshness import headline, report

    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE matches (match_id INTEGER, match_date TEXT, home_score INTEGER, data_source TEXT, "
              "last_synced TEXT)")
    c.executemany("INSERT INTO matches VALUES (?,?,?,?,?)", [
        (1, "2026-12-04", 1, "fotmob", "2026-12-04T10:00"),
        (2, "2026-11-20", 2, "espn", "2026-11-20T10:00"),
        (3, "2026-12-10", None, "espn", "2026-11-20T10:00"),                 # jogo futuro sem placar não conta
        (4, "2018-07-15", 4, "statsbomb", "2025-01-01"),
    ])
    rows = {r["fonte"]: r for r in report(c, today=date(2026, 12, 5))}
    assert rows["fotmob"]["situacao"] == "em dia" and rows["fotmob"]["dias_sem_jogo"] == 1
    assert rows["espn"]["situacao"] == "parada" and rows["espn"]["ultimo_jogo"] == "2026-11-20"
    assert rows["statsbomb"]["situacao"] == "histórica"
    assert headline(list(rows.values())).startswith("Atenção: espn")


def test_license_registry_covers_every_policy_source():
    from src.data_hub import license_policy as lic

    names = {r["fonte"] for r in lic.REGISTRY}
    assert set(lic.POLICY) <= names
    pub = {r["fonte"] for r in lic.registry_rows("A") if r["no_site"] == "sim"}
    # rodada 29: skillcorner (MIT, com crédito) entrou como ALLOW_WITH_ATTRIBUTION
    assert pub == set(lic.public_sources()) == {"openfootball", "intl", "wyscout", "skillcorner"}
    assert all(r["no_site"] == "sim" for r in lic.registry_rows("B"))
