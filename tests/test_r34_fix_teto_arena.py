"""Rodada 34 — na arena justa ninguém sai por preço, qualquer que seja a situação financeira do clube.

Execução 51714312329 na base real: 42 e 92 jogadores saíram do Raio-X por preço DENTRO da arena, só nas buscas de clube com finanças
restritas. A faixa "jovem" do Raio-X vai até 60% do teto do clube; com o teto apertado isso fica abaixo do preço "barato", e a conta
do preço comum usava o "barato". Era vazamento da minha medição, não diferença entre os motores."""

import pytest

from src.validation import engine_compare as EC
from tests.test_r34_comparacao_motores import FIN, cell, market

FINANCE = {"normal": FIN, "forte": {**FIN, "nivel": "forte", "teto_eur": 15e6}, "restrita": {**FIN, "nivel": "restrita", "teto_eur": 2.4e6},
           "restrita sem compra típica": {**FIN, "nivel": "restrita", "teto_eur": 2.4e6, "tipica_eur": None},
           "restrita sem teto": {**FIN, "nivel": "restrita", "teto_eur": None}, "sem teto": {**FIN, "teto_eur": None}}


@pytest.mark.parametrize("name", list(FINANCE))
def test_ninguem_sai_por_preco_na_arena(name):
    seen = 0
    for seed in (3, 4):
        u = market(seed=seed)
        for papel in ("CB", "CM"):
            c = cell(u, papel, financas=FINANCE[name])
            for _, (lo, hi, engines) in EC.COHORTS.items():
                d, _ = EC.arena(u, c, lo, hi)
                runs = EC.run_all(d, c, engines)
                seen += len(d)
                assert all(r.erro is None for r in runs.values()) and EC.leaks(runs) == {}, (name, papel, seed, EC.leaks(runs))
    assert seen > 20                                               # a arena não ficou vazia para "passar"


def test_o_teto_do_raio_x_restrito_e_o_menor_dos_dois():
    u = market()
    cap = lambda **f: EC.price_cap(cell(u, "CB", financas={**FIN, "nivel": "restrita", **f}))["A"]
    assert cap(teto_eur=2.4e6) == .6 * 2.4e6                       # 60% do teto (1,44 mi) < barato
    assert cap(teto_eur=9e6) == max(EC_cheap(), .25 * FIN["tipica_eur"])
    assert cap(teto_eur=None) == max(EC_cheap(), .25 * FIN["tipica_eur"])


def EC_cheap():
    from src.recruitment import opportunities as OP

    return OP.CHEAP_EUR
