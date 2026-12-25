"""Rodada 34 — a liga do CLUBE do atleta nunca é a do clube anterior dele.

Quando o clube só tem jogos de copa na base, o preenchimento usava a competição principal do ATLETA (a de mais minutos nos últimos 400 dias), mesmo
jogada pelo clube de onde ele saiu. Sem a liga do clube, é lacuna.

Correção de registro: este arquivo e o commit 84bec98 atribuíam a este defeito a "Serie A" de Ádám Nagy no Ferencváros (execução 51801964341). A
sondagem 51806797579 mostrou que a dele vinha do CADASTRO do clube anterior: está em `test_r34_fix_liga_do_cadastro.py`. O nome dele fica aqui só como
exemplo montado."""

import json

import numpy as np
import pandas as pd
import pytest

from src.scout import engine as E


def games(*rows):
    return json.dumps([{"match_date": d, "team_name": t, "competition_name": c} for d, t, c in rows])


OLD = [(f"2026-0{m}-10", "Pisa", "Serie A") for m in range(1, 6)]
CUP = [("2026-09-17", "Ferencvárosi TC", "UEFA Europa League"), ("2026-10-01", "Ferencvárosi TC", "UEFA Europa League")]


def market(**k):
    base = {"nome": "Ádám Nagy", "_core": "adam nagy", "clube": "Ferencvárosi TC", "clube_pais": "Hungary", "clube_liga": None, "clube_observado": True,
            "ultima_competicao": "UEFA Europa League", "ultimos_jogos": games(*CUP, *OLD), "qualidade": 60.0, "papel": "CM"}
    return pd.DataFrame([{**base, **k}])


def evals(team="Pisa", comp="Serie A", core="adam nagy"):
    return pd.DataFrame([{"core": core, "player_name": "x", "team_name": team, "comp": comp, "season": "2025-26", "minutes": 1900.0, "nivel_competicao": .9,
                          "desempenho_90": 60.0, "geral_entre_ligas": 62.0, "funcao": "CM"}])


def league(u, e):
    out = E.fix_club_leagues(E.canonical_clubs(E.merge_rankings(u, e)))
    return str(out["clube_liga"].iloc[0] or ""), out


@pytest.mark.parametrize("observed", [True, False])
@pytest.mark.parametrize("last", ["UEFA Europa League", ""])
def test_a_liga_do_clube_de_onde_ele_saiu_nao_vira_a_do_clube_de_hoje(observed, last):
    got, out = league(market(clube_observado=observed, ultima_competicao=last), evals())
    assert got == ""
    assert out["competicao_principal"].item() == "Serie A" and out["nota_rankings"].item() == 62.0        # a avaliação continua, com a competição dela


@pytest.mark.parametrize("team,club", [("Pisa", "Pisa"), ("Real Betis", "Real Betis Balompié"), ("Zenit", "Zenit St. Petersburg")])
def test_a_competicao_principal_pelo_proprio_clube_continua_valendo(team, club):
    assert league(market(clube=club, ultimos_jogos=None), evals(team=team))[0] == "Serie A"


def test_quem_nao_tem_copa_nem_liga_na_base_fica_sem_liga_e_nao_com_a_anterior():
    u = pd.concat([market(), market(nome="Outro", _core="outro atleta", clube="Pisa", ultimos_jogos=games(*OLD), ultima_competicao="Serie A")], ignore_index=True)
    out = E.fix_club_leagues(E.canonical_clubs(E.merge_rankings(u, evals())))
    assert [str(x or "") for x in out["clube_liga"]] == ["", "Serie A"]


def test_fotografia_antiga_sem_o_clube_da_competicao_principal_segue_como_estava():
    u = market(clube_liga="UEFA Europa League", competicao_principal="Serie A", ultimos_jogos=None)
    assert E.fix_club_leagues(u)["clube_liga"].item() == "Serie A"
    assert np.isnan(E.merge_rankings(market(), None)["nota_rankings"].item())


# ------------------------------------------------------------------ a mesma regra para a competição do último jogo
def test_a_competicao_do_ultimo_jogo_pelo_clube_anterior_tambem_nao_vale():
    """Transferido que ainda não jogou pelo clube novo: o último jogo é do clube antigo."""
    got, _ = league(market(clube_observado=False, ultimo_time="Pisa", ultima_competicao="Serie A", ultimos_jogos=games(*OLD)), None)
    assert got == ""


def test_a_liga_do_cadastro_nao_e_trocada_pela_do_clube_anterior():
    got, _ = league(market(clube="Sporting", clube_pais="Portugal", clube_liga="Liga Portugal", clube_observado=False, ultimo_time="Pisa",
                           ultima_competicao="Serie A", ultimos_jogos=games(*OLD)), None)
    assert got == "Liga Portugal"


def test_o_homonimo_de_outro_pais_continua_com_a_liga_dos_proprios_jogos():
    """Rodada 27: Mauro Coronel, do Nacional do Paraguai, aparecia na Liga Portugal (a do CD Nacional)."""
    py = [(f"2026-0{m}-10", "Nacional", "Paraguai — Primera División") for m in range(1, 6)]
    got, _ = league(market(clube="Nacional", clube_pais="", clube_liga="Liga Portugal", ultimo_time="Nacional", ultima_competicao="Paraguai — Primera División",
                           ultimos_jogos=games(*py)), None)
    assert "Paraguai" in got
