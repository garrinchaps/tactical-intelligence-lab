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
    monkeypatch.setenv("TIL_API_FONTES", "todas")      # partida FotMob: só no modo privado do dono (GUARD-LICENSE-007)
    # rodada 28v (TIL-SEC-089): modo "todas" exige autenticação configurada e login de dono/analista
    import apps.api.main as api_main

    monkeypatch.setenv("SUPABASE_URL", "https://exemplo.invalid")
    monkeypatch.setattr(api_main, "current_user", lambda cred: {"id": "dono", "email": None, "role": "admin"})
    r = TestClient(create_app(db)).post("/api/v1/ai/lab/ask", json={"match_id": 1, "question": "quem venceu?"})
    assert r.status_code == 200 and seen["q"] == "quem venceu?"
    assert r.json()["engine"] == "lab_brain:resultado" and r.json()["markdown"].startswith("A venceu")


# ---------------------------------------------------------------- crítica cruzada do ChatGPT (PR #28): trava revisada
def test_lock_is_per_origin_so_one_visitor_cannot_lock_everyone(monkeypatch):
    from src.ui import gate

    monkeypatch.setenv("TIL_TUNEL", "cloudflare")
    monkeypatch.setattr(gate, "_headers", lambda: {"cf-connecting-ip": "1.1.1.1"})
    k_attacker = gate._tkey("gate")
    monkeypatch.setattr(gate, "_headers", lambda: {"cf-connecting-ip": "2.2.2.2"})
    assert k_attacker != gate._tkey("gate")
    monkeypatch.setenv("TIL_TUNEL", "ngrok")
    monkeypatch.setattr(gate, "_headers", lambda: {"x-forwarded-for": "6.6.6.6, 3.3.3.3"})
    assert gate._tkey("email", "a@x.com") == "email:a@x.com|3.3.3.3"      # e-mail + origem: não tranca a vítima


# ---------------------------------------------------------------- 2ª crítica cruzada: cabeçalhos por túnel
def test_forged_first_xff_never_decides_the_key():
    from src.ui import gate

    # ngrok ACRESCENTA o IP real à direita: o primeiro valor é do visitante e pode ser forjado
    for forged in ("9.9.9.9", "1.2.3.4", "victim-ip"):
        assert gate.client_origin({"x-forwarded-for": f"{forged}, 200.1.1.1"}, tunnel="ngrok") == "200.1.1.1"
    assert gate.client_origin({"x-forwarded-for": "200.1.1.1"}, tunnel="ngrok") == "200.1.1.1"
    # identidade do Tailscale Serve e x-real-ip não valem (o Funnel não os envia; podem ser forjados)
    assert gate.client_origin({"tailscale-user-login": "a@b.com", "x-real-ip": "5.5.5.5"}, tunnel="tailscale") == "sem-origem"
    # GUARD-ORIGIN-005: o último XFF do Funnel só vale depois de teste observável no PC → por ora, sem origem
    assert gate.client_origin({"x-forwarded-for": "7.7.7.7, 100.64.0.9"}, tunnel="tailscale") == "sem-origem"


def test_cloudflare_uses_only_its_own_header():
    from src.ui import gate

    assert gate.client_origin({"cf-connecting-ip": "2001:db8::1", "x-forwarded-for": "6.6.6.6"},
                              tunnel="cloudflare") == "2001:db8::1"                 # IPv6 aceito como está
    assert gate.client_origin({"x-forwarded-for": "6.6.6.6"}, tunnel="cloudflare") == "sem-origem"


def test_missing_origin_never_becomes_one_shared_key(monkeypatch):
    from src.ui import gate

    monkeypatch.setattr(gate, "_headers", lambda: {})
    tags = iter(["sessao-a", "sessao-b"])
    monkeypatch.setattr(gate, "_session_tag", lambda: next(tags))
    assert gate._tkey("gate") != gate._tkey("gate")                          # duas sessões, duas chaves


def test_global_slowdown_only_delays():
    from src.ui import gate

    gate._GLOBAL_FAILS.clear()
    assert gate._global_slowdown(now=0) == 0
    for i in range(500):
        gate._note_global_fail(now=i * .1)
    assert 0 < gate._global_slowdown(now=60) <= 8                          # atrasa, nunca trava
    assert gate._global_slowdown(now=2000) == 0                             # 15 min depois, zera
    gate._GLOBAL_FAILS.clear()


def test_presentation_script_tells_the_app_which_tunnel():
    txt = Path("scripts/apresentar.ps1").read_text(encoding="utf-8")
    assert "$env:TIL_TUNEL = $Tunel" in txt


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


# ---------------------------------------------------------------- API: topologia, simultaneidade e tamanhos
def test_api_client_key_follows_declared_topology():
    from types import SimpleNamespace

    from apps.api.main import client_key

    req = SimpleNamespace(client=SimpleNamespace(host="10.0.0.2"),
                          headers={"x-forwarded-for": "6.6.6.6, 201.1.1.1", "cf-connecting-ip": "2001:db8::7"})
    from apps.api.main import trusted_proxies

    nets = trusted_proxies("10.0.0.0/8")                          # GUARD-ORIGIN-005: o par TCP é um proxy confiável
    assert client_key(req, "nenhum", nets) == "10.0.0.2"
    assert client_key(req, "ultimo-xff", nets) == "201.1.1.1"     # nunca o primeiro (forjável)
    assert client_key(req, "cloudflare", nets) == "2001:db8::7"


def test_api_limiter_has_a_real_cap_without_evicting_active_buckets():
    import pytest
    from fastapi import HTTPException

    from apps.api.main import _RateLimiter

    lim = _RateLimiter(per_minute=5, max_keys=3)
    for k in ("a", "b", "c"):
        lim.check(k, now=0)
    with pytest.raises(HTTPException) as e:
        lim.check("d", now=1)                                     # teto cheio de baldes ativos: novo endereço espera
    assert e.value.status_code == 429 and len(lim._hits) == 3
    lim.check("a", now=1)                                         # quem já está no teto continua sendo contado
    lim.check("d", now=200)                                       # baldes vencidos saem e liberam vaga


def test_api_concurrency_limit_returns_503():
    import pytest
    from fastapi import HTTPException

    from apps.api.main import _Concurrency

    c = _Concurrency(n=1)
    with c:
        with pytest.raises(HTTPException) as e:
            with c:
                pass
        assert e.value.status_code == 503
    with c:                                                       # liberou ao sair
        pass


def test_api_rejects_oversized_fields_and_body(tmp_path):
    from fastapi.testclient import TestClient

    from apps.api.main import create_app

    c = TestClient(create_app(tmp_path / "missing.db"))
    assert c.post("/api/v1/ai/lab/ask", json={"match_id": 1, "question": "oi?", "focus": "x" * 81}).status_code == 422
    pl = [{"nome": f"J{i}", "papel": p, "nota": 60} for i, p in
          enumerate(["GK", "CB", "CB", "LB", "RB", "DM", "CM", "CM", "LW", "RW", "ST"])]
    bad = dict(players=pl, findings=[{"titulo": {"aninhado": 1}}])
    assert c.post("/api/v1/ai/genetic/lineup", json=bad).status_code == 422
    pl2 = [dict(p, altura_cm=300) if i == 0 else p for i, p in enumerate(pl)]
    assert c.post("/api/v1/ai/genetic/lineup", json={"players": pl2}).status_code == 422
    big = c.post("/api/v1/ai/lab/ask", content=b"{" + b" " * 70000 + b"}",
                 headers={"content-type": "application/json"})
    assert big.status_code == 413


def test_api_private_mode_requires_login_on_heavy_routes(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from apps.api.main import create_app

    monkeypatch.setenv("TIL_API_PRIVADA", "1")
    monkeypatch.setenv("SUPABASE_URL", "https://exemplo.invalid")
    c = TestClient(create_app(tmp_path / "missing.db"))
    body = {"match_id": 1, "question": "quem venceu?"}
    assert c.post("/api/v1/ai/lab/ask", json=body).status_code == 401                       # anônimo
    assert c.post("/api/v1/ai/lab/ask", json=body,
                  headers={"Authorization": "Bearer nao.e.um.jwt"}).status_code == 401      # token inválido
    assert c.get("/api/v1/matches/1/report").status_code == 401
    monkeypatch.setenv("TIL_API_PRIVADA", "0")
    assert c.post("/api/v1/ai/lab/ask", json=body).status_code != 401                       # padrão: aberto



# ---------------------------------------------------------------- GUARD-ORIGIN-005 (APPROVE com condições, ChatGPT)
def test_g005_no_or_unknown_tunnel_never_trusts_headers(monkeypatch):
    from src.ui import gate

    for tun in ("", "xyz", "Tailscale", "auto"):
        for forged in ("1.1.1.1", "2.2.2.2", "9.9.9.9, 8.8.8.8"):
            assert gate.client_origin({"x-forwarded-for": forged, "cf-connecting-ip": "3.3.3.3"}, tunnel=tun) == "sem-origem"
    monkeypatch.delenv("TIL_TUNEL", raising=False)
    monkeypatch.setattr(gate, "_headers", lambda: {"x-forwarded-for": "1.1.1.1"})
    tags = iter(["sessao-a", "sessao-a"])
    monkeypatch.setattr(gate, "_session_tag", lambda: next(tags))
    k1 = gate._tkey("gate")
    monkeypatch.setattr(gate, "_headers", lambda: {"x-forwarded-for": "2.2.2.2"})
    assert gate._tkey("gate") == k1 == "gate|sessao-a"            # trocar o XFF não troca a chave


def test_g005_ngrok_validates_the_last_address():
    from src.ui import gate

    for forged in ("9.9.9.9", "lixo", "::1"):
        assert gate.client_origin({"x-forwarded-for": f"{forged}, 200.1.1.1"}, tunnel="ngrok") == "200.1.1.1"
    assert gate.client_origin({"x-forwarded-for": "200.1.1.1, 200.1.1.2"}, tunnel="ngrok") == "200.1.1.2"
    assert gate.client_origin({"x-forwarded-for": "200.1.1.1, nao-e-ip"}, tunnel="ngrok") == "sem-origem"   # não recua
    assert gate.client_origin({"x-forwarded-for": "2001:DB8::5"}, tunnel="ngrok") == "2001:db8::5"
    assert gate.client_origin({"x-forwarded-for": "::ffff:200.1.1.9"}, tunnel="ngrok") == "200.1.1.9"
    assert gate.client_origin({"x-forwarded-for": ""}, tunnel="ngrok") == "sem-origem"


def test_g005_cloudflare_rejects_malformed_header():
    from src.ui import gate

    assert gate.client_origin({"cf-connecting-ip": "1.2.3.4"}, tunnel="cloudflare") == "1.2.3.4"
    assert gate.client_origin({"cf-connecting-ip": "1.2.3.4, 5.6.7.8"}, tunnel="cloudflare") == "sem-origem"
    assert gate.client_origin({"cf-connecting-ip": "<script>"}, tunnel="cloudflare") == "sem-origem"


def test_g005_api_proxy_allowlist_parser():
    import ipaddress

    from apps.api.main import trusted_proxies

    assert [str(n) for n in trusted_proxies()] == ["127.0.0.1/32", "::1/128"]      # padrão: loopback
    assert trusted_proxies("") == []                                               # vazio = ninguém (falha fechada)
    assert trusted_proxies("10.0.0.0/8, lixo") == []                               # um item inválido = ninguém
    assert [str(n) for n in trusted_proxies("::ffff:10.0.0.0/104")] == ["10.0.0.0/8"]
    assert ipaddress.ip_address("10.9.9.9") in trusted_proxies("10.0.0.0/8")[0]


def test_g005_api_headers_only_from_trusted_peer():
    from types import SimpleNamespace

    from apps.api.main import client_key, trusted_proxies

    def req(peer, **h):
        return SimpleNamespace(client=SimpleNamespace(host=peer), headers=h)

    loop = trusted_proxies()
    # chegou direto (par TCP fora da lista) com cabeçalhos forjados → vale o par TCP
    assert client_key(req("203.0.113.5", **{"cf-connecting-ip": "1.1.1.1"}), "cloudflare", loop) == "203.0.113.5"
    assert client_key(req("203.0.113.5", **{"x-forwarded-for": "1.1.1.1"}), "ultimo-xff", loop) == "203.0.113.5"
    # pelo proxy confiável (loopback, inclusive IPv4 mapeado em IPv6)
    assert client_key(req("127.0.0.1", **{"cf-connecting-ip": "1.1.1.1"}), "cloudflare", loop) == "1.1.1.1"
    assert client_key(req("::ffff:127.0.0.1", **{"x-forwarded-for": "6.6.6.6, 7.7.7.7"}), "ultimo-xff", loop) == "7.7.7.7"
    assert client_key(req("::1", **{"x-forwarded-for": "lixo"}), "ultimo-xff", loop) == "::1"   # malformado → par
    # configuração vazia/inválida = ninguém confiável
    assert client_key(req("127.0.0.1", **{"cf-connecting-ip": "1.1.1.1"}), "cloudflare", []) == "127.0.0.1"
    assert client_key(req("127.0.0.1", **{"cf-connecting-ip": "1.1.1.1"}), "desconhecido", loop) == "127.0.0.1"


def _g005_app(tmp_path, calls, monkeypatch):
    from apps.api import policy
    from apps.api.main import create_app

    # rodada 28v (TIL-SEC-089): rota sem decisão é recusada — a rota de eco do teste ganha uma decisão só aqui
    monkeypatch.setitem(policy.ROUTE_POLICY, ("POST", "/__eco"), "PUBLICA_CALCULO")
    app = create_app(tmp_path / "missing.db")

    @app.post("/__eco")
    async def _eco(request: __import__("fastapi").Request):
        data = await request.body()
        calls.append(len(data))
        return {"n": len(data)}

    return app


def test_g005_chunked_body_is_limited_and_handler_never_runs(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from apps.api.main import MAX_BODY_BYTES

    calls: list = []
    c = TestClient(_g005_app(tmp_path, calls, monkeypatch))

    def chunks(total, size=4096):
        data = b"x" * total
        for i in range(0, total, size):
            yield data[i:i + size]

    ok = c.post("/__eco", content=chunks(MAX_BODY_BYTES))                     # exatamente o limite: passa
    assert ok.status_code == 200 and ok.json()["n"] == MAX_BODY_BYTES
    over = c.post("/__eco", content=chunks(MAX_BODY_BYTES + 1))               # +1 byte, sem Content-Length
    assert over.status_code == 413 and calls == [MAX_BODY_BYTES]              # a rota não rodou de novo
    big = c.post("/api/v1/ai/lab/ask", content=chunks(100_000), headers={"content-type": "application/json"})
    assert big.status_code == 413                                             # antes era 422 (corpo lido)
    assert c.post("/__eco", content=b"x" * (MAX_BODY_BYTES + 1)).status_code == 413
    assert c.post("/__eco", content=b"x" * MAX_BODY_BYTES).status_code == 200


def _g005_asgi(app, headers, messages):
    import asyncio

    sent: list = []
    queue = list(messages)

    async def receive():
        return queue.pop(0) if queue else {"type": "http.disconnect"}

    async def send(m):
        sent.append(m)

    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "POST",
             "scheme": "http", "path": "/__eco", "raw_path": b"/__eco", "query_string": b"", "root_path": "",
             "headers": headers, "client": ("127.0.0.1", 5000), "server": ("testserver", 80)}
    asyncio.run(app(scope, receive, send))
    return sent


def test_g005_invalid_or_excessive_content_length_and_disconnect(tmp_path, monkeypatch):
    calls: list = []
    app = _g005_app(tmp_path, calls, monkeypatch)
    for cl in (b"abc", b"-5", b"999999999"):
        sent = _g005_asgi(app, [(b"content-length", cl)], [{"type": "http.request", "body": b"{}", "more_body": False}])
        assert sent[0]["status"] == 413
    # corpo grande em pedaços com Content-Length MENTINDO (pequeno): conta o que é lido
    sent = _g005_asgi(app, [(b"content-length", b"10")],
                      [{"type": "http.request", "body": b"x" * 40000, "more_body": True},
                       {"type": "http.request", "body": b"x" * 40000, "more_body": False}])
    assert sent[0]["status"] == 413
    # cliente desconecta no meio: o limite repassa a desconexão como veio (o servidor encerra a conexão),
    # não inventa 413 e a rota não termina
    from starlette.requests import ClientDisconnect

    try:
        sent = _g005_asgi(app, [], [{"type": "http.request", "body": b"x" * 100, "more_body": True}])
    except ClientDisconnect:
        sent = []
    assert calls == [] and not any(m.get("status") == 413 for m in sent)
