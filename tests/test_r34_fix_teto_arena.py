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


# Execução 51783897531: ainda 1 e 9 saídas por preço dentro da arena. Quem não caberia nem de graça não sai por preço.
def test_quem_nao_caberia_nem_de_graca_nao_sai_por_preco():
    from src.recruitment import opportunities as OP

    c = {"qualidade": 66.0, "idade": 25.0, "potencial": 68.0, "valor_mercado_eur": 1e6, "dimensoes_melhores": ["a", "b"]}
    target, rest = {"minimo_titular": 72.0, "minimo_reserva": 68.0}, dict(young_best=None, cap=2e6, cheap=3e6)
    call = lambda f, d, restricted, *a: f(dict(d), False, target, 60.0, rest["young_best"], rest["cap"], rest["cheap"], restricted, *a)
    assert call(OP._band, c, True) is None and call(OP._band, {**c, "valor_mercado_eur": 0.0}, True) is None        # nem de graça
    assert call(OP._band, c, False) == "pronto"                                  # o clube sem restrição o veria como "perfil diferente"
    assert call(OP._no_band, c, True, 7)[0] == "nivel"
    dear = {**c, "qualidade": 70.0, "valor_mercado_eur": 9e6}                    # útil e caro: aí sim é o preço
    assert call(OP._no_band, dear, True, 7)[0] == "preco"


def test_o_motivo_preco_sempre_quer_dizer_que_de_graca_caberia():
    import numpy as np

    from src.recruitment import opportunities as OP

    rng, seen = np.random.default_rng(5), 0
    for _ in range(4000):
        c = {"qualidade": float(rng.integers(50, 90)), "idade": float(rng.integers(16, 38)), "potencial": float(rng.integers(55, 95)),
             "valor_mercado_eur": float(rng.choice([2e5, 1e6, 2.5e6, 6e6, 3e7])), "dimensoes_melhores": ["x"] * int(rng.integers(0, 4))}
        target = {"minimo_titular": float(rng.integers(60, 85)), "minimo_reserva": float(rng.integers(55, 80))}
        a = (False, target, float(rng.integers(55, 85)), None)
        cap, restricted = float(rng.choice([1.5e6, 3e6, 2e7])), bool(rng.integers(0, 2))
        if OP._band(dict(c), *a, cap, 3e6, restricted) is None and OP._no_band(dict(c), *a, cap, 3e6, restricted, 0)[0] == "preco":
            seen += 1
            assert OP._band({**c, "valor_mercado_eur": 0.0}, *a, None, 3e6, restricted), (c, target, a, cap, restricted)
    assert seen > 50
