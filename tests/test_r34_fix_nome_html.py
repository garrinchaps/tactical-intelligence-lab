"""Rodada 34 — nome que uma fonte publica com código de página ("&#304;smail Esat Buğa") é o mesmo nome.

Sondagem na base real (execução 51806797579): o código virava palavra ("304 smail esat buga"), e a grafia certa do atleta não achava a dele."""

import pytest

from src.data_hub.search import norm as search_norm
from src.data_lake.ids import norm, player_core, team_core


@pytest.mark.parametrize("raw,clean", [("&#304;smail Esat Buğa", "İsmail Esat Buğa"), ("N&#39;Golo Kanté", "N'Golo Kanté"), ("Jos&eacute; Sá", "José Sá"),
                                       ("&#x141;ukasz Skorupski", "Łukasz Skorupski")])
def test_o_codigo_de_pagina_vira_a_letra(raw, clean):
    assert player_core(raw) == player_core(clean) and norm(raw) == norm(clean) and search_norm(raw) == search_norm(clean)


def test_o_e_comercial_do_clube():
    assert team_core("Brighton &amp; Hove Albion") == team_core("Brighton & Hove Albion")
    assert norm("Brighton & Hove Albion") == "brighton hove albion"                # sem código, nada muda
