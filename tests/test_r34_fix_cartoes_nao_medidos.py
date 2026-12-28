"""Rodada 34 — cartão que a fonte não publica por jogador não é "nenhum cartão".

A FotMob não escreve cartões na ficha do atleta; a ESPN escreve. Quem só tem jogos da FotMob ficava com 0 cartões por 90, o melhor percentil de disciplina do goleiro
(30% da parte de segurança, que entra na nota dele) e de segurança do jogador de linha."""
import numpy as np
import pandas as pd

from src.scout import rating_engine as RE


def keepers(cards, reds=None):
    n = len(cards)
    return pd.DataFrame({"papel": "GK", "minutos_12m": 2700., "nivel_competicao_principal": .62, "saves_p90": 3., "errors_p90": .1, "yellow_cards_p90": cards,
                         "red_cards_p90": reds if reds is not None else [np.nan if pd.isna(c) else 0. for c in cards]}, index=range(n))


def test_sem_medicao_nao_vira_zero_cartoes():
    d = RE.derived(keepers([np.nan, 0., .2], [np.nan, np.nan, .1]))["_cards_p90"]
    assert pd.isna(d[0]) and d[1] == 0 and d[2] == .4


def test_goleiro_sem_cartao_medido_nao_ganha_do_que_levou():
    cards = [.05 * i for i in range(12)] + [np.nan] * 12
    a = RE.attributes(keepers(cards))["GKE"]
    assert a[0] > a[11]                                                                      # entre os medidos, menos cartões é melhor
    assert a[12:].nunique() == 1 and a[11] < a[12] < a[0]                                    # sem medição: nem prêmio nem castigo


def test_nenhum_cartao_medido_nao_conta():
    a, b = keepers([np.nan] * 12), keepers([np.nan] * 12).drop(columns=["yellow_cards_p90", "red_cards_p90"])
    assert RE.attributes(a)["GKE"].equals(RE.attributes(b)["GKE"])
