"""Rodada 28p (Mesa #33): toda rota da API tem decisão de exposição; as pesadas exigem login com TIL_API_PRIVADA=1."""
import sqlite3

import pytest
from fastapi.testclient import TestClient

from apps.api.main import create_app
from apps.api.policy import ROUTE_POLICY


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.delenv("TIL_API_FONTES", raising=False)
    db = tmp_path / "api.sqlite"
    with sqlite3.connect(db) as c:
        c.execute("create table matches (match_id integer primary key, competition_name text, season_name text, "
                  "match_date text, home_team_name text, away_team_name text, home_score integer, away_score integer, "
                  "data_level text, data_source text)")
        c.execute("insert into matches values (1,'L','2026','2026-11-25','K','M',1,2,'RESULT','openfootball')")
    return create_app(db)


def _routes(app):
    out = set()
    for r in app.routes:
        for m in getattr(r, "methods", None) or ():
            if m in ("GET", "POST", "PUT", "DELETE", "PATCH") and not r.path.startswith(("/docs", "/openapi", "/redoc")):
                out.add((m, r.path))
    return out


def test_every_route_has_a_decision(app):
    assert _routes(app) == set(ROUTE_POLICY)


def test_policy_doc_lists_every_route():
    from pathlib import Path

    doc = (Path(__file__).resolve().parents[1] / "docs" / "API_POLITICA.md").read_text(encoding="utf-8")
    for method, path in ROUTE_POLICY:
        shown = path.replace("{match_id}", "{id}")
        assert f"`{method} {shown}`" in doc, (method, path)


HEAVY_CALLS = {
    "/api/v1/ai/lab/ask": ("post", {"match_id": 1, "question": "quem jogou melhor?"}),
    "/api/v1/matches/{match_id}/report": ("get", None),
    "/api/v1/ai/genetic/lineup": ("post", {"formation": "4-3-3", "players": [], "findings": []}),
}


def test_heavy_routes_need_token_when_private(app, monkeypatch):
    monkeypatch.setenv("TIL_API_PRIVADA", "1")
    c = TestClient(app)
    heavy = [p for (m, p), cat in ROUTE_POLICY.items() if cat == "PESADA"]
    assert set(heavy) == set(HEAVY_CALLS)
    for path in heavy:
        verb, body = HEAVY_CALLS[path]
        url = path.replace("{match_id}", "1")
        r = c.post(url, json=body) if verb == "post" else c.get(url)
        assert r.status_code == 401, (path, r.status_code)


def test_public_routes_open_when_private(app, monkeypatch):
    monkeypatch.setenv("TIL_API_PRIVADA", "1")
    c = TestClient(app)
    assert c.get("/healthz").status_code == 200
    assert c.get("/api/v1/matches").status_code == 200
    assert c.get("/api/v1/sources").status_code == 200
    assert c.get("/api/v1/models").status_code == 200
    assert c.post("/api/v1/ai/fuzzy/player", json={"defensive_intensity": 50, "pass_accuracy": 80}).status_code == 200
    assert c.get("/api/v1/me").status_code == 401


def test_heavy_routes_open_by_default_but_license_holds(app, monkeypatch):
    monkeypatch.delenv("TIL_API_PRIVADA", raising=False)
    c = TestClient(app)
    assert c.get("/api/v1/me").status_code == 401                  # login sempre
    r = c.get("/api/v1/matches/999/report")                         # inexistente/barrada = 404, nunca 401
    assert r.status_code == 404
