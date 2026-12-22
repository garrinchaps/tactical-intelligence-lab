"""Rodada 29 — vitrine pública + área autenticada no mesmo app (TIL_VITRINE).

* anônimo com vitrine vê só páginas públicas e NUNCA dispara prefetch/preparo/pré-aquecimento;
* anônimo sem vitrine (ou com valor inválido) é barrado como antes;
* tela privada pedida pelo endereço (?v=scout, /entrar) sem login → formulário de login;
* dado de fonte EXCLUDE/HOLD nunca aparece na vitrine (gerar, ler e desenhar);
* depois do login, o app completo volta (e só então a base é preparada).

Nada abre .env, a base real ou a rede: AppTest com espiões (mesmo molde do test_r28v_seguranca) e bases temporárias.
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading

import pytest

from src.tools import vitrine_publica as VP
from src.ui import vitrine as V


# ============================================================== rota (função pura)
@pytest.mark.parametrize("path,v,anon,on,exp", [
    ("", None, True, True, "publica"),
    ("inicio", None, True, True, "publica"),
    ("academia", None, True, True, "publica"),
    ("cobertura", None, True, True, "publica"),
    ("demonstracao", None, True, True, "publica"),
    ("", "cobertura", True, True, "publica"),
    ("", "scout", True, True, "login"),             # ?v=scout na raiz
    ("", "jogo", True, True, "login"),
    ("scout", None, True, True, "login"),
    ("escalacao", None, True, True, "login"),
    ("dados", None, True, True, "login"),
    ("entrar", None, True, True, "login"),
    ("jogo", None, True, True, "login"),
    ("academia", "scout", True, True, "login"),     # página pública com pedido de tela privada no endereço
    ("scout", None, False, True, "app"),            # já autenticado
    ("", None, True, False, "app"),                 # vitrine desligada: o gate decide (como hoje)
    ("academia", None, True, False, "app"),
])
def test_rota(path, v, anon, on, exp):
    assert V.route(path, v, anon, on) == exp


@pytest.mark.parametrize("val,state", [("1", "ligada"), ("sim", "ligada"), ("ON", "ligada"), ("", "desligada"),
                                       ("0", "desligada"), ("não", "desligada"), ("talvez", "invalida"),
                                       ("2", "invalida"), ("true ", "ligada")])
def test_configuracao_falha_fechada(monkeypatch, val, state):
    monkeypatch.setenv("TIL_VITRINE", val)
    assert V.config_state() == state
    assert V.enabled() is (state == "ligada")


def test_sem_variavel_vitrine_desligada(monkeypatch):
    monkeypatch.delenv("TIL_VITRINE", raising=False)
    assert V.enabled() is False


def test_public_kind():
    assert V.public_kind("", "cobertura") == "cobertura"
    assert V.public_kind("", "scout") == "inicio"
    assert V.public_kind("academia", "cobertura") == "academia"


# ============================================================== arquivo público (gerar / ler / sanear)
def _base(path):
    with sqlite3.connect(path) as c:
        c.execute("create table matches (match_id integer primary key, competition_name text, season_name text, "
                  "match_date text, home_team_name text, away_team_name text, home_score integer, away_score integer, "
                  "data_level text, data_source text)")
        c.executemany("insert into matches values (?,?,?,?,?,?,?,?,?,?)", [
            (1, "Liga Fictícia", "2026", "2026-11-30", "Time Secreto ESPN", "Outro Secreto", 1, 0, "BOXSCORE", "espn"),
            (2, "Liga Fictícia", "2026", "2026-11-29", "Clube FotMob X", "Clube FotMob Y", 2, 2, "EVENTS", "fotmob"),
            (3, "Copa Aberta", "2026", "2026-11-28", "Aberto A", "Aberto B", 3, 1, "RESULT", "openfootball"),
            (4, "Seleções", "2026", "2026-11-27", "País A", "País B", 0, 0, "RESULT", "intl"),
            (5, "Copa 2018", "2018", "2018-06-20", "Wy A", "Wy B", 1, 2, "EVENTS", "wyscout"),
            (6, "Copa 2022", "2022", "2022-12-18", "Argentina SB", "França SB", 3, 3, "EVENTS", "statsbomb"),
            (7, "Liga Nova", "2026", "2026-11-26", "Fonte Nova A", "Fonte Nova B", 1, 1, "RESULT", "fonte_nova"),
        ])
    return path


PRIVATE_NAMES = ("Time Secreto ESPN", "Outro Secreto", "Clube FotMob X", "Argentina SB", "Fonte Nova A")


def test_gerar_so_contagens_e_fontes_abertas(tmp_path):
    data = VP.build(_base(tmp_path / "b.db"), demo=50, today="2026-12-22")
    cov = data["cobertura"]
    assert cov["total_registros"] == 7 and cov["com_lances"] == 3 and cov["com_estatisticas"] == 1
    assert {r["fonte"] for r in cov["por_fonte"]} >= {"espn", "fotmob", "openfootball"}   # contagem é fato
    demo = data["demonstracao"]["resultados"]
    assert {r["fonte"] for r in demo} == {"openfootball", "intl", "wyscout"}
    blob = json.dumps(data, ensure_ascii=False)
    for name in PRIVATE_NAMES:                                       # nenhum time/placar de fonte barrada
        assert name not in blob
    for row in cov["por_competicao"]:
        assert set(row) == {"competicao", "registros", "com_lances", "com_estatisticas", "fontes", "ultima"}


def test_ler_saneia_arquivo_editado_a_mao(tmp_path):
    bad = {"versao": 1, "gerado_em": "2026-12-22", "origem": "<script>x</script>teste",
           "cobertura": {"total_registros": "abc", "por_fonte": [{"fonte": "espn", "registros": 5}]},
           "demonstracao": {"resultados": [
               {"fonte": "espn", "mandante": "Time Secreto ESPN", "visitante": "B", "gols_mandante": 1, "gols_visitante": 0},
               {"fonte": "statsbomb", "mandante": "Argentina SB", "visitante": "B", "gols_mandante": 1, "gols_visitante": 0},
               {"fonte": "ESPN ", "mandante": "Outro Secreto", "visitante": "B", "gols_mandante": 1, "gols_visitante": 0},
               {"fonte": "openfootball", "mandante": "Aberto A", "visitante": "Aberto B", "gols_mandante": 2,
                "gols_visitante": 1}]}}
    p = tmp_path / "v.json"
    p.write_text(json.dumps(bad), encoding="utf-8")
    data = VP.load(p)
    assert [r["mandante"] for r in data["demonstracao"]["resultados"]] == ["Aberto A"]
    assert data["cobertura"]["total_registros"] is None and "<" not in data["origem"]


@pytest.mark.parametrize("content", ["{", "[]", json.dumps({"versao": 99}), ""])
def test_arquivo_invalido_vira_ausente(tmp_path, content):
    p = tmp_path / "v.json"
    p.write_text(content, encoding="utf-8")
    assert VP.load(p) is None
    assert VP.load(tmp_path / "nao_existe.json") is None


def test_vitrine_independe_do_modo_da_api(monkeypatch):
    """TIL_API_FONTES=todas abre a API privada do dono — a vitrine continua só com ALLOW/ATTRIB."""
    monkeypatch.setenv("TIL_API_FONTES", "todas")
    assert not VP.is_public_source("espn") and not VP.is_public_source("statsbomb")
    assert VP.is_public_source("openfootball") and VP.is_public_source("wyscout")


def test_pagina_publica_nao_importa_a_base():
    """As páginas da vitrine não importam context/db/baixar_nucleo (funcionam SEM a base privada)."""
    import ast
    from pathlib import Path

    for f in ("src/ui/pages/vitrine.py", "src/ui/vitrine.py", "src/tools/vitrine_publica.py"):
        tree = ast.parse(Path(f).read_text(encoding="utf-8"))
        mods = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module}
        mods |= {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
        assert not mods & {"src.ui.context", "src.data_hub.db", "src.tools.baixar_nucleo", "src.data_hub.service",
                           "src.ui.warmup"}, f


# ============================================================== gate REAL rodando o app.py (AppTest)
@pytest.fixture
def app_run(monkeypatch, tmp_path):
    import dotenv
    from streamlit.testing.v1 import AppTest

    from src.tools import baixar_nucleo as BN
    from src.ui import accounts as A
    from src.ui import gate, loading, warmup

    monkeypatch.setattr(dotenv, "load_dotenv", lambda *a, **k: False)
    monkeypatch.setenv("TIL_MODO_PUBLICO", "1")
    monkeypatch.setenv("TIL_SENHA", "senha-de-teste-123")
    monkeypatch.setenv("TIL_VITRINE", "1")
    for k in ("TIL_CONTAS", "TIL_CONVITE", "TIL_VITRINE_CONTATO"):
        monkeypatch.delenv(k, raising=False)
    vit = tmp_path / "vitrine.json"
    vit.write_text(json.dumps(VP.build(_base(tmp_path / "b.db"), today="2026-12-22")), encoding="utf-8")
    monkeypatch.setenv("TIL_VITRINE_ARQUIVO", str(vit))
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
        real_prefetch()

    def spy_download(*_a, **_k):
        calls["download"] += 1
        BN._BOOT.update(done=True)

    monkeypatch.setattr(BN, "prefetch", spy_prefetch)
    monkeypatch.setattr(BN, "_boot_download", spy_download)
    monkeypatch.setattr(BN, "first_run_gate", lambda: calls.__setitem__("first_run_gate", calls["first_run_gate"] + 1))
    monkeypatch.setattr(warmup, "start", lambda *a, **k: calls.__setitem__("warmup", calls["warmup"] + 1))
    monkeypatch.setattr(loading, "splash_gate", lambda *a, **k: False)

    def new(v=None):
        at = AppTest.from_file(os.path.join(os.getcwd(), "app.py"), default_timeout=60)
        if v:
            at.query_params["v"] = v
        return at

    def settle():
        for t in threading.enumerate():
            if t.name == "til-site-base":
                t.join(5)

    new.calls, new.settle = calls, settle
    return new


def _texts(at) -> str:
    return " ".join(str(m.value) for m in at.markdown) + " " + " ".join(str(c.value) for c in at.caption)


def _nothing_prepared(calls):
    assert calls == {"prefetch": 0, "download": 0, "first_run_gate": 0, "warmup": 0}, calls


def test_anonimo_com_vitrine_ve_so_paginas_publicas(app_run):
    at = app_run()
    at.run()
    assert not at.exception
    assert len(at.text_input) == 0                                       # nenhum formulário de senha
    txt = _texts(at)
    assert "Tactical Intelligence Lab" in txt and "Como pedir acesso" in txt
    links = [str(getattr(e, "proto", None) and e.proto.page) for e in at.get("page_link")]
    assert links and all(any(k in x for k in V.PUBLIC_PATHS + ("entrar",)) for x in links), links
    app_run.settle()
    _nothing_prepared(app_run.calls)


@pytest.mark.parametrize("kind", ["cobertura", "demonstracao", "academia"])
def test_paginas_publicas_sem_dado_barrado(app_run, kind):
    at = app_run(v=kind)
    at.run()
    assert not at.exception and len(at.text_input) == 0
    txt = _texts(at)
    for name in PRIVATE_NAMES:
        assert name not in txt
    if kind == "demonstracao":
        assert "Aberto A" in txt and "Pappalardo" in txt              # fonte aberta + crédito do Wyscout
    if kind == "cobertura":
        assert "ESPN" in txt                                           # a CONTAGEM por fonte aparece, com a fonte
    app_run.settle()
    _nothing_prepared(app_run.calls)


def test_anonimo_sem_vitrine_e_barrado(app_run, monkeypatch):
    monkeypatch.setenv("TIL_VITRINE", "0")
    at = app_run()
    at.run()
    assert not at.exception and len(at.text_input) == 1                  # só a caixa de senha (como antes)
    assert "Como pedir acesso" not in _texts(at)
    app_run.settle()
    _nothing_prepared(app_run.calls)


@pytest.mark.parametrize("val", ["talvez", "2", "ligado"])
def test_configuracao_invalida_fica_fechada(app_run, monkeypatch, val):
    monkeypatch.setenv("TIL_VITRINE", val)
    at = app_run(v="cobertura")
    at.run()
    assert not at.exception and len(at.text_input) == 1
    assert "O tamanho real da base" not in _texts(at)
    app_run.settle()
    _nothing_prepared(app_run.calls)


@pytest.mark.parametrize("v", ["scout", "escalacao", "jogo", "dados", "assistente"])
def test_tela_privada_pelo_endereco_pede_login(app_run, v):
    at = app_run(v=v)
    at.run()
    assert not at.exception and len(at.text_input) == 1                  # formulário do gate
    assert any("exige login" in str(i.value) for i in at.info)
    app_run.settle()
    _nothing_prepared(app_run.calls)


def test_senha_errada_na_area_privada_nao_prepara(app_run):
    at = app_run(v="scout")
    at.run()
    at.text_input[0].input("chute-errado")
    at.button[0].click()
    at.run()
    assert [e.value for e in at.error] == ["Senha incorreta."]
    app_run.settle()
    _nothing_prepared(app_run.calls)


def test_depois_do_login_o_app_completo_volta(app_run):
    at = app_run(v="scout")
    at.run()
    at.text_input[0].input("senha-de-teste-123")
    at.button[0].click()
    at.run()
    assert not at.exception
    app_run.settle()
    assert app_run.calls["prefetch"] >= 1 and app_run.calls["download"] == 1   # só agora a base é preparada


def test_modo_contas_tambem_tem_vitrine(app_run, monkeypatch):
    monkeypatch.setenv("TIL_CONTAS", "1")
    at = app_run()
    at.run()
    assert not at.exception and len(at.text_input) == 0
    priv = app_run(v="scout")
    priv.run()
    assert not priv.exception and len(priv.text_input) >= 2             # entrar / criar conta
    app_run.settle()
    _nothing_prepared(app_run.calls)


# ============================================================== gate.authenticated / produtos / LGPD
def test_authenticated_no_pc_e_para_anonimo(monkeypatch):
    from src.ui import gate

    monkeypatch.delenv("TIL_MODO_PUBLICO", raising=False)
    monkeypatch.setattr(gate, "_headers", lambda: {"host": "localhost:8501"})
    assert gate.authenticated() is True
    monkeypatch.setenv("TIL_MODO_PUBLICO", "1")
    monkeypatch.setenv("TIL_SENHA", "x-teste")
    monkeypatch.delenv("TIL_CONTAS", raising=False)
    assert gate.authenticated() is False


def test_produtos_mantem_as_rotas():
    from src.ui import products as P

    class Pg:
        def __init__(self, u):
            self.url_path, self.title = u, u

    keys = sorted({k for p in P.PRODUCTS for k in p["paginas"]})
    pages = {k: Pg(k) for k in keys}
    g = P.groups(pages, [k for k in keys if k != "rankings"])
    names = [p["nome"] for p, _ in g]
    assert names == ["TIL Intelligence", "Scout", "MatchLab", "SquadLab", "DataLab", "Academia"]
    flat = [pg.url_path for _, items in g for pg in items]
    assert "rankings" not in flat and set(flat) == set(keys) - {"rankings"}


def test_apagar_conta_apaga_tentativas_do_email(tmp_path, monkeypatch):
    from src.ui import accounts as A

    monkeypatch.setattr(A, "_MEM", {})
    db = tmp_path / "c.db"
    A.create_account("Ana", "ana_1@x.com", "senha1234", path=db)
    A.throttle_fail("email:ana_1@x.com|203.0.113.7", path=db)
    A.throttle_fail("email:bob@x.com|203.0.113.7", path=db)
    A.mem_fail("email:ana_1@x.com|sessao-1")
    assert A.delete("ana_1@x.com", path=db) == ""
    with sqlite3.connect(db) as c:
        keys = [r[0] for r in c.execute("SELECT chave FROM tentativas")]
    assert keys == ["email:bob@x.com|203.0.113.7"] and not A._MEM
