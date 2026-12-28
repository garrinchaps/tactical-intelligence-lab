"""Rodada 34 — quem mudou de clube e aparece nos jogos com o nome mais longo continua UMA pessoa só.

Regressão minha de 5202af3, pequena: uma grafia dos jogos que não é a principal passou a valer só com o clube conferindo. (Este texto dizia que ela
explicava as 568 linhas repetidas e as 659 notas perdidas da execução 51809537868. Estava errado: as medições por commit mostraram que elas nasceram
em 91a42d9 — ver `test_r34_fix_transferencia_nao_e_homonimo.py`.) O cadastro diz "Sverre Nypan, Manchester
City"; os jogos do ano, "Sverre Halseth Nypan" (FotMob) e "Sverre Nypan" (ESPN), por outro clube: ninguém conferia, e ele ficava em duas linhas, uma
com valor e sem minutos, outra com minutos e sem valor.

A regra: a grafia que uma fonte publica PARA AQUELE ATLETA é o nome dele. Vale como nome exato quando não é uma palavra só, existe uma vez no cadastro
e é de uma pessoa só nos jogos, sem conflito de nascimento, posição ou país. Fora disso continua precisando do clube."""

import pytest

from src.scout import engine as E
from tests.test_r34_fix_cadastro_e_jogos import match, person

NYPAN = {"nome": "Sverre Nypan", "clube": "Manchester City", "nascimento": "2006-12-19", "nacionalidade": "Norway"}


def who(core="fm1", name="Sverre Halseth Nypan", club="Middlesbrough", also=("Sverre Nypan",), **k):
    return person(core, name, club, also=list(also), **k)


@pytest.mark.parametrize("extra", [{}, {"born": "2006-12-19"}, {"nacionalidade_fm": "Norway"}])
def test_quem_mudou_de_clube_e_achado_pela_grafia_que_uma_fonte_publica(extra):
    assert match([NYPAN], [who(**extra)]) == ["fm1"]


@pytest.mark.parametrize("conflict", [{"born": "1994-02-01"}, {"posicao_fm": "GK", "posicao_observada": "GK"}, {"nacionalidade_fm": "Brazil"}])
def test_nascimento_posicao_ou_pais_diferente_continua_sendo_outra_pessoa(conflict):
    assert match([NYPAN], [who(**conflict)]) == [None]


def test_nome_de_uma_palavra_so_precisa_do_clube():
    """O "Lima" de 1983 não fica com os jogos do Ivan Lima só porque uma fonte também o chama assim."""
    lima = {"nome": "Lima", "clube": "SL Benfica"}
    assert match([lima], [person("fm2", "Ivan Lima", "Piast Gliwice", also=["Lima"])]) == [None]
    assert match([{**lima, "clube": "Piast Gliwice"}], [person("fm2", "Ivan Lima", "Piast Gliwice", also=["Lima"])]) == ["fm2"]


def test_a_mesma_grafia_em_duas_pessoas_dos_jogos_precisa_do_clube():
    two = [who("fm3"), who("fm4", "Sverre Aas Nypan", "Rosenborg")]
    assert match([NYPAN], two) == [None]
    assert match([{**NYPAN, "clube": "Rosenborg"}], two) == ["fm4"]


def test_o_nome_repetido_no_cadastro_precisa_do_clube():
    assert match([NYPAN, {**NYPAN, "clube": "Brann", "nascimento": "1999-01-01"}], [who()]) == [None, None]


def test_o_nome_principal_de_outro_atleta_vem_antes_da_segunda_grafia():
    """Há um "Sverre Nypan" de verdade nos jogos e outro que uma fonte também chama assim: sem o clube, não se escolhe a segunda grafia."""
    assert match([NYPAN], [person("fm5", "Sverre Nypan", "Brann"), who("fm6")]) == ["fm5"]
    assert match([{**NYPAN, "clube": "Middlesbrough"}], [person("fm5", "Sverre Nypan", "Brann"), who("fm6")]) == ["fm6"]


def test_as_duas_linhas_do_cadastro_disputam_a_mesma_pessoa_e_fica_o_nome_principal():
    rows = [NYPAN, {**NYPAN, "nome": "Sverre Halseth Nypan", "clube": "Molde"}]
    assert match(rows, [who()]) == [None, "fm1"] and match(rows[::-1], [who()]) == ["fm1", None]


def test_o_nascimento_igual_confirma_a_segunda_grafia_mesmo_com_homonimo():
    """O nascimento do elenco da FotMob é prova: vale para o nome de uma palavra, para o repetido e contra um homônimo sem prova nenhuma."""
    born = who("fm6", born="2006-12-19")
    assert match([NYPAN], [person("fm5", "Sverre Nypan", "Brann"), born]) == ["fm6"]
    assert match([NYPAN], [person("fm5", "Sverre Nypan", "Brann", born="1990-05-05"), born]) == ["fm6"]
    assert match([NYPAN], [person("fm5", "Sverre Nypan", "Brann", born="1990-05-05"), who("fm6")]) == [None]      # dois donos do nome e nenhuma prova
    assert match([{**NYPAN, "nome": "Nypan"}], [who("fm6", also=["Nypan"], born="2006-12-19")]) == ["fm6"]


def test_nome_comum_com_muitos_parecidos_ainda_e_achado_no_proprio_clube():
    """José Rodríguez (Necaxa): a busca pelas palavras do nome desistia com mais de 40 parecidos, e passou a olhar todas as grafias. O clube é
    exigido de qualquer jeito, então quem não é do clube não conta para o limite."""
    many = [person(f"x{i}", f"José Rodríguez {'abcdefghij'[i // 10]}{'abcdefghij'[i % 10]}lo", f"Clube {i}") for i in range(60)]
    him = person("fm7", "José Antonio Rodríguez", "Necaxa")
    row = {"nome": "José Rodríguez", "clube": "Club Necaxa"}
    assert match([row], [*many, him]) == ["fm7"]
    assert match([row], [*many, him, person("fm8", "José Luis Rodríguez", "Necaxa")]) == [None]                     # dois no mesmo clube: não se escolhe
    assert match([{**row, "clube": "Santos"}], [*many, him]) == [None]
