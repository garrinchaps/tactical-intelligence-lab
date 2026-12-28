"""3ª conferência do PR #52 — dois achados próprios sobre os scripts que rodam na base REAL (GitHub Actions):

1. a bateria dos motores anunciava "Base: cheia", mas o app trocava para a base REDUZIDA do site na primeira leitura
   (146 mil atuações em 2 meses, em vez de 2,0 milhões em 3 anos);
2. o backtest baixava o pacote de artefatos e não o abria: dizia que valor de mercado, transferências e idade eram
   "indisponíveis nesta base", quando estavam no arquivo baixado."""

import os
import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path("scripts").resolve()))


def _db(path: Path, games: int) -> Path:
    con = sqlite3.connect(path)
    con.executescript("CREATE TABLE matches(match_id INTEGER PRIMARY KEY, match_date TEXT);"
                      "CREATE TABLE match_player_stats(match_id INTEGER, player_name TEXT, minutes REAL);"
                      "CREATE TABLE match_lineups(match_id INTEGER, player_name TEXT);")
    for i in range(games):
        con.execute("INSERT INTO matches VALUES (?, ?)", (i, f"2026-0{1 + i % 9}-01"))
        con.executemany("INSERT INTO match_player_stats VALUES (?, ?, ?)", [(i, "Ana", 90), (i, "Bia", None)])
        con.execute("INSERT INTO match_lineups VALUES (?, ?)", (i, "Ana"))
    con.commit()
    con.close()
    return path


@pytest.fixture()
def package(tmp_path, monkeypatch):
    """O pacote publicado, como no GitHub Actions: base cheia + artefatos, e a base do site noutro arquivo."""
    from src.tools import baixar_nucleo as BN
    from src.tools import site_pacote as SP

    out = tmp_path / "site"
    out.mkdir()
    site = _db(tmp_path / "reduzida.db", 2)
    calls = []

    def fetch(repo=None, dest_dir=None, with_artifacts=False, progress=print):
        _db(out / "nucleo.db", 7)
        if with_artifacts:
            (out / SP.ART_TGZ).write_bytes(b"x")
        return {"arquivos": {SP.WORK_GZ: {}, SP.ART_TGZ: {}}}

    def ensure_site(*a, **k):                              # o app do site aponta para a base REDUZIDA
        calls.append("ensure_site")
        os.environ["TACTICAL_DB_PATH"] = str(site)
        return "pronta"

    monkeypatch.setattr(SP, "OUT_DIR", out)
    monkeypatch.setattr(SP, "fetch", fetch)
    monkeypatch.setattr(BN, "ensure_site", ensure_site)
    monkeypatch.setattr(BN, "_extract_to_staging", lambda tgz, dest: calls.append("extraiu") or {})
    monkeypatch.setattr(BN, "_promote_artifacts", lambda staging: calls.append("promoveu") or 521)
    monkeypatch.delenv("DATABASE_PATH", raising=False)
    monkeypatch.setenv("HF_TOKEN", "definido-no-teste")
    monkeypatch.setenv("TIL_SITE_REPO", "dono/dataset")
    monkeypatch.setenv("TACTICAL_DB_PATH", str(tmp_path / "ainda-nao-existe.db"))
    return {"cheia": out / "nucleo.db", "site": site, "calls": calls}


def test_o_app_abre_a_mesma_base_que_o_script_preparou(package):
    import raio_x_clubes as R
    from scripts.fetch_db import ensure_database

    R._base()
    assert Path(ensure_database()).resolve() == package["cheia"].resolve()     # antes: a base reduzida do site


def test_o_backtest_abre_o_pacote_de_artefatos_antes_de_rodar(package, monkeypatch, capsys):
    import validacao_backtest as VB
    from src.validation import backtest as V

    seen = {}

    def fake(args):                                         # como o de verdade: grava o relatório onde mandaram
        seen["antes"] = list(package["calls"])
        Path(args[args.index("--saida") + 1]).write_text('{"base": {"atuacoes": 7}}', encoding="utf-8")
        return 0

    monkeypatch.setattr(V, "main", fake)
    assert VB.main() == 0
    assert "promoveu" in seen["antes"]                      # antes: baixava e deixava fechado
    assert '"atuacoes": 7' in capsys.readouterr().out


def test_relatorio_de_outra_execucao_nunca_sai_como_se_fosse_desta(package, monkeypatch, capsys, tmp_path):
    """Regressão do de5de53 (o CI pegou): o script lia sempre o mesmo arquivo. Sem relatório novo ele quebrava; com um
    de ontem no lugar, imprimiria os números de ontem como os desta execução."""
    import validacao_backtest as VB
    from src.validation import backtest as V

    old = tmp_path / "validacao.json"
    old.write_text('{"base": {"atuacoes": 999999}}', encoding="utf-8")
    monkeypatch.setattr(V, "OUT_PATH", old)
    monkeypatch.setattr(V, "main", lambda args: 0)          # terminou "bem", mas não gravou nada
    assert VB.main() != 0
    out = capsys.readouterr().out
    assert "999999" not in out and "sem relatório" in out


def test_o_rotulo_diz_qual_base_e_o_que_ha_nela(package):
    import _base_real as BR

    info = BR.prepare(say=lambda m: None)
    assert info["rotulo"].startswith("cheia") and info["partidas"] == 7 and info["atuacoes"] == 7
    assert info["periodo_atuacoes"] == ["2026-01-01", "2026-07-01"]
    txt = BR.banner(info)
    assert "cheia" in txt and "7 atuações" in txt and "definido-no-teste" not in txt
    BR.check_app_base(info)                                 # não reclama: é a mesma
    os.environ["TACTICAL_DB_PATH"] = str(package["site"])
    with pytest.raises(SystemExit, match="OUTRA base"):
        BR.check_app_base(info)


def test_a_base_do_site_pode_ser_pedida_e_sai_rotulada(package):
    import _base_real as BR

    info = BR.prepare(prefer="site", say=lambda m: None)
    assert info["rotulo"].startswith("reduzida do site") and info["partidas"] == 2


def test_sem_token_ou_com_falha_usa_a_do_site_e_nunca_mostra_credencial(package, monkeypatch, capsys):
    import _base_real as BR
    from src.tools import site_pacote as SP

    def broken(*a, **k):
        raise RuntimeError("definido-no-teste")

    monkeypatch.setattr(SP, "fetch", broken)
    info = BR.prepare()
    out = capsys.readouterr().out
    assert info["rotulo"].startswith("reduzida do site") and "RuntimeError" in out and "definido-no-teste" not in out


def test_o_segundo_passo_do_mesmo_trabalho_nao_baixa_de_novo(package, monkeypatch):
    import _base_real as BR
    from src.tools import site_pacote as SP

    a = BR.prepare(say=lambda m: None)
    monkeypatch.setattr(SP, "fetch", lambda *x, **k: pytest.fail("baixou de novo"))
    b = BR.prepare(say=lambda m: None)
    assert {k: v for k, v in a.items()} == b


# ------------------------------------------------------------------ medir de novo na mesma amostra depois que o robô publica outra base
def _history(asked):
    import httpx

    from src.tools.hf_http import HFRepo

    published = {"main": "20261225T184000Z", "c3": "20261225T184000Z", "c2": "20261224T183922Z"}

    def answer(req):
        asked.append(req.url.path)
        if "/commits/" in req.url.path:
            return httpx.Response(200, json=[{"id": x} for x in ("c3", "c2", "c1")] if req.url.params.get("p") == "0" else [])
        rev = req.url.path.split("/resolve/")[1].split("/")[0]
        return httpx.Response(200, json={"versao": published[rev]}) if rev in published else httpx.Response(404)

    return HFRepo("dono/base", tok="hf_" + "x" * 34, client=httpx.Client(transport=httpx.MockTransport(answer)))


def test_a_versao_pedida_e_achada_no_historico_e_tudo_baixa_do_mesmo_envio():
    from src.tools import site_pacote as SP

    r = _history([])
    assert SP.at_version(r, "20261224T183922Z")["versao"] == "20261224T183922Z" and "/resolve/c2/" in r.resolve_url("x")


def test_versao_que_nao_existe_e_erro_e_nunca_a_mais_nova():
    from src.tools import site_pacote as SP

    r = _history([])
    with pytest.raises(SystemExit, match="20200101T000000Z"):
        SP.at_version(r, "20200101T000000Z")


def test_a_medicao_com_base_fixa_nao_troca_de_amostra_calada(package, monkeypatch):
    import _base_real as BR
    from src.tools import site_pacote as SP

    monkeypatch.setenv("TIL_BASE_VERSAO", "20261224T183922Z")
    monkeypatch.setattr(SP, "fetch", lambda *a, **k: (_ for _ in ()).throw(OSError("sem rede")))
    with pytest.raises(SystemExit, match="sem trocar de amostra"):
        BR.prepare("cheia")
