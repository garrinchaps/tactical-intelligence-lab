"""Rodada 34 — a linha do cadastro fica com os jogos DELA: nome exato e clube de hoje valem mais que apelido e clube antigo.

Sondagem na base real (execução 51806797579): os 845 minutos de Ivan Lima (2005, Piast Gliwice) foram para "Lima" (1983, último clube Benfica).
Desde que cada atleta passou a ser achado por qualquer das grafias dos jogos (418a69b), um apelido valia tanto quanto o nome; Ivan Lima já jogou no
Benfica, os dois empataram e a ordem da linha decidiu. E o contrário: Jhon Alex Palacios (Orenburg) ficou sem os 2.296 minutos porque a busca pelas
palavras do nome só olhava a grafia principal ("John Palacios"), não a outra ("Jhon Palacios")."""

from zlib import crc32

import pandas as pd
import pytest

from src.scout import engine as E, evaluation as EV
from tests.test_r34_fix_atleta_duas_grafias import ESP, FOT, REST, season, store
from tests.test_r34_fix_historico_scout import _sem_elo_guardado  # noqa: F401


@pytest.fixture
def registry_names(monkeypatch):
    monkeypatch.setattr(EV, "registry_cores", lambda: frozenset())


def registry(*rows):
    base = {"clube": "", "posicao": "Midfield", "funcao": "Central Midfield", "nascimento": None, "nacionalidade": None}
    p = pd.DataFrame([{**base, **r} for r in rows])
    p["_core"] = p["nome"].map(E.player_core)
    return p


def person(core, name, club, past=(), also=(), born=None, **k):
    """Uma pessoa dos jogos: `also` = as outras grafias, `past` = clubes por que passou."""
    return {"core": core, "core_nome": E.player_core(name), "ultimo_time": club, "clube_fm": None, "posicao_observada": "CM", "posicao_fm": None, "nascimento_fm": born,
            "nacionalidade_fm": None, "minutos_12m": 900, "times_hist": "|".join(E.team_core(c) for c in (club, *past)),
            "grafias": "|".join(E.player_core(n) for n in (name, *also)), **k}


def match(rows, people):
    return E.match_market_to_history(registry(*rows), pd.DataFrame(people)).tolist()


LIMA = {"nome": "Lima", "clube": "SL Benfica", "nascimento": "1983-08-11"}
IVAN = {"nome": "Ivan Lima", "clube": "Piast Gliwice", "nascimento": "2005-01-05"}
WHO = person("fm1", "Ivan Lima", "Piast Gliwice", past=["Benfica"], also=["Lima"])


@pytest.mark.parametrize("order", [(LIMA, IVAN), (IVAN, LIMA)])
def test_o_nome_exato_no_clube_de_hoje_fica_com_os_jogos(order):
    got = match(order, [WHO])
    assert got == [("fm1" if r is IVAN else None) for r in order]


def test_o_clube_de_hoje_vale_mais_que_o_clube_antigo():
    """Dois homônimos do cadastro para uma pessoa só: o do clube atual, em qualquer ordem."""
    old, new = {"nome": "Otávio", "clube": "Bahia"}, {"nome": "Otávio", "clube": "Cruzeiro"}
    who = person("fm2", "Otávio", "Cruzeiro", past=["Bahia"])
    assert match([old, new], [who]) == [None, "fm2"] and match([new, old], [who]) == ["fm2", None]


def test_o_apelido_de_um_nao_torna_ambiguo_o_nome_do_outro():
    """"Denilson" só existe uma vez nos jogos; outro atleta que uma fonte também chama assim não pode deixá-lo sem confirmação."""
    rows = [{"nome": "Denilson Silva", "clube": "Mirasol Futebol Clube"}]
    people = [person("fm3", "Denilson Silva", "Mirassol"), person("fm4", "Denilson Costa", "Avaí", also=["Denilson Silva"])]
    assert match(rows, people) == ["fm3"]


@pytest.mark.parametrize("tm,name,also", [("Jhon Alex Palacios", "John Palacios", "Jhon Palacios"), ("Esat Buğa", "Ismail Buga", "İsmail Esat Buğa")])
def test_as_palavras_do_nome_valem_em_qualquer_das_grafias(tm, name, also):
    assert match([{"nome": tm, "clube": "Orenburg"}], [person("fm5", name, "Orenburg", also=[also])]) == ["fm5"]
    assert match([{"nome": tm, "clube": "Santos"}], [person("fm5", name, "Orenburg", also=[also])]) == [None]            # sem o clube, não


def test_o_homonimo_do_cadastro_continua_achado_pela_outra_grafia_no_clube():
    rows = [{"nome": "Andy Robertson", "clube": c} for c in ("Barnsley", "AZ Alkmaar")]
    assert match(rows, [person("fm6", "Andrew Robertson", "AZ Alkmaar", also=["Andy Robertson"])]) == [None, "fm6"]


def test_o_nome_por_extenso_do_clube_nordico_e_o_mesmo_clube():
    """Dois "Karl Gunnarsson" nos jogos: o cadastro diz Västerås Sportklubb FK, a FotMob Västerås SK."""
    people = [person("fm7", "Karl Gunnarsson", "Västerås SK"), person("fm8", "Karl Gunnarsson", "Vikingur Reykjavík")]
    assert match([{"nome": "Karl Gunnarsson", "clube": "Västerås Sportklubb FK"}], people) == ["fm7"]


def test_mirassol_com_um_s_so_no_cadastro():
    """O Transfermarkt escreve "Mirasol Futebol Clube": nenhum jogador de nome único do clube achava os próprios jogos."""
    assert match([{"nome": "Denilson", "clube": "Mirasol Futebol Clube"}], [person("fm9", "Denilson", "Mirassol")]) == ["fm9"]


# ------------------------------------------------------------------ o nascimento que a ESPN publica com o nome de outro
CRESPO = {"nome": "Miguel Crespo", "clube": "Basaksehir FK", "nascimento": "1996-09-11"}


def test_nascimento_so_da_espn_nao_separa_o_nome_exato_no_mesmo_clube():
    """A ESPN repete a data entre homônimos (os dois "Jesús Rivas", 1997); com o nome exato e o clube certos, a data dela não basta para separar."""
    who = person("fm10", "Miguel Crespo", "Al Khaleej", past=["Istanbul Basaksehir", "Basaksehir"], born="2000-07-09")
    assert match([CRESPO], [{**who, "nascimento_fm_fonte": "ESPN"}]) == ["fm10"]
    assert match([CRESPO], [who]) == [None]                                                             # data do elenco da FotMob: outra pessoa
    assert match([{**CRESPO, "clube": "Santos"}], [{**who, "nascimento_fm_fonte": "ESPN"}]) == [None]   # sem o clube: outra pessoa
    assert match([{**CRESPO, "nome": "Miguel"}], [{**who, "nascimento_fm_fonte": "ESPN"}]) == [None]    # nome diferente: outra pessoa


def test_o_historico_diz_que_o_nascimento_veio_da_espn(tmp_path, registry_names):
    db = store(tmp_path, season(FOT, ESP))
    with db.connect() as conn:
        conn.execute("CREATE TABLE espn_rosters (name TEXT, team TEXT, birth TEXT, citizenship TEXT, position TEXT, fetched_at TEXT)")
        conn.execute("INSERT INTO espn_rosters VALUES (?, 'AZ Alkmaar', '1994-03-11', 'Scotland', 'D', '2026-12-20')", (ESP,))
        conn.execute("CREATE TABLE fotmob_rosters (player_id INTEGER, name TEXT, team TEXT, birth TEXT, country TEXT, market_value REAL, height REAL,"
                     " position TEXT, fetched_at TEXT)")
        conn.execute("INSERT INTO fotmob_rosters VALUES (?, ?, 'AZ', '1999-01-01', 'Netherlands', NULL, NULL, 'CB', '2026-12-01')",
                     (crc32(REST[0].encode()), REST[0]))
    h = E.load_player_history(db, days=1825).set_index("nome_observado")
    assert h.loc[FOT, "nascimento_fm_fonte"] == "ESPN" and h.loc[FOT, "nascimento_fm"] == "1994-03-11"
    assert h.loc[REST[0], "nascimento_fm"] == "1999-01-01" and h.loc[REST[0], "nascimento_fm_fonte"] == "FotMob"
