"""Rodada 28v — operação: monitor do site (TIL-OPS-088), estado da base na tela, trabalhos duráveis (TIL-OPS-110),
block_transition sem laço quadrático (TIL-PERF-111) e telemetria privacy-safe (TIL-POSTHOG-112). Sem rede externa."""
from __future__ import annotations

import http.server
import importlib.util
import json
import re
import sys
import threading
import time
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FIX = Path(__file__).parent / "fixtures" / "site_monitor"


def _load_script(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _text(html: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()


# =========================================================================== TIL-OPS-088 — monitor do site
@pytest.fixture(scope="module")
def mon():
    return _load_script("manter_site_acordado")


@pytest.mark.parametrize("fixture,expected", [
    ("dormindo.html", "dormindo"), ("erro_app.html", "erro_app"), ("login_streamlit.html", "login_streamlit"),
    ("senha_til.html", "senha_til"), ("ok.html", "ok"), ("base_em_preparo.html", "base_em_preparo"),
])
def test_monitor_classifica_paginas_de_exemplo(mon, fixture, expected):
    assert mon.classify(200, "", _text((FIX / fixture).read_text(encoding="utf-8"))) == expected


def test_monitor_separa_login_do_streamlit_erro_http_e_sem_resposta(mon):
    # o que se viu em 22/12: 303 para /-/login (app privado nas configurações do Streamlit Cloud)
    assert mon.classify(303, "https://tactical-intelligence-lab.streamlit.app/-/login?next=%2F") == "login_streamlit"
    assert mon.classify(503, "", "") == "erro_http"
    assert mon.classify(None, "", "") == "sem_resposta"
    assert mon.classify(200, "", "") == "carregando"
    assert mon.STATES["login_streamlit"][0] is False          # configuração do dono: avisa, não acusa defeito
    assert mon.STATES["erro_app"][0] is True and mon.STATES["sem_resposta"][0] is True


def test_monitor_reconhece_os_textos_reais_da_tela_da_base(mon):
    from src.tools import baixar_nucleo as BN

    assert mon.classify(200, "", BN.BASE_PREPARING + ": preparando a base") == "base_em_preparo"
    BN._BOOT["error"], BN._BOOT["incident"] = "falha ao preparar (RuntimeError)", "abcd1234"
    try:
        assert mon.classify(200, "", BN.boot_error_text()) == "base_indisponivel"
    finally:
        BN._BOOT["error"], BN._BOOT["incident"] = None, None


class _H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):                                     # noqa: N802
        if self.path.startswith("/privado"):
            self.send_response(303)
            self.send_header("Location", "/-/login?next=%2F")
            self.end_headers()
        elif self.path.startswith("/quebrado"):
            self.send_response(503)
            self.end_headers()
        else:
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"<html><body></body></html>")

    def log_message(self, *a):
        pass


@pytest.fixture
def local_server():
    srv = http.server.HTTPServer(("127.0.0.1", 0), _H)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


def test_monitor_http_nao_segue_redirecionamento(mon, local_server):
    p = mon.http_probe(local_server + "/privado")
    assert p["http"] == 303 and p["location"].endswith("/-/login?next=%2F")
    assert mon.classify(p["http"], p["location"]) == "login_streamlit"
    assert mon.http_probe(local_server + "/quebrado")["http"] == 503
    assert mon.http_probe(local_server + "/")["http"] == 200
    assert mon.http_probe("http://127.0.0.1:9/")["http"] is None          # porta fechada = sem resposta


def test_monitor_resumo_tem_rota_hora_codigo_duracao_e_sha(mon, monkeypatch, tmp_path):
    monkeypatch.setattr(mon, "http_probe", lambda url, timeout=30.0: {"http": 303, "location": url + "/-/login", "s": 0.4})
    monkeypatch.setattr(mon, "browser_probe", lambda *a, **k: pytest.fail("login já decide, sem navegador"))
    summ = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summ))
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    rc = mon.main(["--url", "https://exemplo.invalid", "--rotas", "/", "/buscar", "--sha-publicado", "0123abcd4567",
                   "--sha-main", "fedcba9876543210"])
    md = summ.read_text(encoding="utf-8")
    assert rc == 0                                         # login do Streamlit é aviso, não falha
    assert "`/buscar`" in md and "303" in md and "0123abcd4567" in md and "login_streamlit" in md
    assert re.search(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d", md) and "0.4 s" in md
    assert "NÃO está na ponta da `main`" in md
    assert "senha" not in md.lower().replace("senha do til", "")


def test_monitor_erro_do_app_falha_o_workflow(mon, monkeypatch, tmp_path):
    monkeypatch.setattr(mon, "http_probe", lambda url, timeout=30.0: {"http": 200, "location": "", "s": 0.2})
    monkeypatch.setattr(mon, "browser_probe", lambda url, espera: {"estado": "erro_app", "acordou": False,
                                                                    "http": 200, "s": 27.0, "login": False})
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path / "s.md"))
    assert mon.main(["--url", "https://exemplo.invalid", "--rotas", "/", "/scout"]) == 1
    md = (tmp_path / "s.md").read_text(encoding="utf-8")
    assert "erro_app" in md and "respondeu" in md          # 2ª rota só por HTTP


def test_workflow_passa_o_sha_publicado():
    wf = (ROOT / ".github/workflows/site-acordado.yml").read_text(encoding="utf-8")
    assert "SITE_VERSION" in wf and "TIL_SITE_SHA" in wf and "secrets." not in wf


# =========================================================================== TIL-OPS-088 — tela da base
class _Stop(Exception):
    pass


@pytest.fixture
def boot(monkeypatch):
    from src.tools import baixar_nucleo as BN

    shown: list = []
    st = types.SimpleNamespace(
        info=lambda m, *a, **k: shown.append(("info", m)), progress=lambda *a, **k: None,
        caption=lambda *a, **k: None, error=lambda m, *a, **k: shown.append(("error", m)),
        button=lambda *a, **k: False)

    def _raise(*a, **k):
        raise _Stop()

    st.rerun = st.stop = _raise
    monkeypatch.setattr(BN, "_GATE", {})
    monkeypatch.setattr(BN, "_BOOT", {"started": False, "done": False, "progress": 0.0, "msg": None, "error": None})
    monkeypatch.setattr(BN, "site_repo", lambda: "dono/base")
    monkeypatch.setattr(BN, "start_refresher", lambda: None)
    monkeypatch.setattr(BN, "boot_promote", lambda: None)
    logs: list = []
    monkeypatch.setattr(BN, "boot_log", logs.append)
    monkeypatch.setattr(BN.time, "sleep", lambda s: None)
    monkeypatch.setattr(BN, "active_db", lambda: None)
    monkeypatch.setitem(sys.modules, "streamlit", st)
    return BN, shown, logs


def test_base_em_preparo_aparece_como_estado_claro(boot, monkeypatch):
    BN, shown, _ = boot
    monkeypatch.setattr(BN, "_boot_start", lambda: BN._BOOT.update(started=True))
    with pytest.raises(_Stop):
        BN.first_run_gate()
    assert shown and shown[0][0] == "info" and shown[0][1].startswith(BN.BASE_PREPARING)


def test_falha_da_base_mostra_incidente_sem_caminho_local(boot, monkeypatch):
    BN, shown, logs = boot

    def broken(progress=None, force_check=False, live=False):
        raise FileNotFoundError("[Errno 2] No such file or directory: '/mount/src/tactical/data/site_base_v9.db'")

    monkeypatch.setattr(BN, "ensure_site", broken)
    BN._boot_start()
    deadline = time.time() + 3
    while not BN._BOOT["done"] and time.time() < deadline:
        time.sleep(0.01)
    with pytest.raises(_Stop):
        BN.first_run_gate()
    kind, msg = shown[-1]
    assert kind == "error" and msg.startswith(BN.BASE_UNAVAILABLE)
    assert "/mount/src" not in msg and "site_base_v9" not in msg            # caminho só no registro do servidor
    inc = BN._BOOT["incident"]
    assert inc and inc in msg and any(inc in line and "/mount/src" in line for line in logs)


# =========================================================================== TIL-OPS-110 — trabalhos duráveis
@pytest.fixture
def H(monkeypatch, tmp_path):
    from src.data_hub import health

    monkeypatch.setattr(health, "JOBS_PATH", tmp_path / "jobs.json")
    monkeypatch.setattr(health, "_jobs", {})
    monkeypatch.setattr(health, "_loaded", {})
    return health


def _wait(H, name):
    deadline = time.time() + 3
    while H._jobs[name]["running"] and time.time() < deadline:
        time.sleep(0.01)


def test_trabalho_fica_gravado_com_estado_e_erro_curto(H, tmp_path):
    assert H.start_job("fonte:espn", lambda say: say("ok") or 3)
    _wait(H, "fonte:espn")

    def bad(say):
        raise RuntimeError("falhou lendo C:\\Users\\MATHEUS\\TACTICAL\\data\\x.db com chave " + "a" * 40)

    assert H.start_job("competicao:bra.1", bad)
    _wait(H, "competicao:bra.1")
    time.sleep(0.05)
    recs = json.loads((tmp_path / "jobs.json").read_text(encoding="utf-8"))["trabalhos"]
    by = {r["nome"]: r for r in recs}
    assert by["fonte:espn"]["estado"] == "ok" and by["fonte:espn"]["tipo"] == "fonte" and by["fonte:espn"]["fim"]
    err = by["competicao:bra.1"]
    assert err["estado"] == "erro" and err["erro"].startswith("RuntimeError")
    assert "MATHEUS" not in err["erro"] and "a" * 40 not in err["erro"] and len(err["erro"]) <= 200
    assert set(err) <= {"id", "nome", "tipo", "processo", "inicio", "fim", "estado", "erro", "notado"}


def test_reinicio_marca_trabalho_rodando_como_interrompido(H, tmp_path, monkeypatch):
    started = threading.Event()
    release = threading.Event()

    def slow(say):
        started.set()
        release.wait(3)

    H.start_job("fonte:transfermarkt", slow)
    started.wait(2)
    rec = json.loads((tmp_path / "jobs.json").read_text(encoding="utf-8"))["trabalhos"][0]
    assert rec["estado"] == "rodando"
    # "reinício": outro processo lê o arquivo — simulado trocando o id do processo e esvaziando a memória
    release.set()
    _wait(H, "fonte:transfermarkt")
    rec["estado"], rec["fim"] = "rodando", None             # o processo morreu antes de gravar o fim
    (tmp_path / "jobs.json").write_text(json.dumps({"versao": 1, "trabalhos": [rec]}), encoding="utf-8")
    monkeypatch.setattr(H, "_PROC", "outro-processo")
    H._jobs.clear()
    H._loaded.clear()
    j = H.jobs()["fonte:transfermarkt"]
    assert j["running"] is False and j["status"] == "interrompido" and "interrompido" in j["error"]
    assert json.loads((tmp_path / "jobs.json").read_text(encoding="utf-8"))["trabalhos"][0]["estado"] == "interrompido"


def test_sem_caminho_em_testes_nada_e_gravado(monkeypatch, tmp_path):
    from src.data_hub import health

    monkeypatch.setattr(health, "JOBS_PATH", None)
    monkeypatch.delenv("TIL_JOBS_PATH", raising=False)
    assert health._jobs_path() is None                     # TIL_TESTES=1 (conftest): não escreve em data/
    monkeypatch.setenv("TIL_JOBS_PATH", str(tmp_path / "j.json"))
    assert health._jobs_path() == tmp_path / "j.json"


# =========================================================================== TIL-PERF-111 — block_transition
@pytest.fixture(scope="module")
def bench():
    return _load_script("bench_block_transition")


def _scopes():
    from src.intelligence.query_understanding import QueryScope

    return [QueryScope(raw=""), QueryScope(raw="", side="left"), QueryScope(raw="", period=2),
            QueryScope(raw="", minute_from=60, minute_to=90), QueryScope(raw="", side="right", period=1)]


@pytest.mark.parametrize("n,seed", [(300, 1), (2000, 2), (2000, 3), (6000, 4)])
def test_block_transition_igual_a_versao_antiga_em_partidas_sinteticas(bench, n, seed):
    from src.intelligence.scoped_evidence import ScopedEvidenceBuilder as S

    df = bench.synthetic_match(n, seed=seed)
    for sc in _scopes():
        for team, opp in (("Azul", "Vermelho"), ("Vermelho", "Azul")):
            assert S.block_transition(df, sc, team, opp) == bench.reference(df, sc, team, opp)


def test_block_transition_casos_de_borda(bench):
    import numpy as np
    import pandas as pd

    from src.intelligence.query_understanding import QueryScope
    from src.intelligence.scoped_evidence import ScopedEvidenceBuilder as S

    base = dict(minute=1, x=50.0, y=40.0, is_ball_recovery=0, is_turnover=0)
    rows = [
        {**base, "period": 1, "time_seconds": 10.0, "team_name": "A", "type_name": "Dispossessed", "is_turnover": 1},
        {**base, "period": 1, "time_seconds": 10.0, "team_name": "B", "type_name": "Shot"},           # mesmo instante: não
        {**base, "period": 1, "time_seconds": 25.0, "team_name": "B", "type_name": "Shot"},           # 15 s exatos: sim
        {**base, "period": 1, "time_seconds": 15.0, "team_name": "A", "type_name": "Ball Recovery", "is_ball_recovery": 1},
        {**base, "period": 2, "time_seconds": 12.0, "team_name": "B", "type_name": "Shot"},           # outro tempo
        {**base, "period": 1, "time_seconds": np.nan, "team_name": "A", "type_name": "Pass", "is_turnover": 1},
        {**base, "period": 2, "time_seconds": 5.0, "team_name": "A", "type_name": "Pass", "is_turnover": 1},
        {**base, "period": 2, "time_seconds": 20.1, "team_name": "B", "type_name": "Shot"},           # 15,1 s: não
    ]
    df = pd.DataFrame(rows)
    sc = QueryScope(raw="")
    got = S.block_transition(df, sc, "A", "B")
    assert got == bench.reference(df, sc, "A", "B")
    assert got["finalizacoes_adversarias_em_ate_15s_apos_perda"] == 2   # 10→25 e 5→12
    assert got["recuperacoes_em_ate_5s_apos_perda"] == 1
    empty = df[df["team_name"] == "Z"]
    assert S.block_transition(empty, sc, "A", "B") == bench.reference(empty, sc, "A", "B")


@pytest.fixture(scope="module")
def demo_matches():
    from src.connectors.statsbomb_connector import load_demo_events
    from src.ingestion.statsbomb_loader import StatsBombDataLoader
    from src.preprocessing.event_cleaner import EventPreprocessor

    out = []
    for mid in (3869519, 3869552, 3869685):
        try:
            raw = StatsBombDataLoader._parse_raw_events(None, load_demo_events(mid), mid)
        except Exception:                                   # pacote de demonstração ausente
            continue
        out.append(EventPreprocessor.process_match_events(raw))
    if not out:
        pytest.skip("partidas de demonstração do StatsBomb não estão no repositório")
    return out


def test_block_transition_igual_nas_partidas_statsbomb_de_demonstracao(bench, demo_matches):
    from src.intelligence.scoped_evidence import ScopedEvidenceBuilder as S

    for df in demo_matches:
        teams = list(df["team_name"].dropna().unique())[:2]
        for sc in _scopes():
            for team, opp in (teams, teams[::-1]):
                assert S.block_transition(df, sc, team, opp) == bench.reference(df, sc, team, opp)


def test_block_transition_nao_cresce_como_perdas_vezes_lances(bench):
    from src.intelligence.query_understanding import QueryScope
    from src.intelligence.scoped_evidence import ScopedEvidenceBuilder as S

    df = bench.synthetic_match(60000, seed=7)
    t0 = time.perf_counter()
    S.block_transition(df, QueryScope(raw=""), "Azul", "Vermelho")
    assert time.perf_counter() - t0 < 0.5                  # o laço antigo levava ~1,4 s aqui


# =========================================================================== TIL-POSTHOG-112 — telemetria
@pytest.fixture
def T(monkeypatch):
    from src.ui import telemetry

    sent: list = []
    monkeypatch.setattr(telemetry, "_SENDER", sent.append)
    monkeypatch.setattr(telemetry, "_Q", __import__("queue").Queue(maxsize=200))
    monkeypatch.setattr(telemetry, "_WORKER", {"thread": None})
    st = types.SimpleNamespace(session_state={})
    monkeypatch.setitem(sys.modules, "streamlit", st)
    telemetry.sent = sent
    return telemetry


def _turn_on(monkeypatch):
    monkeypatch.setenv("TIL_POSTHOG_KEY", "phc_teste")
    for k in ("TIL_TESTES", "CI", "GITHUB_ACTIONS"):
        monkeypatch.delenv(k, raising=False)


def _drain(T, n, limit=2.0):
    deadline = time.time() + limit
    while len(T.sent) < n and time.time() < deadline:
        time.sleep(0.01)


def test_telemetria_desligada_por_padrao(T, monkeypatch):
    monkeypatch.delenv("TIL_POSTHOG_KEY", raising=False)
    assert T.enabled() is False and T.capture("route_viewed", route_id="buscar") is False
    monkeypatch.setenv("TIL_POSTHOG_KEY", "phc_teste")
    monkeypatch.setenv("TIL_TESTES", "1")
    assert T.enabled() is False                            # testes e robôs nunca enviam


@pytest.mark.parametrize("field", ["email", "pergunta", "question", "nome", "player_name", "ip", "token", "senha",
                                   "cookie", "convite", "match_id", "texto"])
def test_telemetria_recusa_campos_proibidos(T, field):
    with pytest.raises(ValueError):
        T.build_event("route_viewed", {"route_id": "buscar", field: "x"}, "a" * 32)
    with pytest.raises(ValueError):
        T.build_event("assistant_answer_completed", {field: "x"}, "a" * 32)


def test_telemetria_recusa_valor_livre_e_evento_fora_do_catalogo(T):
    sid = "0" * 32
    with pytest.raises(ValueError):
        T.build_event("route_viewed", {"route_id": "quem fez o gol do Messi?"}, sid)
    with pytest.raises(ValueError):
        T.build_event("assistant_answer_completed", {"guard_status": "joao@exemplo.com"}, sid)
    with pytest.raises(ValueError):
        T.build_event("pergunta_feita", {}, sid)
    with pytest.raises(ValueError):
        T.build_event("route_viewed", {"route_id": "buscar"}, "joao@exemplo.com")   # id nunca é e-mail
    ev = T.build_event("search_submitted", {"entity_type": "time", "query_length_band": T.length_band("Cruzeiro"),
                                            "result_band": T.count_band(37)}, sid)
    assert ev["properties"]["query_length_band"] == "curta" and ev["properties"]["result_band"] == "11-50"
    assert ev["properties"]["$process_person_profile"] is False and "Cruzeiro" not in json.dumps(ev)


def test_telemetria_assistente_sem_texto_da_pergunta(T, monkeypatch):
    _turn_on(monkeypatch)
    res = {"engine_used": "IA DO LABORATÓRIO (cérebro: gols)", "guard_status": "motor",
           "brain": {"intent": "gols", "team": "Argentina"},
           "report_markdown": "Messi fez 2 gols; joao@exemplo.com perguntou", "question": "quem fez os gols?"}
    assert T.assistant_answer(res, latency_s=2.4)
    _drain(T, 1)
    blob = json.dumps(T.sent, ensure_ascii=False)
    props = T.sent[0]["properties"]
    assert props["engine_family"] == "ia_do_laboratorio" and props["latency_band"] == "1-3s"
    assert props["guard_status"] == "motor" and props["intent"] == "gols" and props["result"] == "ok"
    for leak in ("Messi", "joao@", "quem fez", "Argentina"):
        assert leak not in blob


def test_telemetria_troca_de_tela_e_erro(T, monkeypatch):
    _turn_on(monkeypatch)
    assert T.route_viewed("buscar") is True
    assert T.route_viewed("buscar") is False               # rerun da mesma tela não conta
    assert T.route_viewed("scout") is True
    assert T.client_error(KeyError("Cruzeiro / C:\\Users\\MATHEUS"))
    _drain(T, 4)
    names = [e["event"] for e in T.sent]
    assert names == ["app_session_started", "route_viewed", "route_viewed", "client_error"]
    assert T.sent[-1]["properties"] == {**T.sent[-1]["properties"], "error_code": "KeyError", "route_id": "scout"}
    assert "MATHEUS" not in json.dumps(T.sent) and "Cruzeiro" not in json.dumps(T.sent)
    assert len({e["distinct_id"] for e in T.sent}) == 1 and re.match(r"^[0-9a-f]{32}$", T.sent[0]["distinct_id"])


def test_telemetria_nunca_trava_nem_lanca(T, monkeypatch):
    _turn_on(monkeypatch)

    def boom(payload):
        raise OSError("rede fora")

    monkeypatch.setattr(T, "_SENDER", boom)
    monkeypatch.setattr(T.time, "sleep", lambda s: None)
    t0 = time.perf_counter()
    assert T.capture("route_viewed", route_id="buscar") is True
    assert time.perf_counter() - t0 < 0.2
    monkeypatch.setattr(T, "_Q", __import__("queue").Queue(maxsize=1))
    monkeypatch.setattr(T, "_ensure_worker", lambda: None)
    assert T.capture("route_viewed", route_id="a") is True
    assert T.capture("route_viewed", route_id="b") is False       # fila cheia: descarta, não espera
    assert T.capture("route_viewed", email="x@y.z") is False      # proibido: descarta, não lança
    monkeypatch.setattr(T, "build_event", lambda *a, **k: 1 / 0)
    assert T.capture("route_viewed", route_id="c") is False


def test_ganchos_minimos_nas_telas():
    nav = (ROOT / "src/ui/nav.py").read_text(encoding="utf-8")
    comp = (ROOT / "src/ui/components.py").read_text(encoding="utf-8")
    assert "telemetry.route_viewed(" in nav and "telemetry.client_error(exc)" in comp
