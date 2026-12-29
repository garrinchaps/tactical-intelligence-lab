"""O robô do site dizia "falhou" para etapa sem novidade e "SEM NOVIDADES" para 1.500 resumos baixados (29/12/2026)."""
import subprocess

from src.data_hub import sync
from src.tools import site_atualizar as SA


def test_resumos_e_narracoes_baixados_contam_como_dado():
    assert sync.step_state({"resumos": 1500, "errors": 0, "pendentes": 2511}) == sync.COM_DADOS
    assert sync.step_state({"narracoes": 3, "sem_narracao": 164, "errors": 0}) == sync.COM_DADOS
    assert sync.step_state({"narracoes": 0, "sem_narracao": 164, "pendentes": 9}) == sync.SEM_NOVIDADES


def _with_code(monkeypatch, code):
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, code))


def test_sincronizacao_sem_novidade_nao_e_falha(monkeypatch, capsys):
    _with_code(monkeypatch, 3)
    assert SA._run(["-m", "src.data_hub.sync", "--only", "espn_narracao"], "narração", 1) is True
    out = capsys.readouterr().out
    assert "sem novidades" in out and "falhou" not in out


def test_falha_de_verdade_continua_falha(monkeypatch, capsys):
    _with_code(monkeypatch, 1)
    assert SA._run(["-m", "src.data_hub.sync", "--only", "espn_narracao"], "narração", 1) is False
    _with_code(monkeypatch, 3)                       # 3 só quer dizer "sem novidades" na sincronização
    assert SA._run(["-m", "src.scout.snapshot"], "Scout", 1) is False
    assert "falhou" in capsys.readouterr().out


def test_fonte_bloqueada_nao_vira_sem_novidades(monkeypatch, capsys):
    assert sync.exit_code({"a": {"status": "BLOQUEADA"}, "b": {"added": 0}}) == 4
    assert sync.exit_code({"a": {"status": "BLOQUEADA"}, "b": {"added": 5}}) == 0
    assert sync.exit_code({"a": {"status": "BLOQUEADA"}, "b": {"status": "ERRO"}}) == 1
    _with_code(monkeypatch, 4)
    assert SA._run(["-m", "src.data_hub.sync", "--only", "espn"], "ESPN", 1) is False
    assert "falhou" in capsys.readouterr().out
