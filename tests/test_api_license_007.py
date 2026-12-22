"""API-LICENSE-007 — licença por fonte no caminho SQLite da API (fila da Mesa, §23 item 5).

Fonte HOLD/EXCLUDE (ou desconhecida) é barrada ANTES de contagem, ordenação e paginação: ela não ocupa vaga de página,
não aparece em /sources e a partida dela responde 404 como se não existisse. `TIL_API_FONTES=todas` = API privada.
"""
import sqlite3

import pytest
from fastapi.testclient import TestClient

from apps.api.main import create_app
from src.data_hub import license_policy as lic

ROWS = [  # as mais recentes são de fontes barradas: sem o filtro antes do LIMIT, a 1ª página viria vazia
    (1, "L", "2026", "2026-11-30", "A", "B", 1, 0, "BOXSCORE", "fotmob"),
    (2, "L", "2026", "2026-11-29", "C", "D", 0, 0, "BOXSCORE", "espn"),
    (3, "L", "2026", "2026-11-28", "E", "F", 2, 1, "EVENTS", "statsbomb"),
    (4, "L", "2026", "2026-11-27", "G", "H", 1, 1, "RESULT", None),
    (5, "L", "2026", "2026-11-26", "I", "J", 3, 0, "RESULT", "fonte_nova"),
    (6, "L", "2026", "2026-11-25", "K", "M", 1, 2, "RESULT", "openfootball"),
    (7, "L", "2018", "2018-05-01", "N", "O", 0, 1, "EVENTS", "wyscout"),
    (8, "L", "2026", "2026-11-24", "P", "Q", 2, 2, "RESULT", "OpenFootball"),
]


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.delenv("TIL_API_FONTES", raising=False)
    db = tmp_path / "api.sqlite"
    with sqlite3.connect(db) as c:
        c.execute("create table matches (match_id integer primary key, competition_name text, season_name text, "
                  "match_date text, home_team_name text, away_team_name text, home_score integer, away_score integer, "
                  "data_level text, data_source text)")
        c.executemany("insert into matches values (?,?,?,?,?,?,?,?,?,?)", ROWS)
        c.execute("CREATE TABLE match_team_stats (match_id INTEGER, team_name TEXT, stats_json TEXT)")
        c.execute("CREATE TABLE match_player_stats (match_id INTEGER, team_name TEXT, player_name TEXT, stats_json TEXT)")
    return TestClient(create_app(db))


def test_policy_table_and_unknown_is_hold():
    assert lic.level("openfootball") == lic.ALLOW and lic.level("wyscout") == lic.ATTRIB
    assert lic.level("statsbomb") == lic.HOLD and lic.level("fotmob") == lic.EXCLUDE
    assert lic.level(None) == lic.level("") == lic.level("fonte_nova") == lic.HOLD


def test_blocked_sources_never_take_a_page_slot(client):
    r = client.get("/api/v1/matches", params={"limit": 2, "offset": 0}).json()
    assert [i["match_id"] for i in r["items"]] == [6, 8]          # 1–5 são barradas e não consomem as 2 vagas
    r2 = client.get("/api/v1/matches", params={"limit": 2, "offset": 2}).json()
    assert [i["match_id"] for i in r2["items"]] == [7]
    assert r2["items"][0]["attribution"].startswith("Wyscout") and r["license_mode"] == "publicas"


def test_asking_for_a_blocked_source_returns_nothing(client):
    for src in ("fotmob", "statsbomb", "fonte_nova"):
        assert client.get("/api/v1/matches", params={"data_source": src}).json()["items"] == []


def test_sources_count_only_public(client):
    items = {i["source"]: i for i in client.get("/api/v1/sources").json()["items"]}
    assert set(items) <= {"openfootball", "OpenFootball", "wyscout"}
    assert sum(i["matches"] for i in items.values()) == 3
    assert items["wyscout"]["license"] == lic.ATTRIB and "attribution" in items["wyscout"]


def test_match_of_blocked_source_is_404_on_every_ai_route(client):
    for mid in (1, 3, 4, 5):
        assert client.get(f"/api/v1/matches/{mid}/report").status_code == 404
        assert client.post("/api/v1/ai/lab/ask", json={"match_id": mid, "question": "quem venceu?"}).status_code == 404


def test_owner_private_mode_sees_everything(client, monkeypatch):
    import apps.api.main as api_main

    monkeypatch.setenv("TIL_API_FONTES", "todas")
    # rodada 28v (TIL-SEC-089): sem autenticação configurada, "todas" fecha (503); anônimo nunca vê (401)
    assert client.get("/api/v1/matches").status_code == 503
    monkeypatch.setenv("SUPABASE_URL", "https://exemplo.invalid")
    assert client.get("/api/v1/matches").status_code == 401
    monkeypatch.setattr(api_main, "current_user", lambda cred: {"id": "dono", "email": None, "role": "admin"})
    r = client.get("/api/v1/matches", params={"limit": 100}).json()
    assert len(r["items"]) == len(ROWS) and r["license_mode"] == "todas"
    monkeypatch.setenv("TIL_API_FONTES", "tudo")                 # valor desconhecido = público (falha fechada)
    assert len(client.get("/api/v1/matches", params={"limit": 100}).json()["items"]) == 3
