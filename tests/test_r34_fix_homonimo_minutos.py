"""Rodada 34 — homônimos recebem minutos, jogos e nota pelos jogos do PRÓPRIO clube, cada partida uma vez.

`fill_homonyms_from_club` somava no SQL tudo o que tivesse o nome e o clube: a mesma partida publicada pela ESPN e pela FotMob contava em
dobro (90 minutos viravam 180), e quem tinha o clube escrito de outro jeito no cadastro ficava só com os jogos de uma das fontes."""

import numpy as np
import pandas as pd
import pytest

from src.scout import engine as E
from tests.test_r34_fix_historico_scout import ES, FM, both, match
from tests.test_r34_fix_partida_repetida import base, squad


def fill(tmp_path, matches, club, name=None):
    name = name or squad("Alkmaar")[3]
    u = pd.DataFrame({"nome": [name, name], "_core": [E.player_core(name)] * 2, "clube": [club, "Outro Clube"], "clube_tm": [None, None],
                      "minutos_12m": [np.nan] * 2, "minutos": [np.nan] * 2, "historico_ambiguo": [True] * 2})
    return E.fill_homonyms_from_club(base(tmp_path, matches), u).iloc[0]


@pytest.fixture(autouse=True)
def _pasta(tmp_path, monkeypatch):
    from pathlib import Path

    monkeypatch.chdir(tmp_path)
    (tmp_path / "database").symlink_to(Path(__file__).resolve().parents[1] / "database")


@pytest.mark.parametrize("names, club", [(FM, "AZ"), (ES, "AZ"), (ES, "AZ Alkmaar")], ids=["mesmo nome", "o da FotMob", "o da ESPN"])
def test_cada_partida_conta_uma_vez_com_qualquer_grafia_do_clube(tmp_path, names, club):
    """3 jogos nas duas fontes e 1 só na ESPN: 4 jogos e 360 minutos, com a nota da FotMob nos 3."""
    r = fill(tmp_path, [*both(names), match(9, "espn", *names, day="2026-12-20", season="2026", rich=True, score=(0, 0))], club)
    assert (r["minutos_12m"], r["jogos_12m"], r["rating_12m"]) == (360, 4, 7.1) and r["minutos"] == 360


def test_a_nota_pesa_os_minutos_de_cada_jogo(tmp_path):
    """Antes a média era por grafia do nome, sem peso: 90 minutos com 8,0 e 10 com 6,0 davam 7,0 quando a fonte escrevia o nome de dois jeitos."""
    name, other = "Damiao Alkmaar", "Damião Alkmaar"
    long, short = match(1, "fotmob", *FM, rating=8.0), match(3, "fotmob", *FM, day="2026-09-12", rating=6.0, minutes=10)
    short["xi"] = ([other if n == name else n for n in short["xi"][0]], short["xi"][1])
    r = fill(tmp_path, [long, short], "AZ", name)
    assert (r["minutos_12m"], r["jogos_12m"], r["rating_12m"]) == (100, 2, 7.8)


@pytest.mark.parametrize("espn_name, minutes", [("Barcelona SC", [90, 30]), ("Barcelona", [None, None])], ids=["nomes diferentes", "mesmo nome"])
def test_dois_clubes_nunca_somam(tmp_path, espn_name, minutes):
    """"Barcelona" (Espanha) e "Barcelona SC" (Equador): cada homônimo fica com os seus. Se uma fonte chama os dois de "Barcelona", não
    dá para dizer de quem é o jogo: lacuna, nunca a soma."""
    spain = [match(1, "fotmob", "Barcelona", "Getafe", comp="LaLiga", rating=7.5), match(2, "espn", "Barcelona", "Getafe", comp="LaLiga", rich=True)]
    ecu = [match(11, "fotmob", "Barcelona SC", "Emelec", comp="LigaPro", rating=6.0, minutes=30, score=(0, 0), ax=squad("Emelec")),
           match(12, "espn", espn_name, "Emelec", comp="LigaPro", rich=True, minutes=30, score=(0, 0), ax=squad("Emelec"))]
    for m in ecu:
        m["xi"] = ([squad("Alkmaar")[3], *squad("Guayas")[4:], *squad("Guayas")[:3]], m["xi"][1])
    name = squad("Alkmaar")[3]
    u = pd.DataFrame({"nome": [name] * 2, "_core": [E.player_core(name)] * 2, "clube": ["Barcelona", "Barcelona SC"], "clube_tm": [None] * 2,
                      "minutos_12m": [np.nan] * 2, "minutos": [np.nan] * 2, "historico_ambiguo": [True] * 2})
    out = E.fill_homonyms_from_club(base(tmp_path, spain + ecu), u)
    assert [None if pd.isna(v) else v for v in out["minutos_12m"]] == minutes


def test_quem_ja_tem_minutos_ou_joga_em_outro_clube_nao_recebe(tmp_path):
    name = squad("Alkmaar")[3]
    u = pd.DataFrame({"nome": [name] * 2, "_core": [E.player_core(name)] * 2, "clube": ["AZ", "Outro Clube"], "clube_tm": [None] * 2,
                      "minutos_12m": [1234.0, np.nan], "minutos": [1234.0, np.nan], "historico_ambiguo": [False, True]})
    out = E.fill_homonyms_from_club(base(tmp_path, both(ES)), u)
    assert out.loc[0, "minutos_12m"] == 1234 and pd.isna(out.loc[1, "minutos_12m"])
