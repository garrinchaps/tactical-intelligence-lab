"""Rodada 34 — o Scout da Lazio não achava o cadastro da Lazio.

O comprador é procurado pelo nome dos jogos ("Lazio", "PSV", "Rennes") numa tabela que só tem o nome oficial. Sem o cadastro ele ficava sem país, liga e
compras anteriores: verba desconhecida e adaptação sem dado para todo candidato. O nome aprendido com os inscritos (`played_club_names`) fica na tabela
de clubes da fotografia, em `nome_jogos`."""
import pandas as pd
import pytest

from src.scout import engine as E, snapshot as S
from tests.test_r34_fix_nome_oficial_do_clube import lazio
from tests.test_r34_fix_transferencia_nao_e_homonimo import CLUBS, cadastro, jogos


def market():
    p, h = lazio()
    return E.build_market_universe(pd.DataFrame(p + [cadastro("Quem Saiu", "398"), cadastro("Da Casa", "167")]),
                                   pd.DataFrame(h + [jogos("Quem Saiu", "Augsburg"), jogos("Da Casa", "Augsburg")]))


def test_o_comprador_e_achado_pelo_nome_dos_jogos():
    assert E.market_club(CLUBS, "Lazio") is None                                          # o defeito: só o nome oficial
    clubs = S.with_played_names(CLUBS, market())
    hit = E.market_club(clubs, "Lazio")
    assert hit["transfermarkt_id"] == "398" and (hit["pais"], hit["liga"]) == ("Italy", "Serie A")
    assert E.market_club(clubs, "Società Sportiva Lazio S.p.A.")["transfermarkt_id"] == "398" and E.market_club(clubs, "FC Augsburg")["transfermarkt_id"] == "167"
    assert list(clubs["nome"]) == list(CLUBS["nome"]) and E.market_club(clubs, "Clube Que Não Existe") is None


def test_nome_aprendido_vale_mais_que_outro_clube_com_o_mesmo_nome_curto():
    """Nos jogos, "Independiente" é o de Avellaneda; o cadastro também tem um clube pequeno chamado só "Independiente"."""
    clubs = pd.DataFrame([dict(transfermarkt_id="1", nome="Independiente", nome_jogos=None), dict(transfermarkt_id="2", nome="Club Atlético Independiente de Avellaneda",
                                                                                                    nome_jogos="Independiente")])
    assert E.market_club(clubs, "Independiente")["transfermarkt_id"] == "2"


@pytest.mark.parametrize("u", [pd.DataFrame(), pd.DataFrame({"nome": ["X"]})])
def test_sem_mercado_a_tabela_de_clubes_nao_muda(u):
    pd.testing.assert_frame_equal(S.with_played_names(CLUBS, u), CLUBS)
