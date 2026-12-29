"""Contrato de estados do robô do site (Mesa, TIL-35-OPS-001/002/018/019 e QA-020). Nada aqui usa rede, segredo ou base privada.

Em 29/12/2026 o robô escreveu "falhou" para etapa sem novidade e "SEM NOVIDADES" para 1.500 resumos baixados; e uma falha nas etapas
semanais, nos Rankings ou na recuperação dos dias perdidos não aparecia no estado final."""
import json
import subprocess
from datetime import datetime, timezone

import pytest

from src.data_hub import sync
from src.tools import site_atualizar as SA

DADOS, NADA, OFF, BLOQ, ERRO = sync.COM_DADOS, sync.SEM_NOVIDADES, sync.DESATIVADO, sync.BLOQUEADO, sync.FALHOU
SYNC = ["-m", "src.data_hub.sync", "--only", "espn_resumos"]


# ------------------------------------------------------------------ uma fonte
@pytest.mark.parametrize("result,state", [
    ({"resumos": 1500, "errors": 0, "pendentes": 2511}, DADOS),
    ({"narracoes": 3, "sem_narracao": 164, "errors": 0}, DADOS),
    ({"narracoes": 0, "sem_narracao": 164, "errors": 1, "pendentes": 9}, NADA),       # a fonte respondeu: não há narração
    ({"resumos": 0, "errors": 0}, NADA),
    ({"resumos": 0, "errors": 40}, ERRO),                                              # rede fora do ar: todo pedido deu erro
    ({"resumos": 30, "errors": 2}, sync.COM_ERROS),                                    # 2 de 32 pedidos: acima do limite (QA-024)
    ({"status": "DESATIVADA"}, OFF),
    ({"status": "BLOQUEADA", "motivo": "HTTP 403"}, BLOQ),
    ({"status": "COTA"}, BLOQ),
    ({"detalhes": 5, "acesso_negado": True}, BLOQ),
    ({"status": "ERRO"}, ERRO)])
def test_estado_de_uma_fonte(result, state):
    assert sync.step_state(result) == state


@pytest.mark.parametrize("results,code", [
    ({"a": {"added": 0}, "b": {"added": 0}}, 3),
    ({"a": {"status": "DESATIVADA"}}, 5),
    ({"a": {"status": "DESATIVADA"}, "b": {"added": 0}}, 3),
    ({"a": {"status": "BLOQUEADA"}, "b": {"added": 0}}, 4),
    ({"a": {"status": "BLOQUEADA"}, "b": {"added": 5}}, 0),                            # o JSON continua dizendo que "a" foi bloqueada
    ({"a": {"status": "BLOQUEADA"}, "b": {"status": "ERRO"}}, 1),
    ({"a": {"added": 0}, "prefetch_boxscores": {"errors": 1}}, 3)])                    # o complemento não derruba a fonte pedida
def test_codigo_de_saida_da_sincronizacao(results, code):
    assert sync.exit_code(results) == code


def test_json_diz_o_estado_de_cada_fonte_sem_credencial(monkeypatch, tmp_path):
    out = tmp_path / "e.json"
    monkeypatch.setenv("TIL_SYNC_ESTADO", str(out))
    key = "AI" "za" + "x" * 35
    sync._finish({"a": {"status": "BLOQUEADA", "motivo": f"HTTP 403 em ?key={key}"}, "b": {"resumos": 50, "errors": 2}})
    d = json.loads(out.read_text(encoding="utf-8"))
    assert d["a"]["estado"] == BLOQ and d["b"] == {"estado": DADOS, "erros": 2, "motivo": "", "contagens": {"resumos": 50, "errors": 2}}
    assert key not in out.read_text(encoding="utf-8")


# ------------------------------------------------------------------ uma etapa do robô
def child(monkeypatch, code, sources=None):
    def run(cmd, timeout=None, env=None):
        if code == "timeout":
            raise subprocess.TimeoutExpired(cmd, timeout)
        if sources is not None:
            open(env["TIL_SYNC_ESTADO"], "w", encoding="utf-8").write(json.dumps(sources))
        return subprocess.CompletedProcess(cmd, code)
    monkeypatch.setattr(subprocess, "run", run)


@pytest.mark.parametrize("args,code,state", [
    (SYNC, 0, DADOS), (SYNC, 3, NADA), (SYNC, 4, BLOQ), (SYNC, 5, OFF), (SYNC, 1, ERRO), (SYNC, 8, ERRO), (SYNC, -9, ERRO),
    (SYNC, "timeout", SA.TIMEOUT),
    (["-m", "src.scout.snapshot"], 0, DADOS), (["-m", "src.scout.snapshot"], 6, SA.REJEITADO), (["-m", "src.scout.snapshot"], 3, ERRO),
    (["-m", "src.scout.evaluation"], 0, DADOS), (["-m", "src.scout.evaluation"], 3, ERRO), (["-m", "src.scout.evaluation"], 6, ERRO)])
def test_cada_comando_tem_o_seu_dicionario_de_codigos(monkeypatch, capsys, args, code, state):
    child(monkeypatch, code)
    assert SA._run(args, "etapa", 1)["estado"] == state
    assert f"etapa: {state}" in capsys.readouterr().out                                # o terminal diz o mesmo que o registro


def test_fonte_bloqueada_aparece_mesmo_quando_outra_trouxe_dado(monkeypatch):
    child(monkeypatch, 0, {"a": {"estado": BLOQ, "erros": 0, "motivo": "HTTP 403"}, "b": {"estado": DADOS, "erros": 0, "motivo": ""}})
    r = SA._run(SYNC, "etapa", 1)
    assert r["estado"] == BLOQ and r["fontes"]["a"]["motivo"] == "HTTP 403"


def test_scout_recusado_nao_sai_como_sucesso(monkeypatch):
    from src.scout import snapshot as SN
    import src.data_hub.db as D

    monkeypatch.setattr(D, "DataHubDB", lambda *a, **k: None)
    monkeypatch.setattr(SN, "rebuild", lambda db: {"ultima_rejeicao": {"motivo": "menos jogadores"}})
    assert SN.main() == SN.REJECTED_EXIT and SA.SCOUT_CODES[SN.REJECTED_EXIT] == SA.REJEITADO


# ------------------------------------------------------------------ a execução inteira
@pytest.mark.parametrize("steps,diff,state", [
    ([NADA, NADA], [], SA.NO_NEW_DATA), ([OFF, NADA], [], SA.NO_NEW_DATA), ([DADOS, ERRO], [], SA.PARTIAL),
    ([DADOS, BLOQ], [], SA.PARTIAL), ([NADA, SA.TIMEOUT], [], SA.PARTIAL), ([BLOQ, ERRO], [], SA.FAILED),
    ([ERRO, DADOS], ["matches"], SA.PUBLISHED_PARTIAL), ([DADOS, NADA], ["matches"], SA.PUBLISHED)])
def test_estado_final(steps, diff, state):
    assert SA.decide_state(True, steps, diff, False, False) == state


def test_todo_estado_tem_codigo_e_nenhum_reusa_os_da_sincronizacao():
    states = (SA.PUBLISHED, SA.PUBLISHED_PARTIAL, SA.NO_NEW_DATA, SA.PARTIAL, SA.SKIPPED_MISSING_TOKEN, SA.FAILED)
    assert set(SA.EXIT_CODES) == set(states)
    assert not {SA.EXIT_CODES[SA.PARTIAL], SA.EXIT_CODES[SA.SKIPPED_MISSING_TOKEN]} & {*SA.SYNC_CODES, *SA.SCOUT_CODES, 1}


@pytest.fixture
def robot(monkeypatch, tmp_path):
    """O robô inteiro com subprocessos, pacote e envio simulados. `robot(falhas)`: {pedaço do nome da etapa: estado}."""
    import src.tools.sync_silencioso as SS
    from src.tools import site_pacote as SP
    from tests.test_r27x_site import _db

    sent, built = [], []
    man = {"versao": "v", "perfil": "B", "teto_mb": 900, "atualizado_em_scout": datetime(2026, 1, 1, tzinfo=timezone.utc).isoformat()}
    monkeypatch.setattr(SP, "OUT_DIR", tmp_path)
    monkeypatch.setattr(SP, "fetch", lambda dest_dir=None, **k: _db(dest_dir / "nucleo.db") or dict(man))
    monkeypatch.setattr(SP, "build", lambda *a, **k: built.append(k))
    monkeypatch.setattr(SP, "send", lambda *a, **k: sent.append(1))
    monkeypatch.setattr(SS, "catch_up", lambda **k: {"dias": 0, "estado": NADA})
    monkeypatch.setattr(SA, "coverage_manifest", lambda db: {"janela_dias": 30, "ate": "2026-12-29"})   # a base mínima do teste não tem as colunas
    monkeypatch.setenv("HF_TOKEN", "teste-sem-valor")
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path / "resumo.md"))
    for k in ("TACTICAL_DB_PATH", "ENABLE_FOTMOB", "ENABLE_ESPN_PUBLIC_FEED", "AUTO_SYNC"):
        monkeypatch.setenv(k, "x")

    def go(bad=None, argv=("--semanal",)):
        def run(args, label, t):
            st = next((v for k, v in (bad or {}).items() if k in label), DADOS)
            return {"etapa": label, "estado": st, "codigo": 0 if st == DADOS else 1, "segundos": 1, "fontes": {}}
        monkeypatch.setattr(SA, "_run", run)
        code = SA.main(list(argv))
        return code, json.loads((tmp_path / "site_estado.json").read_text(encoding="utf-8")), (tmp_path / "resumo.md").read_text(encoding="utf-8")
    go.sent, go.built, go.mp, go.SS, go.SP = sent, built, monkeypatch, SS, SP
    return go


def test_tudo_certo_publica(robot):
    code, doc, md = robot()
    assert code == 0 and doc["estado"] == SA.PUBLISHED and robot.sent and "com problema" not in md
    assert len(doc["manifesto"]["etapas"]) == 11


@pytest.mark.parametrize("name", ["resultados e próximos", "estatísticas, escalações", "narração", "números completos", "Minutos", "elencos",
                                  "Transfermarkt", "Apelidos", "Rankings"])
@pytest.mark.parametrize("state", [ERRO, BLOQ, SA.TIMEOUT])
def test_falha_de_qualquer_etapa_aparece_no_estado_no_json_no_resumo_e_no_terminal(robot, capsys, name, state):
    code, doc, md = robot({name: state})
    assert code == 0 and doc["estado"] == SA.PUBLISHED_PARTIAL and robot.sent
    step = next(e for e in doc["manifesto"]["etapas"] if name in e["etapa"])
    out = capsys.readouterr().out
    assert step["estado"] == state and "::warning::" in out
    assert all(step["etapa"] in t and state in t for t in (doc["detalhe"], md, out))


def test_scout_recusado_mantem_o_anterior(robot):
    code, doc, _ = robot({"Scout": SA.REJEITADO, "Rankings": ERRO})
    assert code == 7 and doc["estado"] == SA.PARTIAL and not robot.sent                 # nada mudou na base e o Scout novo não serve


def test_recuperacao_que_quebra_nao_some(robot):
    def boom(**k):
        raise ConnectionError("sem rede")
    robot.mp.setattr(robot.SS, "catch_up", boom)
    code, doc, _ = robot()
    assert doc["estado"] == SA.PUBLISHED_PARTIAL and doc["manifesto"]["etapas"][0]["motivo"] == "ConnectionError"


def test_manifesto_com_erro_nao_some(robot):
    robot.mp.setattr(SA, "coverage_manifest", lambda db: {"erro": "OperationalError: x"})
    assert robot()[1]["estado"] == SA.PUBLISHED_PARTIAL


@pytest.mark.parametrize("where", ["fetch", "build", "send"])
def test_pacote_que_falha_termina_vermelho_e_com_estado(robot, where):
    def boom(*a, **k):
        raise OSError("disco")
    robot.mp.setattr(robot.SP, where, boom)
    code, doc, _ = robot()
    assert code == 1 and doc["estado"] == SA.FAILED and not robot.sent


def test_sem_token_nada_e_pedido(robot):
    robot.mp.setenv("HF_TOKEN", "")
    code, doc, _ = robot()
    assert code == 8 and doc["estado"] == SA.SKIPPED_MISSING_TOKEN and not robot.built


# ------------------------------------------------------------------ recuperação dos dias perdidos (TIL-35-OPS-023)
@pytest.fixture
def recover(monkeypatch, tmp_path):
    """`catch_up` de verdade, com o conector da ESPN de verdade; só o pedido HTTP é simulado. Duas ligas × ontem e hoje = 4 pedidos."""
    import src.data_hub.sources.espn as X
    from src.data_hub.db import DataHubDB
    from src.data_hub.service import MatchDataService
    from src.tools import sync_silencioso as SS
    import src.data_hub.service as SV

    db = DataHubDB(tmp_path / "r.db")
    monkeypatch.setenv("ENABLE_FOTMOB", "false")
    monkeypatch.setenv("ENABLE_ESPN_PUBLIC_FEED", "true")
    monkeypatch.setattr(X, "LEAGUES", {"bra.1": 1, "eng.1": 1})
    monkeypatch.setattr(SV, "MatchDataService", lambda *a, **k: MatchDataService(db=db))
    monkeypatch.setattr(X.EspnProvider, "ingest_event", lambda self, mid: None)

    def go(get):
        calls = []

        def _get(self, url, params, max_age_s=None):
            calls.append(url)
            return get(len(calls), url)
        monkeypatch.setattr(X.EspnProvider, "_get", _get)
        return SS.catch_up()
    go.mp, go.X = monkeypatch, X
    return go


def finished(i=2):
    return {"events": [{"id": i, "date": "2026-12-28T19:00Z", "season": {"year": 2026}, "competitions": [{
        "status": {"type": {"completed": True, "state": "post"}},
        "competitors": [{"homeAway": "home", "score": "1", "team": {"displayName": "Cruzeiro"}},
                        {"homeAway": "away", "score": "0", "team": {"displayName": "Atlético-MG"}}]}]}]}


def boom(exc):
    def get(n, url):
        raise exc
    return get


def test_recuperacao_com_a_rede_fora_do_ar_e_falha(recover):
    from src.data_hub.net import NetError

    r = recover(boom(NetError("sem conexão")))
    assert r["estado"] == ERRO and r["fontes"]["espn"]["erros"] == 4 and "sem conexão" in r["fontes"]["espn"]["motivo"]


def test_recuperacao_recusada_pela_fonte_e_bloqueio(recover):
    from src.data_hub.http import AccessDenied

    assert recover(boom(AccessDenied(403, "Acesso negado (HTTP 403)")))["estado"] == BLOQ


def test_recuperacao_sem_jogo_e_sem_novidades(recover):
    r = recover(lambda n, url: {"events": []})
    assert r["estado"] == NADA and r["fontes"]["espn"]["erros"] == 0 and r["fontes"]["fotmob"]["estado"] == OFF


def test_recuperacao_com_jogos_traz_dado(recover):
    r = recover(lambda n, url: finished() if "bra.1" in url else {"events": []})
    assert r["estado"] == DADOS and r["resultados"] >= 1


def test_recuperacao_com_uma_liga_fora_do_ar_nao_e_execucao_saudavel(recover):
    from src.data_hub.net import NetError

    def get(n, url):
        if "eng.1" in url:
            raise NetError("tempo esgotado")
        return finished()
    r = recover(get)
    assert r["estado"] == sync.COM_ERROS and r["resultados"] >= 1 and r["fontes"]["espn"]["erros"] == 2


def test_recuperacao_com_excecao_inesperada_guarda_o_motivo_sem_credencial(recover):
    key = "AI" "za" + "x" * 35

    def broken(self, leagues=None):
        raise RuntimeError(f"quebrou em ?key={key}")
    recover.mp.setattr(recover.X.EspnProvider, "live_tick", broken)
    r = recover(lambda n, url: {})
    assert r["estado"] == ERRO and "RuntimeError" in r["fontes"]["espn"]["motivo"] and key not in json.dumps(r)


def test_recuperacao_com_tudo_desligado(recover):
    recover.mp.setenv("ENABLE_ESPN_PUBLIC_FEED", "false")
    assert recover(lambda n, url: {})["estado"] == OFF


@pytest.mark.parametrize("state", [ERRO, BLOQ, sync.COM_ERROS])
def test_falha_da_recuperacao_fica_visivel_com_as_etapas_seguintes_certas(robot, state):
    src = {"espn": {"estado": state, "erros": 4, "motivo": "NetError: sem conexão", "contagens": {}}}
    robot.mp.setattr(robot.SS, "catch_up", lambda **k: {"dias": 3, "estado": state, "fontes": src})
    code, doc, md = robot()
    assert code == 0 and doc["estado"] == SA.PUBLISHED_PARTIAL and "sem conexão" in md
    assert "Recuperação dos dias perdidos" in doc["detalhe"] and state in doc["detalhe"]


def test_barra_do_app_nao_diz_conferido_quando_a_fonte_falhou(monkeypatch):
    from src.data_hub import autosync as A

    monkeypatch.setattr(A, "_results", {"running": True, "ultimo": None, "partidas": 0, "erro": None})
    monkeypatch.setattr(A, "enabled", iter([True, False]).__next__)
    monkeypatch.setattr("time.sleep", lambda s: None)
    monkeypatch.setattr(A, "refresh_recent_results", lambda db: {"fotmob": 0, "espn": 0, "fontes": {
        "espn": {"estado": ERRO, "erros": 4, "motivo": "NetError: sem conexão"}}})
    A._results_loop()
    assert A._results["ultimo"] is None and "sem conexão" in A._results["erro"]


# ------------------------------------------------------------------ dado parcial com erros (TIL-35-QA-024): limite de 5% dos pedidos
@pytest.mark.parametrize("result,state", [
    ({"resumos": 95, "errors": 5}, DADOS), ({"resumos": 94, "errors": 6}, sync.COM_ERROS), ({"resumos": 1500, "errors": 1}, DADOS),
    ({"narracoes": 0, "sem_narracao": 80, "errors": 20}, sync.COM_ERROS),
    ({"clubes": 10, "jogadores": 300, "errors": 2}, sync.COM_ERROS),                   # 2 de 12 clubes, não 2 de 302 atletas
    ({"added": 0, "updated": 25700, "respondidos": 100, "errors": 2}, DADOS),
    ({"added": 0, "updated": 25700, "respondidos": 60, "errors": 44}, sync.COM_ERROS),
    ({"added": 9, "errors": 1}, sync.COM_ERROS),                                       # não se sabe de quantos pedidos: não é dado como saudável
    ({"resumos": 10, "errors": 90, "recusados": 90}, BLOQ), ({"resumos": 0, "errors": 40, "recusados": 40}, BLOQ)])
def test_limite_de_erros(result, state):
    assert sync.step_state(result) == state


def test_etapa_com_erros_demais_tem_codigo_proprio_e_nao_publica_como_normal(monkeypatch):
    assert sync.exit_code({"a": {"resumos": 30, "errors": 10}}) == 9
    child(monkeypatch, 9)
    assert SA._run(SYNC, "etapa", 1)["estado"] == sync.COM_ERROS
    assert SA.decide_state(True, [sync.COM_ERROS, DADOS], ["matches"], True, False) == SA.PUBLISHED_PARTIAL


def test_poucos_erros_publicam_mas_aparecem_no_resumo():
    md = SA.manifest_markdown({"etapas": [{"etapa": "ESPN", "estado": DADOS, "codigo": 0, "segundos": 1, "fontes": {
        "espn_resumos": {"estado": DADOS, "erros": 3, "motivo": "NetError: tempo esgotado"}}}]})
    assert "| 3 | NetError: tempo esgotado |" in md
