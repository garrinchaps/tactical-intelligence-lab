"""H3: nenhum teste pode acessar a internet nem gastar cota de API (a rede real é bloqueada aqui)."""
import os
import tempfile

import pytest


def pytest_configure(config):
    """Rodada 28t (TIL-012): NENHUM teste abre a base real. Antes, uma pergunta ao analista dinâmico abria o banco padrão
    (database/tactical_lab.db) — no PC são 19 GB e, com o app ou a atualização gravando, o teste esperava o banco
    (busy_timeout de 60 s, 2 vezes: o "no tests ran in 121 s"), além do risco de gravar na base de verdade."""
    tmp = tempfile.mkdtemp(prefix="til_testes_")
    path = os.path.join(tmp, "testes.db")
    os.environ["TACTICAL_DB_PATH"] = path      # .env nunca sobrescreve (load_dotenv não troca o que já existe)
    os.environ["DATABASE_PATH"] = path
    os.environ["TIL_TESTES"] = "1"


@pytest.fixture(autouse=True)
def _sem_rede(monkeypatch):
    from src.data_hub import net

    def bloqueado(url, *a, **k):
        raise net.NetError(f"rede bloqueada nos testes (tentou {str(url)[:60]})")
    monkeypatch.setattr(net, "_send", bloqueado)
    yield


@pytest.fixture(autouse=True)
def _sem_catalogo_em_disco(monkeypatch):
    """Rodada 22: o catálogo em memória/disco é por processo — nos testes cada banco temporário começa do zero."""
    monkeypatch.setenv("TIL_CATALOGO_DISCO", "0")
    from src.data_hub.db import DataHubDB

    DataHubDB._CAT.clear()
    yield
    DataHubDB._CAT.clear()


@pytest.fixture(autouse=True)
def _ops_isolado(monkeypatch, tmp_path):
    """Rodada 29: disjuntores/registro dos atuadores (src/ops) num diretório só do teste — nunca data/ops do repositório."""
    monkeypatch.setenv("TIL_OPS_DIR", str(tmp_path / "ops"))
    yield
