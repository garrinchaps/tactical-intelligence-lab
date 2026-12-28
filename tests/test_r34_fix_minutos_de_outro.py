"""Rodada 34 — os jogos de um atleta são de UMA pessoa.

`fill_homonyms_from_club` completa o homônimo sem histórico com os jogos do próprio clube, pelo nome. Quando esses jogos já eram de outra
linha, os dois ficavam com eles: na base real (sondagem 51839232827) 30 linhas, entre elas o Pepe de 43 anos com os 3.509 minutos do Pepê
do Porto e o Maga de 1999 com os do Maga de 2002. O defeito já estava na `main`."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.scout import engine as E
from tests.test_r34_fix_historico_scout import FM, both, match, scout
from tests.test_r34_fix_partida_repetida import base, squad

NAME = squad("Alkmaar")[3]


@pytest.fixture(autouse=True)
def _pasta(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "database").symlink_to(Path(__file__).resolve().parents[1] / "database")


def minutes(tmp_path, *rows, matches=None):
    """`rows`: (clube, minutos já conhecidos, clubes do histórico). Devolve os minutos de cada linha depois da etapa."""
    u = pd.DataFrame([{"nome": NAME, "_core": E.player_core(NAME), "clube": c, "minutos_12m": m, "minutos": m, "times_hist": h,
                       "historico_ambiguo": not m > 0} for c, m, h in rows])
    out = E.fill_homonyms_from_club(base(tmp_path, matches or both(FM)), u)
    return [None if pd.isna(v) else v for v in out["minutos_12m"]]


def test_o_homonimo_do_mesmo_clube_nao_recebe_os_jogos_de_quem_ja_os_tem(tmp_path):
    assert minutes(tmp_path, ("AZ", 270.0, "az"), ("AZ", np.nan, "")) == [270, None]


def test_quem_saiu_do_clube_leva_os_seus_jogos(tmp_path):
    """O dono trocou de clube: os jogos pelo antigo continuam dele, não de um homônimo que o cadastro põe lá."""
    assert minutes(tmp_path, ("Outro Clube", 500.0, "az|outro clube"), ("AZ", np.nan, "")) == [500, None]


def test_dois_sem_prova_no_mesmo_clube_ficam_os_dois_sem_os_jogos(tmp_path):
    assert minutes(tmp_path, ("AZ", np.nan, ""), ("AZ", np.nan, "")) == [None, None]


def test_o_homonimo_de_outro_clube_continua_recebendo_os_seus(tmp_path):
    """Também quando o núcleo do nome dos dois clubes é o mesmo ("Barcelona" × "Barcelona SC")."""
    spain = match(1, "fotmob", "Barcelona", "Getafe", comp="LaLiga", rating=7.5)
    ecu = match(11, "fotmob", "Barcelona SC", "Emelec", comp="LigaPro", rating=6.0, minutes=30, score=(0, 0), ax=squad("Emelec"))
    ecu["xi"] = ([NAME, *squad("Guayas")[1:]], ecu["xi"][1])
    assert minutes(tmp_path, ("Barcelona", 90.0, "barcelona"), ("Barcelona SC", np.nan, ""), matches=[spain, ecu]) == [90, 30]


def test_do_cadastro_ao_mercado_so_um_dos_dois_fica_com_os_jogos(tmp_path):
    """O caso Maga: dois homônimos no mesmo clube; o nascimento da FotMob diz de quem são os jogos."""
    h = scout(tmp_path, both(FM))
    h.loc[h["core_nome"].eq(E.player_core(NAME)), "nascimento_fm"] = "2002-11-16"
    p = pd.DataFrame([{"nome": NAME, "clube": "AZ", "nascimento": b, "posicao": "Defender", "funcao": "Right-Back", "nacionalidade": "Portugal",
                       "transfermarkt_id": i, "ultima_temporada": 2025} for b, i in (("1999-04-19", "527881"), ("2002-11-16", "729140"))])
    from src.data_hub.db import DataHubDB

    u = E.fill_homonyms_from_club(DataHubDB(db_path=tmp_path / "t.db", schema_path="database/schema.sql"), E.build_market_universe(p, h, None))
    got = u[u["_core"].eq(E.player_core(NAME))].set_index("transfermarkt_id")["minutos_12m"]
    assert got["729140"] == 270 and not got["527881"] > 0
