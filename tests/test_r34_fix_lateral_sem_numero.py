"""Rodada 34 — "os dois laterais têm perfis diferentes (diferença ofensiva de 0 pontos)", com 0 dos 11 titulares medidos.

A frase saía na resposta sobre jogar com e sem a bola quando o Scout não tinha número de nenhum dos dois, e a leitura ainda escolhia qual deles ficava."""
import pytest

from src.analytics.phase_structures import possession_variants
from tests.test_r28n_tatica import D, XI


def lateral(d):
    v = next(x for x in possession_variants(XI, d) if x["id"] == "3241_lateral_fixo")
    return v["por_que"], v["papeis"][0]


@pytest.mark.parametrize("d", [{}, {"William": D["William"]}])
def test_sem_o_numero_dos_dois_nao_diz_quem_fica(d):
    why, role = lateral(d)
    assert "pontos" not in why and "não dá para dizer" in why and "um dos laterais" in role


def test_com_numeros_diz_a_diferenca_e_quando_e_pequena_diz_parecidos():
    why, role = lateral(D)
    assert "perfis diferentes" in why and role.startswith("Villalba")
    assert "perfis parecidos" in lateral({**D, "Villalba": D["William"]})[0]
