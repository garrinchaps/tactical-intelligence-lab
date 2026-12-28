"""Rodada 34 — o histórico do Scout masculino lia as partidas femininas e as de base.

`load_player_history` tem dois caminhos. O que recebe os nomes do cadastro, usado pela fotografia, não filtrava a competição: na base real entravam 1.497 partidas
femininas (Liga F, Frauen-Bundesliga, Champions e Libertadores femininas). As jogadoras entravam na régua dos homens, e a de nome igual ao de um jogador
ficava no mercado."""
import pytest

from src.scout import engine as E
from tests.test_r34_fix_historico_scout import _sem_elo_guardado  # noqa: F401 — o Elo fica guardado na pasta do teste
from tests.test_r34_fix_partida_repetida import FM, base, match


def history(tmp_path, comp, names=("Zagueiro Do Cadastro",)):
    """Três jogos masculinos e três da outra competição, com os MESMOS nomes de clube e de atletas (as fontes usam o nome do clube nos dois times)."""
    days = ["2026-09-05", "2026-09-12", "2026-09-19"]
    men = [match(1 + i, "fotmob", *FM, day=d, rating=7.1) for i, d in enumerate(days)]
    other = [match(50 + i, "fotmob", *FM, day=d.replace("-09-", "-10-"), rating=9.5) for i, d in enumerate(days)]
    db = base(tmp_path, men + other)
    with db.connect() as conn:
        conn.execute("UPDATE matches SET competition_name = ? WHERE match_id >= 50", (comp,))
    return E.load_player_history(db, days=1825, player_names=names)


@pytest.mark.parametrize("comp", ["Liga F (Espanha)", "Frauen-Bundesliga", "Champions League Feminina", "Libertadores Feminina", "Brasileirão Sub-20", "Copa São Paulo Juniores"])
def test_so_jogo_masculino_e_profissional(tmp_path, comp):
    h = history(tmp_path, comp)
    assert len(h) == 22 and h["jogos"].eq(3).all() and h["minutos_12m"].eq(270).all() and h["rating_12m"].lt(8).all()


def test_quem_so_jogou_no_feminino_nao_entra(tmp_path):
    db = base(tmp_path, [match(1, "fotmob", *FM, day="2026-09-05", rating=7.1)])
    with db.connect() as conn:
        conn.execute("UPDATE matches SET competition_name = 'Liga F (Espanha)'")
    assert E.load_player_history(db, days=1825, player_names=("Zagueiro Do Cadastro",)).empty
