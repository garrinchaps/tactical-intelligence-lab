"""Rodada 34 — quantas ligações entre o cadastro e os jogos estão certas? A data de nascimento é escondida, a ligação é refeita sem ela e a data
confere depois (`validation.identity_check`). Sem data dos dois lados não há como conferir: a ligação conta à parte, nunca como certa."""

import pandas as pd
import pytest

from src.scout import engine as E
from src.validation import identity_check as IC
from tests.test_r34_fix_cadastro_e_jogos import person, registry

TM = [{"nome": "Ana Silva", "clube": "Ajax", "nascimento": "2000-01-01"},               # nome e clube de hoje, a data confere
      {"nome": "Caio Souza", "clube": "Porto", "nascimento": "1990-01-01"},             # só o nome, e a data diz que é outro
      {"nome": "Dino Reis", "clube": "Lyon", "nascimento": "1995-05-05"},               # sem data nos jogos: não dá para conferir
      {"nome": "Eva Nunes", "clube": "Lille", "nascimento": "1999-09-09"},              # outra grafia, clube anterior, a data confere
      {"nome": "Fora Daqui", "clube": "Lens", "nascimento": "1998-01-01"}]              # não aparece nos jogos
PEOPLE = [person("p1", "Ana Silva", "Ajax", born="2000-01-01"), person("p2", "Caio Souza", "Santos", born="2004-07-07"),
          person("p3", "Dino Reis", "Lyon"), person("p4", "Eva Maria Nunes", "Nice", past=["Lille"], also=["Eva Nunes"], born="1999-09-10")]


@pytest.fixture
def result():
    return IC.audit(registry(*TM), pd.DataFrame(PEOPLE))


def test_a_ligacao_as_cegas_e_conferida_pela_data(result):
    t = result["cegas"].set_index(["nome", "clube"])
    assert t.loc[(IC.MAIN, IC.NOW), ["ligacoes", "conferidas", "certas", "erradas"]].tolist() == [2, 1, 1, 0]       # Dino entra sem poder ser conferido
    assert t.loc[(IC.MAIN, IC.OTHER), ["ligacoes", "conferidas", "certas", "erradas"]].tolist() == [1, 1, 0, 1]
    assert t.loc[(IC.ALSO, IC.BEFORE), ["conferidas", "certas"]].tolist() == [1, 1]


def test_no_uso_normal_a_data_impede_a_ligacao_errada(result):
    assert result["ligadas"] == 3 and result["cadastro"] == 5 and result["sem_ligacao"] == 2
    t = result["uso"].set_index(["nome", "clube"])
    assert (IC.MAIN, IC.OTHER) not in t.index and t["confirmadas"].sum() == 2


def test_quem_joga_e_ficou_sem_cadastro_e_contado_pelos_minutos(result):
    assert result["jogos"] == 4 and result["jogos_sem_cadastro"] == 1                    # Caio, 900 minutos no ano
    assert result["com_900_sem_cadastro"] == 1 and result["com_900"] == 4


def test_o_texto_so_tem_contagens_e_os_errados_vao_para_o_artefato(result):
    text = IC.to_md(result)
    assert "1 de 3" in text and not any(n in text for n in ("Caio", "Ana", "Eva"))
    assert any("Caio Souza" in x for x in IC.wrong(result)) and "1990" not in "\n".join(IC.wrong(result))


def test_a_medida_nao_muda_o_que_recebeu():
    p, h = registry(*TM), pd.DataFrame(PEOPLE)
    a, b = p.copy(), h.copy()
    IC.audit(p, h)
    pd.testing.assert_frame_equal(p, a)
    pd.testing.assert_frame_equal(h, b)


def test_a_captura_pega_a_entrada_real_da_ligacao(monkeypatch):
    monkeypatch.setattr(E, "match_market_to_history", E.match_market_to_history)
    got = IC.capture(lambda: E.match_market_to_history(registry(*TM), pd.DataFrame(PEOPLE)))
    assert len(got[0]) == 5 and len(got[1]) == 4
