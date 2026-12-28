"""Rodada 34 — trocado o clube pelo do último jogo, a liga, o país e o valor do elenco também são do clube novo.

Sondagem na base real (execução 51806797579): o cadastro ainda põe Ádám Nagy no Bologna; os jogos dizem Ferencváros e o clube é trocado, mas
`attach_club_metadata` procurava primeiro pelo CÓDIGO do clube do cadastro. Ele ficava no Ferencváros com a "Serie A" e o país do Bologna."""

import pandas as pd
import pytest

from src.scout import engine as E
from src.scout.snapshot import attach_club_metadata

CLUBS = pd.DataFrame([
    {"transfermarkt_id": "1025", "nome": "Bologna Football Club 1909", "liga": "serie-a", "pais": "Italy", "valor_total_eur": 2e8},
    {"transfermarkt_id": "609", "nome": "Cruzeiro Esporte Clube", "liga": "campeonato-brasileiro-serie-a", "pais": "Brazil", "valor_total_eur": 1.5e8},
    {"transfermarkt_id": "506", "nome": "Ferencvárosi TC", "liga": "nemzeti-bajnoksag", "pais": "Hungary", "valor_total_eur": 5e7}])


def row(**k):
    return pd.DataFrame([{"nome": "Ádám Nagy", "clube": "Ferencvárosi TC", "clube_tm": "Bologna Football Club 1909", "clube_id": "1025", "clube_observado": True, **k}])


def test_o_clube_dos_jogos_traz_a_liga_dele():
    got = attach_club_metadata(row(), CLUBS).iloc[0]
    assert (got["clube_liga"], got["clube_pais"], got["clube_valor_total_eur"]) == ("nemzeti-bajnoksag", "Hungary", 5e7)


def test_clube_novo_fora_do_cadastro_fica_sem_liga_e_nao_com_a_do_antigo():
    got = attach_club_metadata(row(clube="Ararat-Armenia"), CLUBS).iloc[0]
    assert pd.isna(got["clube_liga"]) and pd.isna(got["clube_pais"]) and pd.isna(got["clube_valor_total_eur"])


@pytest.mark.parametrize("k", [{"clube": "Cruzeiro", "clube_tm": "Cruzeiro Esporte Clube"},                          # o mesmo clube, nome curto
                               {"clube": "Cruzeiro Esporte Clube", "clube_tm": None, "clube_observado": False},        # sem jogo recente: vale o cadastro
                               {"clube": "Cruzeiro Esporte Clube", "clube_tm": None, "clube_observado": None}])
def test_o_mesmo_clube_continua_pelo_codigo(k):
    got = attach_club_metadata(row(clube_id="609", **k), CLUBS).iloc[0]
    assert got["clube_liga"] == "campeonato-brasileiro-serie-a" and got["clube_pais"] == "Brazil"


def test_na_montagem_do_mercado_a_liga_acompanha_o_clube(tmp_path):
    today = pd.Timestamp.today().normalize()
    h = pd.DataFrame([{"core": "adam nagy", "core_nome": "adam nagy", "nome_observado": "Ádám Nagy", "ultimo_time": "Ferencvárosi TC", "times_hist": "bologna|ferencvarosi tc",
                       "ultimo_jogo": (today - pd.Timedelta(days=20)).strftime("%Y-%m-%d"), "minutos": 900, "minutos_12m": 900, "jogos": 10, "jogos_12m": 10,
                       "posicao_observada": "CM", "pid": "fm1", "historico_temporadas": [], "ultimos_jogos": []}])
    tm = pd.DataFrame([{"nome": "Ádám Nagy", "clube": "Bologna Football Club 1909", "clube_id": "1025", "posicao": "Midfield", "funcao": "Central Midfield",
                        "nascimento": "1995-06-17", "nacionalidade": "Hungary", "transfermarkt_id": "9", "valor_mercado_eur": 5e5, "ultima_temporada": 2025}])
    u = attach_club_metadata(E.build_market_universe(tm, h), CLUBS)
    assert u["clube"].tolist() == ["Ferencvárosi TC"] and u["clube_liga"].tolist() == ["nemzeti-bajnoksag"]
