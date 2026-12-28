"""Rodada 34 — pré-jogo: as três leituras do rival viram UMA aba com seletor (nada de conteúdo perdido); plural certo."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = (ROOT / "src/ui/pages/squad.py").read_text(encoding="utf-8")


def test_uma_aba_do_rival_com_as_tres_partes():
    from src.ui.pages.squad import RIVAL_VIEWS

    assert '"🔍 Rival"' in SRC
    assert '"🧠 Modelo de jogo do rival"' not in SRC and '"🔍 Leitura do rival"' not in SRC
    assert len(RIVAL_VIEWS) == 3
    # o conteúdo das três continua lá: fragilidades/quem decide, modelo de jogo + plano, relatório do olheiro
    for marker in ("Fragilidades por setor", "Quem decide do lado deles", "identity_view.render(rival",
                   "TI.opposition_plan", "team_report_view.render(rival"):
        assert marker in SRC, marker
    assert "tabs[-1]" not in SRC and "tabs[-2]" not in SRC


def test_plural_do_quem_decide():
    from src.ui.pages.squad import _count, _last_games

    assert _count(1, "gol", "gols") == "1 gol" and _count(2, "gol", "gols") == "2 gols"
    assert _count(None, "gol", "gols") == "sem registro de gols"
    assert _last_games(1) == "no último jogo" and _last_games(4) == "nos últimos 4 jogos"
