"""Rodada 29 — atuadores (níveis 1–3), painel de saúde e vigia diário (sem rede)."""
from __future__ import annotations

import json
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from src.ops import actuators as OPS

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import vigia as V  # noqa: E402

T0 = datetime(2026, 12, 22, 12, 0, tzinfo=timezone.utc)
FAKE_TOKEN = "ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4"
FAKE_HF = "hf_" + "abcdefghijklmnopqrstuvwxyz12"


# ----------------------------------------------------------------------------------------------- disjuntor
def test_disjuntor_abre_apos_3_falhas_e_reabre_no_prazo():
    for i in range(2):
        OPS.record_result("espn_resumos", False, "HTTP 500", now=T0 + timedelta(minutes=i))
        assert not OPS.is_open("espn_resumos", T0 + timedelta(minutes=i))
    st = OPS.record_result("espn_resumos", False, "HTTP 500", now=T0 + timedelta(minutes=2))
    assert st["aberto_ate"] and st["prazo_min"] == 30
    assert OPS.is_open("espn_resumos", T0 + timedelta(minutes=10))
    assert OPS.blocked_reason("espn_resumos", T0 + timedelta(minutes=10))
    # passado o prazo: meio aberto (pode tentar)
    assert not OPS.is_open("espn_resumos", T0 + timedelta(minutes=33))
    assert OPS.blocked_reason("espn_resumos", T0 + timedelta(minutes=33)) is None
    # falhou de novo → reabre com o dobro (backoff)
    st = OPS.record_result("espn_resumos", False, "HTTP 500", now=T0 + timedelta(minutes=33))
    assert st["prazo_min"] == 60 and OPS.is_open("espn_resumos", T0 + timedelta(minutes=80))
    # sucesso fecha e zera
    st = OPS.record_result("espn_resumos", True, now=T0 + timedelta(minutes=100))
    assert st["aberto_ate"] is None and st["falhas"] == 0 and st["aberturas"] == 0
    tipos = [r["tipo"] for r in OPS.read_log()]
    assert tipos.count("disjuntor_aberto") == 2 and tipos[-1] == "disjuntor_fechado"


def test_backoff_tem_teto():
    now = T0
    for _ in range(60):
        st = OPS.record_result("x", False, now=now)
        now = OPS._parse(st["aberto_ate"]) + timedelta(seconds=1) if st.get("aberto_ate") else now
    assert st["prazo_min"] <= OPS.BACKOFF_MAX_MIN


def test_atuacao_registrada_com_como_desfazer_e_desfazer_funciona():
    for i in range(3):
        OPS.record_result("fonte_a", False, now=T0)
    row = [r for r in OPS.read_log() if r["tipo"] == "disjuntor_aberto"][-1]
    assert row["nivel"] == 3 and "--fechar fonte_a" in row["como_desfazer"]
    assert row["evidencia"]["falhas_seguidas"] == 3 and row["acao"]
    assert OPS.close_breaker("fonte_a", now=T0)
    assert not OPS.is_open("fonte_a", T0 + timedelta(minutes=1))
    assert OPS.read_log()[-1]["tipo"] == "disjuntor_fechado_manual"
    log = OPS.log_path().read_text(encoding="utf-8").splitlines()
    assert len(log) == 2                                      # append-only: desfazer é uma linha nova


def test_nivel_4_e_5_nunca_automaticos():
    for lv in (4, 5, 0):
        with pytest.raises(ValueError):
            OPS.act(lv, "apagar", "matches", {}, "apagar", "restaurar backup")
    with pytest.raises(ValueError):
        OPS.act(3, "x", "y", {}, "z", "")                     # sem "como desfazer" não grava


def test_disjuntor_espelha_no_source_state():
    class FakeDB:
        def __init__(self):
            self.calls = []

        def set_state(self, s, k, v):
            self.calls.append((s, k, v))
    db = FakeDB()
    for _ in range(3):
        OPS.record_result("espn", False, now=T0, db=db)
    assert db.calls and db.calls[-1][1] == "disjuntor_ate" and db.calls[-1][2]


def test_sync_respeita_disjuntor(monkeypatch):
    for _ in range(3):
        OPS.record_result("espn_temporada", False, "boom")
    assert OPS.blocked_reason("espn_temporada")
    from src.data_hub import sync

    src = Path(sync.__file__).read_text(encoding="utf-8")
    assert "blocked_reason(src)" in src and "record_result(" in src


# ----------------------------------------------------------------------------------------------- outros atuadores
def test_contrato_mudou_quarentena_e_liberacao():
    payload = {"header": {"competitions": [{"id": 1}]}, "boxscore": {}}
    assert OPS.check_contract("espn", payload, ["header.competitions.0.id", "boxscore"], T0) == []
    falt = OPS.check_contract("espn", {"header": {}}, ["header.competitions.0.id", "boxscore"], T0)
    assert falt == ["header.competitions.0.id", "boxscore"]
    assert "quarentena" in (OPS.blocked_reason("espn_resumos") or "")       # subtarefa da fonte também para
    OPS.check_contract("espn", {"header": {}}, ["boxscore"], T0)            # não registra 2 vezes
    assert [r["tipo"] for r in OPS.read_log()].count("quarentena") == 1
    assert OPS.release("espn", T0) and OPS.blocked_reason("espn") is None


def test_frescor_alerta_sem_repetir():
    rows = [{"fonte": "espn", "situacao": "parada", "ultimo_jogo": "2026-12-01", "dias_sem_jogo": 21},
            {"fonte": "statsbomb", "situacao": "histórica"}]
    assert len(OPS.check_freshness(rows, T0)) == 1
    assert OPS.check_freshness(rows, T0 + timedelta(hours=2)) == []         # mesmo alerta em < 24 h
    assert len(OPS.check_freshness(rows, T0 + timedelta(hours=25))) == 1
    assert OPS.read_log()[-1]["nivel"] == 1


def test_duplicadas_vao_para_fila_sem_apagar():
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE matches (match_id INT, data_source TEXT, match_date TEXT, home_team_name TEXT, "
              "away_team_name TEXT)")
    c.executemany("INSERT INTO matches VALUES (?,?,?,?,?)", [
        (1, "espn", "2026-12-01", "Cruzeiro", "Vasco"), (2, "espn", "2026-12-01 21:00", "cruzeiro", "vasco"),
        (3, "fotmob", "2026-12-01", "Cruzeiro", "Vasco"), (4, "espn", "2026-12-08", "Cruzeiro", "Vasco")])
    d = OPS.find_duplicate_matches(c)
    assert len(d) == 1 and d[0]["ids"] == [1, 2]
    assert OPS.queue_duplicates(d, T0) == 1 and OPS.queue_duplicates(d, T0) == 0
    assert c.execute("SELECT COUNT(*) FROM matches").fetchone()[0] == 4
    assert OPS.read_log()[-1]["nivel"] == 2


def test_tela_lenta_e_erro_recorrente_diagnosticados():
    rows = ([{"tipo": "tela", "nome": "Scout", "s": 9.0}] * 4 + [{"tipo": "sql", "nome": "SELECT x", "s": 5.0}]
            + [{"tipo": "tela", "nome": "Buscar", "s": 0.3}] * 5)
    d = OPS.diagnose_perf(rows, now=T0)
    assert [x["alvo"] for x in d] == ["Scout"] and "SELECT x" in d[0]["acao"]
    log = "".join("--- Scout\nTraceback (most recent call last):\n  File \"/app/src/ui/pages/scout.py\", line 77, "
                  "in render\nKeyError: 'qualidade'\n" for _ in range(3))
    e = OPS.diagnose_errors(log, now=T0)
    assert len(e) == 1 and e[0]["alvo"] == "scout.py:77" and "KeyError" in e[0]["acao"]


def test_drift_suspende_e_restaura_selo():
    import pandas as pd

    base = pd.DataFrame({"pid": [str(i) for i in range(200)], "qualidade": [50 + i * 0.2 for i in range(200)]})
    OPS.record_snapshot(OPS.universe_summary(base), "v1", T0)
    assert OPS.seal_ok()
    moved = base.assign(qualidade=base["qualidade"] + 8)
    r = OPS.record_snapshot(OPS.universe_summary(moved), "v2", T0)
    assert r and not OPS.seal_ok()
    assert OPS.read_log()[-1]["tipo"] == "selo_suspenso"
    OPS.record_snapshot(OPS.universe_summary(moved), "v3", T0)              # estável de novo
    assert OPS.seal_ok()


def test_nenhum_texto_gravado_contem_credencial():
    OPS.record_result("api_football", False, f"falhou com token={FAKE_TOKEN} e {FAKE_HF} Bearer {FAKE_TOKEN}")
    for _ in range(2):
        OPS.record_result("api_football", False, f"x-apisports-key: {FAKE_TOKEN}")
    raw = OPS.log_path().read_text(encoding="utf-8") + json.dumps(OPS.breakers())
    assert FAKE_TOKEN not in raw and FAKE_HF not in raw


def test_painel_de_saude_monta(tmp_path):
    from src.data_hub.db import DataHubDB
    from src.ops import health_panel as H

    h = H.collect(DataHubDB())
    for k in ("banco", "fontes", "filas", "processo", "armazenamento", "deploy", "custos", "atuacoes"):
        assert k in h
    assert all(s["custo"] in ("R$ 0", "energia elétrica") for s in h["custos"])
    assert isinstance(H.headline(h), list)


# ----------------------------------------------------------------------------------------------- vigia
class FakeAPI:
    def __init__(self, runs=None, issues=None, jobs=None):
        self.runs = runs or {}
        self.issues = issues or []
        self.jobs = jobs or {}
        self.writes = []

    def __call__(self, method, path, data):
        if method == "GET":
            if "/actions/workflows/" in path:
                wf = path.split("/actions/workflows/")[1].split("/")[0]
                return {"workflow_runs": self.runs.get(wf, [])}
            if "/jobs" in path:
                return {"jobs": self.jobs.get(path, [])}
            if "/issues?" in path:
                return [i for i in self.issues if i["state"] == "open"]
            return {}
        self.writes.append((method, path, data))
        if method == "POST" and path.endswith("/issues"):
            self.issues.append({"number": 100 + len(self.issues), "title": data["title"], "state": "open"})
        if method == "PATCH" and data.get("state") == "closed":
            n = int(path.rsplit("/", 1)[1])
            for i in self.issues:
                if i["number"] == n:
                    i["state"] = "closed"
        return {}


def _run(conclusion, hours_ago=1, sha="abc1234567", event="schedule"):
    t = (T0 - timedelta(hours=hours_ago)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {"id": 7, "status": "completed", "conclusion": conclusion, "created_at": t, "updated_at": t,
            "html_url": "https://github.com/x/y/actions/runs/7", "head_sha": sha, "event": event}


def _healthy():
    return {V.WF_SITE_UPDATE: [_run("success")], V.WF_SITE_AWAKE: [_run("success")],
            V.WF_CI: [_run("success", event="push")]}


def test_vigia_abre_uma_issue_e_nao_duplica():
    runs = _healthy()
    runs[V.WF_CI] = [_run("failure", event="push")]
    api = FakeAPI(runs=runs, jobs={"/repos/o/r/actions/runs/7/jobs": [
        {"name": "full-regression", "steps": [{"name": "pytest", "conclusion": "failure"}]}]})
    gh = V.GitHub("o/r", send=api)
    probe = {"http": 200, "location": ""}
    p = V.evaluate(gh, probe, T0)
    assert [x["chave"] for x in p] == ["ci"]
    a1 = V.sync_issues(gh, p, T0)
    a2 = V.sync_issues(gh, V.evaluate(gh, probe, T0), T0)
    assert [a["acao"] for a in a1] == ["abrir"] and [a["acao"] for a in a2] == ["atualizar"]
    assert sum(1 for i in api.issues if i["state"] == "open") == 1
    created = [w for w in api.writes if w[0] == "POST" and w[1].endswith("/issues")][0][2]
    assert created["title"] == "🚨 Vigia TIL: CI da main falhando"
    assert created["body"].endswith("---\n_Generated by [Claude Code](https://claude.ai/code)_\n")
    assert "pytest" in created["body"]


def test_vigia_fecha_quando_normaliza():
    api = FakeAPI(runs=_healthy(), issues=[{"number": 5, "title": "🚨 Vigia TIL: CI da main falhando",
                                             "state": "open"},
                                            {"number": 6, "title": "Outra issue qualquer", "state": "open"}])
    gh = V.GitHub("o/r", send=api)
    acts = V.sync_issues(gh, V.evaluate(gh, {"http": 200}, T0), T0)
    assert acts == [{"acao": "fechar", "titulo": "🚨 Vigia TIL: CI da main falhando", "numero": 5}]
    comment = [w for w in api.writes if w[1].endswith("/comments")][0][2]["body"]
    assert "Voltou ao normal" in comment and comment.endswith("_Generated by [Claude Code](https://claude.ai/code)_\n")
    assert {i["number"]: i["state"] for i in api.issues} == {5: "closed", 6: "open"}


def test_vigia_robo_parado_e_site_fora():
    runs = _healthy()
    runs[V.WF_SITE_UPDATE] = [_run("failure", 2), _run("success", 80)]
    p = V.evaluate(V.GitHub("o/r", send=FakeAPI(runs=runs)), {"http": None}, T0)
    assert {x["chave"] for x in p} == {"site", "robo_falhou", "robo_parado"}
    # login do Streamlit (app privado) não é crítico
    assert V.check_site({"http": 303, "location": "https://share.streamlit.io/-/auth/app"}, []) is None


def test_vigia_texto_sem_credencial_e_sem_mencao():
    bot = "@" + "claude"
    p = {"problema": f"falha {bot} com {FAKE_TOKEN}", "evidencia": [f"token={FAKE_HF}", f"oi {bot}"],
         "passo": "Bearer " + FAKE_TOKEN}
    body = V.body_for(p, "2026-12-22 12:00")
    assert FAKE_TOKEN not in body and FAKE_HF not in body and bot not in body.lower()
    assert body.endswith("_Generated by [Claude Code](https://claude.ai/code)_\n")


def test_workflow_vigia_permissoes_minimas():
    wf = (ROOT / ".github/workflows/til-vigia.yml").read_text(encoding="utf-8")
    assert "issues: write" in wf and "contents: read" in wf and "actions: read" in wf
    assert "pull-requests" not in wf and "contents: write" not in wf
    assert "@" + "claude" not in wf.lower()
    assert "schedule:" in wf and "workflow_dispatch" in wf
