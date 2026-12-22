"""Rodada 28v — segurança, autenticação e contratos da API.

TIL-SEC-089  fontes privadas (`TIL_API_FONTES=todas`) nunca saem sem login, em nenhuma rota; configuração insegura não sobe.
TIL-SEC-090  cadastro de conta com freio por origem, mensagem que não confirma e-mail, sem duplicata na corrida.
TIL-SEC-082  o gate REAL (src.ui.gate.require) rodando o app.py inteiro pelo AppTest do Streamlit.
TIL-API-109  paginação por cursor, filtro de texto, envelope de erro; /readyz com estados (parte servidor do REACT-103/104).

Nenhum teste abre .env, a base real ou a rede: bases temporárias (tmp_path), chaves RSA geradas na hora.
"""
from __future__ import annotations

import logging
import sqlite3
import threading
import time

import jwt
import pytest
from fastapi.testclient import TestClient

from apps.api import auth as api_auth
from apps.api.main import create_app
from apps.api.policy import ROUTE_POLICY

URL = "https://supabase.exemplo.invalid"

PUBLIC_ROWS = [
    (6, "Brasileirão", "2026", "2026-11-25", "São Paulo", "Grêmio", 1, 2, "RESULT", "openfootball"),
    (7, "Copa 2018", "2018", "2018-05-01", "N", "O", 0, 1, "EVENTS", "wyscout"),
    (8, "Brasileirão", "2026", "2026-11-24", "Palmeiras", "Cruzeiro", 2, 2, "RESULT", "OpenFootball"),
    (9, "Brasileirão", "2026", None, "Bahia", "Vitória", 0, 0, "RESULT", "openfootball"),
    (10, "Brasileirão", "2026", "2026-11-24", "Santos", "Sport", 3, 1, "RESULT", "openfootball"),
    (11, "Liga 100%_x", "2026", "2026-10-01", "Ceará", "Fortaleza", 1, 1, "RESULT", "intl"),
]
PRIVATE_ROWS = [
    (1, "Brasileirão", "2026", "2026-11-30", "São Paulo", "Flamengo", 1, 0, "BOXSCORE", "fotmob"),
    (2, "Brasileirão", "2026", "2026-11-29", "Grêmio", "Internacional", 0, 0, "BOXSCORE", "espn"),
    (3, "Copa 2022", "2022", "2022-12-18", "Argentina", "França", 3, 3, "EVENTS", "statsbomb"),
    (4, "L", "2026", "2026-11-27", "G", "H", 1, 1, "RESULT", None),
    (5, "Brasileirão", "2026", "2026-11-24", "Santos", "Bahia", 2, 0, "RESULT", "fonte_nova"),
]


def _db(path, rows):
    with sqlite3.connect(path) as c:
        c.execute("create table matches (match_id integer primary key, competition_name text, season_name text, "
                  "match_date text, home_team_name text, away_team_name text, home_score integer, away_score integer, "
                  "data_level text, data_source text)")
        c.executemany("insert into matches values (?,?,?,?,?,?,?,?,?,?)", rows)
        c.execute("CREATE TABLE match_team_stats (match_id INTEGER, team_name TEXT, stats_json TEXT)")
        c.execute("CREATE TABLE match_player_stats (match_id INTEGER, team_name TEXT, player_name TEXT, stats_json TEXT)")
    return path


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for k in ("TIL_API_FONTES", "TIL_API_PRIVADA", "SUPABASE_URL", "SUPABASE_JWT_AUDIENCE", "SUPABASE_JWT_ISSUER",
              "TIL_API_PAPEIS_PRIVADOS", "TIL_API_LIMITE"):
        monkeypatch.delenv(k, raising=False)


@pytest.fixture
def tokens(monkeypatch):
    """Supabase de mentira: chave RSA da hora, `_jwks_client` devolve a chave pública. Nenhum segredo real."""
    from cryptography.hazmat.primitives.asymmetric import rsa

    good = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    monkeypatch.setenv("SUPABASE_URL", URL)

    class _Key:
        key = good.public_key()

    class _Client:
        def get_signing_key_from_jwt(self, _tok):
            return _Key()

    monkeypatch.setattr(api_auth, "_jwks_client", lambda _url: _Client())

    def make(role="admin", exp=600, iss=None, aud="authenticated", sub="u-1", signer=None, drop=()):
        claims = {"sub": sub, "aud": aud, "iss": iss or f"{URL}/auth/v1", "exp": int(time.time()) + exp,
                  "app_metadata": {"role": role}}
        for k in drop:
            claims.pop(k, None)
        tok = jwt.encode(claims, signer or good, algorithm="RS256")
        return {"Authorization": f"Bearer {tok}"}

    make.other_key = other
    return make


DATA_CALLS = [("get", "/api/v1/matches", None), ("get", "/api/v1/sources", None),
              ("get", "/api/v1/matches/1/report", None),
              ("post", "/api/v1/ai/lab/ask", {"match_id": 1, "question": "quem venceu?"}),
              ("post", "/api/v1/ai/genetic/lineup", {"formation": "4-3-3", "players": [], "findings": []})]


def _call(c, verb, url, body, headers=None):
    return c.post(url, json=body, headers=headers or {}) if verb == "post" else c.get(url, headers=headers or {})


# ============================================================== TIL-SEC-089
def test_sec089_todas_sem_autenticacao_configurada_nao_sobe(tmp_path, monkeypatch):
    """Combinação 1: fontes 'todas' + nada de autenticação ⇒ a API recusa no início (nunca sobe aberta)."""
    db = _db(tmp_path / "a.sqlite", PUBLIC_ROWS + PRIVATE_ROWS)
    monkeypatch.setenv("TIL_API_FONTES", "todas")
    with pytest.raises(RuntimeError) as exc:
        create_app(db)
    assert "SUPABASE_URL" in str(exc.value) and URL not in str(exc.value)


def test_sec089_todas_trocado_com_processo_no_ar_fecha_tudo(tmp_path, monkeypatch):
    """Configuração mudou depois do início (sem autenticação): rotas de dados 503, /readyz 503 — nada sai."""
    c = TestClient(create_app(_db(tmp_path / "a.sqlite", PUBLIC_ROWS + PRIVATE_ROWS)))
    monkeypatch.setenv("TIL_API_FONTES", "todas")
    for verb, url, body in DATA_CALLS:
        r = _call(c, verb, url, body)
        assert r.status_code == 503, (url, r.status_code)
        assert "items" not in r.json()
    r = c.get("/readyz")
    assert r.status_code == 503 and r.json()["configuracao"] == "insegura"


def test_sec089_todas_sem_privada_exige_login_em_toda_rota_de_dados(tmp_path, monkeypatch, tokens):
    """Combinação 2: fontes 'todas', autenticação configurada, TIL_API_PRIVADA ausente ⇒ todas as rotas de dados 401."""
    monkeypatch.setenv("TIL_API_FONTES", "todas")
    c = TestClient(create_app(_db(tmp_path / "a.sqlite", PUBLIC_ROWS + PRIVATE_ROWS)))
    for verb, url, body in DATA_CALLS:
        assert _call(c, verb, url, body).status_code == 401, url
    for ok in ("/healthz", "/api/v1/models"):                       # sem dado da base: continuam abertas
        assert c.get(ok).status_code == 200
    assert c.get("/readyz").status_code == 200


def test_sec089_todas_com_privada_jwt_valido_ve_tudo(tmp_path, monkeypatch, tokens):
    """Combinação 3: 'todas' + TIL_API_PRIVADA=1 ⇒ /matches e /sources exigem JWT; dono/analista veem tudo."""
    monkeypatch.setenv("TIL_API_FONTES", "todas")
    monkeypatch.setenv("TIL_API_PRIVADA", "1")
    c = TestClient(create_app(_db(tmp_path / "a.sqlite", PUBLIC_ROWS + PRIVATE_ROWS)))
    assert c.get("/api/v1/matches").status_code == 401
    assert c.get("/api/v1/sources").status_code == 401
    for role in ("admin", "analista"):
        r = c.get("/api/v1/matches", params={"limit": 100}, headers=tokens(role))
        assert r.status_code == 200 and len(r.json()["items"]) == len(PUBLIC_ROWS + PRIVATE_ROWS)
        srcs = {i["source"] for i in c.get("/api/v1/sources", headers=tokens(role)).json()["items"]}
        assert {"fotmob", "espn", "statsbomb"} <= srcs


@pytest.mark.parametrize("bad,status", [
    ({"exp": -60}, 401),                                   # expirado
    ({"iss": "https://outro.invalid/auth/v1"}, 401),       # emissor errado
    ({"aud": "anon"}, 401),                                # público (audience) errado
    ({"drop": ("exp",)}, 401),                             # sem expiração
    ({"drop": ("sub",)}, 401),                             # sem sujeito
    ({"role": "usuario"}, 403),                            # conta comum não vê fonte privada
    ({"role": "hacker"}, 403),                             # papel desconhecido vira 'usuario'
])
def test_sec089_jwt_invalido_ou_papel_sem_acesso(tmp_path, monkeypatch, tokens, bad, status):
    monkeypatch.setenv("TIL_API_FONTES", "todas")
    c = TestClient(create_app(_db(tmp_path / "a.sqlite", PUBLIC_ROWS + PRIVATE_ROWS)))
    for url in ("/api/v1/matches", "/api/v1/sources", "/api/v1/matches/1/report"):
        r = c.get(url, headers=tokens(**bad))
        assert r.status_code == status, (url, bad, r.status_code)
        assert "items" not in r.json()


def test_sec089_assinatura_de_outra_chave_e_lixo_sao_401(tmp_path, monkeypatch, tokens):
    monkeypatch.setenv("TIL_API_FONTES", "todas")
    c = TestClient(create_app(_db(tmp_path / "a.sqlite", PUBLIC_ROWS + PRIVATE_ROWS)))
    assert c.get("/api/v1/matches", headers=tokens(signer=tokens.other_key)).status_code == 401
    assert c.get("/api/v1/matches", headers={"Authorization": "Bearer x.y.z"}).status_code == 401
    assert c.get("/api/v1/matches", headers={"Authorization": "Basic abc"}).status_code == 401


def test_sec089_papeis_privados_configuraveis(tmp_path, monkeypatch, tokens):
    monkeypatch.setenv("TIL_API_FONTES", "todas")
    monkeypatch.setenv("TIL_API_PAPEIS_PRIVADOS", "admin")
    c = TestClient(create_app(_db(tmp_path / "a.sqlite", PUBLIC_ROWS + PRIVATE_ROWS)))
    assert c.get("/api/v1/matches", headers=tokens("analista")).status_code == 403
    assert c.get("/api/v1/matches", headers=tokens("admin")).status_code == 200
    monkeypatch.setenv("TIL_API_PAPEIS_PRIVADOS", "usuario,zzz")      # o dono pode abrir para todas as contas
    assert c.get("/api/v1/matches", headers=tokens("usuario")).status_code == 200


def test_sec089_publicas_com_privada_qualquer_conta_entra_nas_pesadas(tmp_path, monkeypatch, tokens):
    """Combinação 4: fontes públicas + TIL_API_PRIVADA=1: pesadas pedem login (qualquer papel); licenciadas abertas."""
    monkeypatch.setenv("TIL_API_PRIVADA", "1")
    c = TestClient(create_app(_db(tmp_path / "a.sqlite", PUBLIC_ROWS + PRIVATE_ROWS)))
    assert c.get("/api/v1/matches/6/report").status_code == 401
    assert c.get("/api/v1/matches/1/report", headers=tokens("usuario")).status_code == 404   # privada = inexistente
    r = c.get("/api/v1/matches", params={"limit": 100}).json()
    assert {i["data_source"].lower() for i in r["items"]} <= {"openfootball", "wyscout", "intl"}


def test_sec089_publicas_padrao_hold_exclude_fora_ate_da_contagem(tmp_path):
    """Combinação 5: padrão (públicas, sem TIL_API_PRIVADA): só ALLOW/ATTRIB, contagem sem as barradas."""
    c = TestClient(create_app(_db(tmp_path / "a.sqlite", PUBLIC_ROWS + PRIVATE_ROWS)))
    items = c.get("/api/v1/matches", params={"limit": 100}).json()["items"]
    assert sorted(i["match_id"] for i in items) == sorted(r[0] for r in PUBLIC_ROWS)
    srcs = c.get("/api/v1/sources").json()["items"]
    assert sum(s["matches"] for s in srcs) == len(PUBLIC_ROWS)
    assert all(s["license"] in ("ALLOW", "ALLOW_WITH_ATTRIBUTION") for s in srcs)


def _public_snapshot(c):
    """Tudo o que um anônimo consegue ver no perfil público (páginas, cursores, filtros, contagens, erros)."""
    out = {}
    for lim in (1, 2, 3, 100):
        pages, cur, n = [], None, 0
        while n < 20:
            r = c.get("/api/v1/matches", params={"limit": lim, **({"cursor": cur} if cur else {})}).json()
            pages.append(r)
            cur, n = r["next_cursor"], n + 1
            if not r["has_more"]:
                break
        out[f"cursor{lim}"] = pages
        out[f"offset{lim}"] = [c.get("/api/v1/matches", params={"limit": lim, "offset": o}).json() for o in range(8)]
    for q in ("são paulo", "sao", "brasileirão", "Santos", "%", "_", "flamengo", "argentina"):
        out[f"q:{q}"] = c.get("/api/v1/matches", params={"q": q}).json()
    for team in ("Santos", "Bahia", "Flamengo"):
        out[f"team:{team}"] = c.get("/api/v1/matches", params={"team": team}).json()
    out["comp"] = c.get("/api/v1/matches", params={"competition": "Copa"}).json()
    for src in ("fotmob", "espn", "statsbomb", "fonte_nova", "nao_existe", "openfootball"):
        out[f"src:{src}"] = c.get("/api/v1/matches", params={"data_source": src}).json()
    for lvl in ("BOXSCORE", "EVENTS", "RESULT"):
        out[f"lvl:{lvl}"] = c.get("/api/v1/matches", params={"data_level": lvl}).json()
    out["sources"] = c.get("/api/v1/sources").json()
    for mid in (1, 2, 3, 4, 5, 999):
        r = c.get(f"/api/v1/matches/{mid}/report", headers={"X-Request-ID": "fixo"})
        out[f"report{mid}"] = (r.status_code, r.json())
    return out


def test_sec089_fonte_privada_nao_se_infere_por_contagem_pagina_cursor_ou_erro(tmp_path):
    """Mesma API, duas bases: só públicas × públicas + privadas. Tudo que o anônimo vê tem de ser IDÊNTICO."""
    only_pub = TestClient(create_app(_db(tmp_path / "pub.sqlite", PUBLIC_ROWS)))
    mixed = TestClient(create_app(_db(tmp_path / "mix.sqlite", PUBLIC_ROWS + PRIVATE_ROWS)))
    a, b = _public_snapshot(only_pub), _public_snapshot(mixed)
    assert a == b
    assert b["report1"] == b["report999"] == (404, b["report999"][1])       # privada responde igual a inexistente


def test_sec089_rota_sem_decisao_e_recusada(tmp_path):
    app = create_app(_db(tmp_path / "a.sqlite", PUBLIC_ROWS))

    @app.get("/api/v1/rota_esquecida")
    def _esquecida():
        return {"vazou": True}

    r = TestClient(app).get("/api/v1/rota_esquecida")
    assert r.status_code == 403 and "vazou" not in r.text


def test_sec089_toda_rota_de_dados_passa_pela_guarda_central(tmp_path):
    """A guarda é dependência do APP inteiro (não de cada rota): uma rota nova herda a regra sem ninguém lembrar."""
    app = create_app(_db(tmp_path / "a.sqlite", PUBLIC_ROWS))
    names = {getattr(d.dependency, "__name__", "") for d in app.router.dependencies}
    assert "_guard" in names
    assert set(ROUTE_POLICY)                                                # o teste da 28p continua valendo


# ============================================================== TIL-API-109 (+ parte servidor do REACT-103)
def _all_by_offset(c):
    return [i["match_id"] for i in c.get("/api/v1/matches", params={"limit": 100}).json()["items"]]


def test_api109_cursor_percorre_tudo_sem_repetir_e_na_mesma_ordem(tmp_path):
    c = TestClient(create_app(_db(tmp_path / "a.sqlite", PUBLIC_ROWS)))
    expected = _all_by_offset(c)
    assert expected[-1] == 9                                               # data vazia vai para o fim, determinístico
    assert expected.index(10) < expected.index(8)                         # mesma data: id maior primeiro
    for lim in (1, 2, 4):
        got, cur = [], None
        while True:
            r = c.get("/api/v1/matches", params={"limit": lim, **({"cursor": cur} if cur else {})}).json()
            got += [i["match_id"] for i in r["items"]]
            if not r["has_more"]:
                assert r["next_cursor"] is None
                break
            cur = r["next_cursor"]
        assert got == expected, lim


def test_api109_cursor_estavel_quando_entra_partida_nova(tmp_path):
    db = _db(tmp_path / "a.sqlite", PUBLIC_ROWS)
    c = TestClient(create_app(db))
    p1 = c.get("/api/v1/matches", params={"limit": 2}).json()
    with sqlite3.connect(db) as conn:                                     # partida nova no topo durante a navegação
        conn.execute("insert into matches values (50,'L','2026','2026-12-20','X','Y',0,0,'RESULT','openfootball')")
    p2 = c.get("/api/v1/matches", params={"limit": 2, "cursor": p1["next_cursor"]}).json()
    ids1, ids2 = [i["match_id"] for i in p1["items"]], [i["match_id"] for i in p2["items"]]
    assert not set(ids1) & set(ids2) and 50 not in ids2
    off2 = c.get("/api/v1/matches", params={"limit": 2, "offset": 2}).json()   # offset repete (o cursor não)
    assert set(i["match_id"] for i in off2["items"]) & set(ids1)


def test_api109_offset_continua_compativel_e_ganha_has_more(tmp_path):
    c = TestClient(create_app(_db(tmp_path / "a.sqlite", PUBLIC_ROWS)))
    r = c.get("/api/v1/matches", params={"limit": 2, "offset": 0}).json()
    assert set(r) >= {"items", "limit", "offset", "license_mode", "next_cursor", "has_more"}
    assert r["has_more"] is True and r["offset"] == 0
    last = c.get("/api/v1/matches", params={"limit": 2, "offset": 4}).json()
    assert last["has_more"] is False and last["next_cursor"] is None


@pytest.mark.parametrize("bad", ["lixo", "eyJ4IjoxfQ", "a" * 300, "e30"])
def test_api109_cursor_invalido_400_com_envelope(tmp_path, bad):
    c = TestClient(create_app(_db(tmp_path / "a.sqlite", PUBLIC_ROWS)))
    r = c.get("/api/v1/matches", params={"cursor": bad})
    assert r.status_code in (400, 422)
    body = r.json()
    assert body["error"]["status"] == r.status_code and body["error"]["code"] and "detail" in body


def test_api109_cursor_com_offset_e_recusado(tmp_path):
    c = TestClient(create_app(_db(tmp_path / "a.sqlite", PUBLIC_ROWS)))
    cur = c.get("/api/v1/matches", params={"limit": 1}).json()["next_cursor"]
    r = c.get("/api/v1/matches", params={"cursor": cur, "offset": 3})
    assert r.status_code == 400 and r.json()["error"]["code"] == "cursor_com_offset"


def test_api109_filtro_de_texto_por_time_e_competicao(tmp_path):
    c = TestClient(create_app(_db(tmp_path / "a.sqlite", PUBLIC_ROWS)))

    def ids(**p):
        return sorted(i["match_id"] for i in c.get("/api/v1/matches", params=p).json()["items"])

    assert ids(q="sao paulo") == ids(q="SÃO PAULO") == [6]                 # sem acento e sem caixa
    assert ids(q="gremio") == [6] and ids(team="Grêmio") == [6]
    assert ids(team="santos") == [10]
    assert ids(competition="copa") == [7]
    assert ids(q="brasileirao", team="bahia") == [9]
    assert ids(q="%") == [11] and ids(q="_x") == [11]                      # curinga do LIKE é texto, não "tudo"
    assert ids(q="ninguem") == []
    assert c.get("/api/v1/matches", params={"q": "x" * 81}).status_code == 422


def test_api109_envelope_de_erro_em_404_e_422(tmp_path):
    c = TestClient(create_app(_db(tmp_path / "a.sqlite", PUBLIC_ROWS)))
    r = c.get("/api/v1/matches/999/report")
    err = dict(r.json()["error"])
    assert err.pop("request_id") == r.headers["x-request-id"]
    assert r.status_code == 404 and err == {"status": 404, "code": "nao_encontrado", "message": "Partida não encontrada."}
    assert r.json()["detail"] == "Partida não encontrada."                   # compatível com quem lia 'detail'
    r = c.get("/api/v1/matches", params={"limit": 0})
    assert r.status_code == 422 and r.json()["error"]["code"] == "entrada_invalida"
    assert isinstance(r.json()["detail"], list)


def test_api109_busca_volta_na_resposta_como_o_cliente_react_espera(tmp_path):
    c = TestClient(create_app(_db(tmp_path / "a.sqlite", PUBLIC_ROWS)))
    r = c.get("/api/v1/matches", params={"q": "São Paulo", "limit": 1}).json()
    assert r["q"] == "São Paulo" and isinstance(r["has_more"], bool) and "next_cursor" in r
    assert c.get("/api/v1/matches").json()["q"] is None


def test_api109_x_request_id_no_registro_no_cabecalho_e_no_erro(tmp_path, caplog):
    caplog.set_level(logging.INFO, logger="til.api")
    c = TestClient(create_app(_db(tmp_path / "a.sqlite", PUBLIC_ROWS)))
    r = c.get("/api/v1/matches/999/report", headers={"X-Request-ID": "web-abc_123"})
    assert r.headers["x-request-id"] == "web-abc_123" and r.json()["error"]["request_id"] == "web-abc_123"
    assert "id=web-abc_123" in caplog.text and "status=404" in caplog.text
    r = c.get("/api/v1/matches", params={"limit": 0}, headers={"X-Request-ID": "x" * 65})   # inválido = id novo
    rid = r.headers["x-request-id"]
    assert rid != "x" * 65 and r.json()["error"]["request_id"] == rid
    r = c.get("/api/v1/matches", params={"q": "segredo"}, headers={"X-Request-ID": "<script>"})
    assert r.status_code == 200 and r.headers["x-request-id"] != "<script>"
    assert "segredo" not in caplog.text and "<script>" not in caplog.text


# ============================================================== TIL-REACT-104 (parte servidor): /readyz com estados
def test_readyz_estados_sem_caminho(tmp_path):
    missing = tmp_path / "pasta_secreta" / "base.sqlite"
    r = TestClient(create_app(missing)).get("/readyz")
    assert r.status_code == 503 and r.json()["processo"] == "vivo" and r.json()["base"] == "ausente"
    assert "pasta_secreta" not in r.text and str(tmp_path) not in r.text
    missing.parent.mkdir()
    (missing.parent / "base.sqlite.partial").write_bytes(b"baixando")
    r = TestClient(create_app(missing)).get("/readyz")
    assert r.status_code == 503 and r.json()["base"] == "em_preparo"
    ok = _db(tmp_path / "ok.sqlite", PUBLIC_ROWS)
    r = TestClient(create_app(ok)).get("/readyz")
    assert r.status_code == 200 and r.json()["status"] == "ready" and r.json()["base"] == "pronta"
    assert str(tmp_path) not in r.text


def test_readyz_base_corrompida_e_503_nao_500(tmp_path):
    bad = tmp_path / "ruim.sqlite"
    bad.write_bytes(b"isto nao e um sqlite " * 500)
    r = TestClient(create_app(bad), raise_server_exceptions=False).get("/readyz")
    assert r.status_code == 503 and r.json()["base"] == "corrompida"
    assert "ruim.sqlite" not in r.text


def test_readyz_quick_check_fica_em_cache(tmp_path, monkeypatch):
    from apps.api import main as M

    ok = _db(tmp_path / "ok.sqlite", PUBLIC_ROWS)
    seen = []
    real = M._connect_read_only

    class Spy:
        def __init__(self, conn):
            self.conn = conn

        def execute(self, sql, *a):
            seen.append(sql)
            return self.conn.execute(sql, *a)

        def __getattr__(self, n):
            return getattr(self.conn, n)

    monkeypatch.setattr(M, "_connect_read_only", lambda p: Spy(real(p)))
    c = TestClient(create_app(ok))
    for _ in range(5):
        assert c.get("/readyz").status_code == 200
    assert sum("quick_check" in s for s in seen) == 1


# ============================================================== TIL-SEC-090: cadastro
@pytest.fixture
def contas(tmp_path, monkeypatch):
    from src.ui import accounts as A

    monkeypatch.setattr(A, "DB_PATH", tmp_path / "contas.db")
    monkeypatch.setattr(A, "SECRET_PATH", tmp_path / "segredo.bin")
    monkeypatch.setattr(A, "_MEM", {})
    monkeypatch.delenv("TIL_CONVITE", raising=False)
    monkeypatch.delenv("TIL_DONO_EMAIL", raising=False)
    return A


def test_sec090_email_repetido_nao_e_confirmado(contas):
    A = contas
    assert A.create_account("Ana", "ana@x.com", "senha1234") == ""
    dup = A.create_account("Outra", "ANA@x.com", "outra-senha-99")
    assert dup and "existe" not in dup.lower() and "ana@x.com" not in dup.lower()
    assert dup == A.SIGNUP_GENERIC


def test_sec090_cadastro_em_massa_da_mesma_origem_trava(contas):
    A = contas
    key = "cadastro|1.2.3.4"
    results = [A.signup(f"Robô {i}", f"robo{i}@x.com", "senha1234", "", key=key) for i in range(12)]
    created = [r for r in results if r == ""]
    assert len(created) == A.SIGNUP_FREE                                   # depois disso, espera
    assert all("Muitas tentativas" in r for r in results[A.SIGNUP_FREE:])
    assert len(A.list_accounts()) == A.SIGNUP_FREE
    assert A.signup("Gente", "gente@x.com", "senha1234", "", key="cadastro|5.6.7.8") == ""   # outra origem livre


def test_sec090_convite_invalido_conta_tentativa_e_nao_cria(contas, monkeypatch):
    A = contas
    monkeypatch.setenv("TIL_CONVITE", "futebol2026")
    key = "cadastro|9.9.9.9"
    out = [A.signup("Ana", f"a{i}@x.com", "senha1234", "chute", key=key) for i in range(8)]
    assert "convite" in out[0].lower() and A.list_accounts() == []
    assert any("Muitas tentativas" in r for r in out)
    assert "Muitas tentativas" in A.signup("Ana", "a@x.com", "senha1234", "futebol2026", key=key)   # travou mesmo


def test_sec090_corrida_cria_uma_conta_so_sem_erro(contas):
    A = contas
    A.create_account("Zé", "warmup@x.com", "senha1234")                    # tabela criada antes da corrida
    out, errs = [], []
    start = threading.Barrier(8)

    def go(i):
        try:
            start.wait()
            out.append(A.create_account(f"Zé {i}", "ze@x.com", "senha1234"))
        except Exception as exc:                                          # noqa: BLE001
            errs.append(exc)

    th = [threading.Thread(target=go, args=(i,)) for i in range(8)]
    [t.start() for t in th]
    [t.join() for t in th]
    assert errs == [] and out.count("") == 1 and all(o in ("", A.SIGNUP_GENERIC) for o in out)
    assert sum(1 for r in A.list_accounts() if r["email"] == "ze@x.com") == 1


def test_sec090_registro_so_com_codigo_de_motivo(contas, monkeypatch, caplog):
    A = contas
    monkeypatch.setenv("TIL_CONVITE", "codigo-secreto-77")
    caplog.set_level(logging.DEBUG)
    A.signup("Ana", "ana.privada@x.com", "senha-muito-secreta", "codigo-errado-55", key="cadastro|1.1.1.1")
    A.signup("Ana", "ana.privada@x.com", "senha-muito-secreta", "codigo-secreto-77", key="cadastro|1.1.1.2")
    A.signup("Ana", "ana.privada@x.com", "senha-muito-secreta", "codigo-secreto-77", key="cadastro|1.1.1.3")
    text = caplog.text
    assert "motivo=convite_invalido" in text and "motivo=criada" in text and "motivo=ja_existe" in text
    for secret in ("senha-muito-secreta", "codigo-secreto-77", "codigo-errado-55", "ana.privada", "1.1.1."):
        assert secret not in text


def test_sec090_dono_nao_pode_ser_bloqueado_nem_apagado(contas, monkeypatch):
    A = contas
    monkeypatch.setenv("TIL_DONO_EMAIL", "dono@x.com")
    A.create_account("Dono", "dono@x.com", "senha1234")
    A.create_account("Ana", "ana@x.com", "senha1234")
    assert A.set_status("dono@x.com", "bloqueada") and A.delete("DONO@x.com")    # recusas devolvem o motivo
    assert A.is_active("dono@x.com")
    assert A.set_status("ana@x.com", "bloqueada") == "" and not A.is_active("ana@x.com")
    assert A.delete("ana@x.com") == ""


def test_sec090_conta_pendente_nao_entra(contas):
    A = contas
    A.create_account("Ana", "ana@x.com", "senha1234")
    A.set_status("ana@x.com", "pendente")
    assert A.verify("ana@x.com", "senha1234") and not A.is_active("ana@x.com")


# ============================================================== TIL-SEC-082: o gate REAL rodando o app.py
@pytest.fixture
def app_run(monkeypatch, tmp_path):
    """Roda o app.py de verdade (AppTest) com o gate real. Trocados por espiões só: o download de verdade
    (`_boot_download`), a barra de preparo (`first_run_gate`) e a tela de carregamento (nada da base abre).
    `load_dotenv` vira nada: o teste nunca lê o .env."""
    import os

    import dotenv
    from streamlit.testing.v1 import AppTest

    from src.tools import baixar_nucleo as BN
    from src.ui import accounts as A
    from src.ui import gate, loading, warmup

    monkeypatch.setattr(dotenv, "load_dotenv", lambda *a, **k: False)
    monkeypatch.setenv("TIL_MODO_PUBLICO", "1")                     # todo acesso = visitante (como no servidor)
    monkeypatch.setenv("TIL_SENHA", "senha-de-teste-123")
    monkeypatch.delenv("TIL_CONTAS", raising=False)
    monkeypatch.delenv("TIL_CONVITE", raising=False)
    monkeypatch.setattr(A, "DB_PATH", tmp_path / "contas.db")
    monkeypatch.setattr(A, "SECRET_PATH", tmp_path / "segredo.bin")
    monkeypatch.setattr(A, "_MEM", {})
    monkeypatch.setattr(gate, "_GLOBAL_FAILS", [])
    monkeypatch.setattr(BN, "site_repo", lambda: "dono/base-privada")
    monkeypatch.setattr(BN, "active_db", lambda: None)
    monkeypatch.setitem(BN._GATE, "done", False)
    monkeypatch.setattr(BN, "_BOOT", {"started": False, "done": False, "progress": 0.0, "msg": None, "error": None})
    calls = {"prefetch": 0, "download": 0, "first_run_gate": 0, "warmup": 0}
    real_prefetch = BN.prefetch

    def spy_prefetch():
        calls["prefetch"] += 1
        real_prefetch()                                             # o prefetch e o _boot_start são os REAIS

    def spy_download(*_a, **_k):
        calls["download"] += 1
        BN._BOOT.update(done=True)

    monkeypatch.setattr(BN, "prefetch", spy_prefetch)
    monkeypatch.setattr(BN, "_boot_download", spy_download)
    monkeypatch.setattr(BN, "first_run_gate", lambda: calls.__setitem__("first_run_gate", calls["first_run_gate"] + 1))
    monkeypatch.setattr(warmup, "start", lambda *a, **k: calls.__setitem__("warmup", calls["warmup"] + 1))
    monkeypatch.setattr(loading, "splash_gate", lambda *a, **k: False)

    def new():
        return AppTest.from_file(os.path.join(os.getcwd(), "app.py"), default_timeout=60)

    def settle():
        for t in threading.enumerate():
            if t.name == "til-site-base":
                t.join(5)

    new.calls, new.settle = calls, settle
    return new


def _login(at, password):
    at.text_input[0].input(password)
    at.button[0].click()
    at.run()


def test_sec082_visitante_para_no_gate_e_nada_e_baixado(app_run):
    at = app_run()
    at.run()
    assert not at.exception and len(at.text_input) == 1                # só a caixa de senha
    _login(at, "chute-errado")
    assert [e.value for e in at.error] == ["Senha incorreta."]
    app_run.settle()
    assert app_run.calls == {"prefetch": 0, "download": 0, "first_run_gate": 0, "warmup": 0}


def test_sec082_sessao_autorizada_prepara_uma_vez(app_run):
    at = app_run()
    at.run()
    _login(at, "senha-de-teste-123")
    at.run()                                                            # mais um clique na mesma sessão
    other = app_run()                                                   # segunda aba, também autorizada
    other.run()
    _login(other, "senha-de-teste-123")
    app_run.settle()
    calls = app_run.calls
    assert not at.exception and not other.exception
    assert calls["prefetch"] >= 3 and calls["first_run_gate"] >= 3
    assert calls["download"] == 1                                       # uma preparação só, por mais abas e cliques


def test_sec082_preparo_com_erro_pode_ser_tentado_de_novo(app_run):
    from src.tools import baixar_nucleo as BN

    at = app_run()
    at.run()
    _login(at, "senha-de-teste-123")
    app_run.settle()
    BN._BOOT.update(done=True, error="falhou no meio")                 # download anterior deu erro
    at.run()
    app_run.settle()
    assert app_run.calls["download"] == 2


def test_sec082_modo_contas_visitante_sem_conta_nao_prepara(app_run, monkeypatch):
    monkeypatch.setenv("TIL_CONTAS", "1")
    at = app_run()
    at.run()
    assert not at.exception and len(at.text_input) >= 2                # entrar / criar conta
    app_run.settle()
    assert app_run.calls["prefetch"] == 0 and app_run.calls["download"] == 0


def test_sec082_cadastro_pelo_gate_real_tem_freio_por_origem(app_run, monkeypatch):
    """Cadastro em massa pela tela do gate: depois do limite, nenhuma conta nova (e nada é preparado sem conta)."""
    from src.ui import accounts as A
    from src.ui import gate

    monkeypatch.setenv("TIL_CONTAS", "1")
    monkeypatch.setenv("TIL_TUNEL", "cloudflare")
    monkeypatch.setattr(gate, "_headers", lambda: {"cf-connecting-ip": "203.0.113.7"})
    msgs = []
    for i in range(A.SIGNUP_FREE + 2):
        at = app_run()                                                  # sessão nova a cada vez (cookie limpo)
        at.run()
        boxes = {t.key: t for t in at.text_input if t.key}
        at.text_input[2].input(f"Robô {i}")                            # nome (aba "Criar conta")
        boxes["til_su_email"].input(f"robo{i}@x.com")
        boxes["til_su_p1"].input("senha1234")
        boxes["til_su_p2"].input("senha1234")
        next(b for b in at.button if "Criar" in str(b.label)).click()
        at.run()
        msgs.append([e.value for e in at.error])
    assert len(A.list_accounts()) == A.SIGNUP_FREE
    assert any("Muitas tentativas" in " ".join(m) for m in msgs[A.SIGNUP_FREE:])
