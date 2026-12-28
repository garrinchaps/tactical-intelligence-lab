"""Rodada 34 — a seleção de base e a principal acham o atleta por qualquer das grafias dele.

Na base real (execução 51789416163, f97c15d) "Arnaud Kalimuendo-Muinga" aparecia no mercado sem minutos e com nota estimada: os jogos de clube
tinham ido, certo, para "Arnaud Kalimuendo" (o nome do cadastro), mas os de base procuravam só um nome, não o achavam e criavam outra pessoa."""

import pandas as pd

from src.scout import engine as E


def market(*rows):
    base = {"fotmob_id": None, "apelidos_core": None, "clube": "Nottingham Forest", "nacionalidade": "France", "idade": 23.0, "qualidade": 74.0}
    return pd.DataFrame([{**base, **r, "_core": r["nome"].lower()} for r in rows])


def caps(core, fid=None, games=6, **kw):
    return {"core": core, "player_name": core.title(), "fotmob_id": fid, "selecao_base_jogos": games, "idade_max_base": 24.0, "selecao_base_comp": "Euro Sub-21",
            "selecao_base_nota": 7.2, "selecao_base_pct": 80.0, "selecao": "France U21", "sub17": False, "clube_base": "Nottingham Forest", **kw}


KALI = {"nome": "Arnaud Kalimuendo", "fotmob_id": 1051387, "apelidos_core": "arnaud kalimuendo muinga"}


def test_o_mesmo_id_da_fotmob_e_a_mesma_pessoa():
    u, c = market({**KALI, "apelidos_core": None}), pd.DataFrame([caps("arnaud kalimuendo muinga", 1051387)])
    assert E.youth_only_players(u, c).empty
    assert E.merge_youth(u, c)["selecao_base_jogos"].tolist() == [6]


def test_sem_id_vale_a_outra_grafia_dos_jogos():
    u, c = market({**KALI, "fotmob_id": None}), pd.DataFrame([caps("arnaud kalimuendo muinga")])
    assert E.youth_only_players(u, c).empty
    assert E.merge_youth(u, c)["selecao_base_jogos"].tolist() == [6]


def test_a_selecao_principal_tambem():
    u = market({**KALI, "fotmob_id": None})
    c = pd.DataFrame([{"core": "arnaud kalimuendo muinga", "fotmob_id": None, "selecao_principal_jogos": 3, "selecao_principal_min": 200.0,
                       "selecao_principal": "France", "selecao_principal_pais": E_team("France"), "selecao_principal_ultimo": "2026-10-10"}])
    assert E.merge_senior(u, c)["selecao_principal_jogos"].tolist() == [3]


def E_team(name):
    from src.squad.planner import national_team_key

    return national_team_key(name)


def test_duas_grafias_na_base_ficam_com_a_de_mais_jogos():
    u = market(KALI)
    c = pd.DataFrame([caps("arnaud kalimuendo muinga", 1051387, games=6), caps("arnaud kalimuendo", games=2)])
    assert E.youth_only_players(u, c).empty
    assert E.merge_youth(u, c)["selecao_base_jogos"].tolist() == [6]


def test_grafia_de_duas_pessoas_nao_decide_nada():
    u = market({"nome": "Pedro Rocha", "apelidos_core": "pedro"}, {"nome": "Pedro Lima", "apelidos_core": "pedro", "clube": "Wolverhampton"})
    c = pd.DataFrame([caps("pedro", clube_base="Flamengo")])
    assert E.merge_youth(u, c)["selecao_base_jogos"].isna().all()
    assert E.youth_only_players(u, c)["_core"].tolist() == ["pedro"]


def test_quem_ja_esta_no_mercado_com_aquele_nome_continua_com_ele():
    """O nome igual manda: o id de um homônimo (a contagem de base é por nome) não desvia a linha."""
    u = market({"nome": "Joao Pedro", "fotmob_id": None}, {"nome": "Joao Pedro Silva", "fotmob_id": 7})
    c = pd.DataFrame([caps("joao pedro", 7)])
    assert E.merge_youth(u, c)["selecao_base_jogos"].fillna(0).tolist() == [6, 0]


def test_quem_so_tem_base_continua_entrando():
    u, c = market(KALI), pd.DataFrame([caps("jovem desconhecido", 55)])
    assert E.youth_only_players(u, c)["_core"].tolist() == ["jovem desconhecido"]
