"""Rodada 28l — no site (pouca memória) o processo de fundo não sobe e o pré-aquecimento fica só no essencial."""
from src.data_hub import autosync
from src.ui import warmup


def test_site_nao_liga_processo_de_fundo(monkeypatch):
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.delenv("TIL_MODO_PUBLICO", raising=False)
    monkeypatch.delenv("TIL_SITE_AUTO_SYNC", raising=False)
    monkeypatch.setenv("AUTO_SYNC", "1")
    monkeypatch.setenv("TIL_SITE_REPO", "dono/base")
    assert autosync.enabled() is False
    monkeypatch.setenv("TIL_SITE_AUTO_SYNC", "1")
    assert autosync.enabled() is True


def test_pc_continua_com_atualizacao(monkeypatch):
    for k in ("TIL_SITE_REPO", "TIL_SITE", "TIL_POUCA_MEMORIA", "TIL_MODO_PUBLICO"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("AUTO_SYNC", "1")
    assert autosync.enabled() is True


def test_site_preaquece_so_o_essencial(monkeypatch):
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.setenv("TIL_SITE_REPO", "dono/base")
    monkeypatch.setattr(warmup, "_read_recent", lambda: {"jogos": [1, 2], "times": ["X"]})
    nomes = [n for n, _ in warmup._plan()]
    assert nomes == ["Abrindo a base e o catálogo de partidas", "Mercado do Scout"]
    monkeypatch.delenv("TIL_SITE_REPO")
    assert len(warmup._plan()) > 2
