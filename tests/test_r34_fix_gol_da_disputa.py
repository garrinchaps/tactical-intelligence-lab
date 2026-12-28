"""Rodada 34 — a disputa de pênaltis não é gol do atleta: a lista de jogos da página do jogador dava 4 gols a Mbappé e 3 a Messi na final de 2022."""
import pytest

from tests.test_r34_fix_xg_dos_lances import base, final  # noqa: F401 — a final guardada numa base de teste


@pytest.mark.parametrize("name, goals", [("Kylian Mbappé Lottin", 3), ("Lionel Andrés Messi Cuccittini", 2), ("Gonzalo Ariel Montiel", 0)])
def test_gols_sem_a_disputa_de_penaltis(base, name, goals):  # noqa: F811
    from src.ui.pages import players_search as PS

    games, scout = PS.player_matches.__wrapped__(name).set_index("match_id"), PS.player_scout.__wrapped__((name,)).set_index("match_id")
    assert games.loc[101, "gols"] == scout.loc[101, "gols"] == goals
    assert games.loc[101, "finalizacoes"] == scout.loc[101, "finalizacoes"] and games.loc[101, "xg"] == pytest.approx(scout.loc[101, "xg"], abs=.01)
