"""Rodada 34 — dois nomes na mesma lista (a relação da partida com o banco, ou o elenco publicado do clube) são duas pessoas.

Execução 51789938328: "Benjamín Moyano" virou "Facundo Gallardo" no Estudiantes de Río Cuarto. São companheiros de time: em 5 jogos a ESPN pôs
um onde a FotMob pôs o outro, com os mesmos minutos, e a regra dos jogos juntou os dois. A relação da partida e o elenco dizem que são dois."""

import pytest

from src.scout import engine as E
from src.scout import evaluation as EV
from tests.test_r34_fix_atleta_duas_grafias import DAYS, REST, registry, season, store  # noqa: F401
from tests.test_r34_fix_historico_scout import _sem_elo_guardado  # noqa: F401
from tests.test_r34_fix_partida_repetida import FM, match

A, B = "Facundo Gallardo", "Benjamin Moyano"                    # FotMob, ESPN


def bench(db, mid, team, *names):
    """Relacionados que não entraram: estão na escalação, sem linha de números."""
    with db.connect() as conn:
        for n in names:
            conn.execute("INSERT INTO match_lineups (match_id, team_name, player_name, position, is_starter) VALUES (?,?,?,'SUB',0)", (mid, team, n))
    return db


def fotmob_roster(db, *rows):
    with db.connect() as conn:
        conn.execute("CREATE TABLE fotmob_rosters (team_id INTEGER, team TEXT, player_id INTEGER, name TEXT, position TEXT, role TEXT, jersey TEXT, birth TEXT,"
                     " height INTEGER, country TEXT, injury TEXT, market_value REAL, fetched_at TEXT, PRIMARY KEY (team_id, player_id))")
        for i, (team, name) in enumerate(rows):
            conn.execute("INSERT INTO fotmob_rosters (team_id, team, player_id, name, fetched_at) VALUES (?,?,?,?,'2026-12-01')", (sum(map(ord, team)), team, 900 + i, name))
    return db


def espn_roster(db, *rows):
    with db.connect() as conn:
        conn.execute("CREATE TABLE espn_rosters (team_id INTEGER, team TEXT, league TEXT, athlete_id INTEGER, name TEXT, birth TEXT, citizenship TEXT, position TEXT,"
                     " jersey TEXT, status TEXT, injuries TEXT, fetched_at TEXT, PRIMARY KEY (team_id, athlete_id))")
        for i, (team, name, birth) in enumerate(rows):
            conn.execute("INSERT INTO espn_rosters (team_id, team, athlete_id, name, birth, fetched_at) VALUES (1,?,?,?,?,'2026-12-01')", (team, 900 + i, name, birth))
    return db


def rankings(db):
    return EV.player_games(db, since="2026-01-01").groupby("core")["minutes"].sum()


def scout(db):
    h = E.load_player_history(db, days=1825)
    return set(h["core_nome"]) | {g for x in h["grafias"] for g in str(x).split("|")}, set(h["core_nome"])


def two(db):
    got = rankings(db)
    apart = {E.player_core(A), E.player_core(B)}
    return apart <= set(got.index) and apart <= scout(db)[1]


def test_quem_ficou_no_banco_do_outro_e_outra_pessoa(tmp_path, registry):
    db = store(tmp_path, season(A, B))
    assert not two(db)                                          # sem outra prova, os 6 jogos juntam: é a regra de "Hulk" × "Givanildo Vieira"
    assert two(bench(db, 1, "AZ", B))                           # a FotMob relacionou Moyano no banco com Gallardo em campo


def test_o_elenco_do_clube_com_os_dois_separa(tmp_path, registry):
    assert two(fotmob_roster(store(tmp_path, season(A, B)), ("AZ Alkmaar", A), ("AZ Alkmaar", B)))


def test_nomes_parecidos_tambem_sao_dois_quando_a_lista_tem_os_dois(tmp_path, registry):
    a, b = "Ibrahim Fofana", "Ibrahima Fofana"
    db = store(tmp_path, season(a, b))
    assert not {E.player_core(a), E.player_core(b)} <= set(rankings(db).index)
    assert {E.player_core(a), E.player_core(b)} <= set(rankings(bench(db, 2, "AZ Alkmaar", a)).index)


def test_o_outro_nome_no_banco_do_adversario_nao_prova_nada(tmp_path, registry):
    assert not two(bench(store(tmp_path, season(A, B)), 1, "PSV", B))


def test_o_elenco_de_outro_clube_nao_prova_nada(tmp_path, registry):
    assert not two(fotmob_roster(store(tmp_path, season(A, B)), ("Feyenoord", A), ("Feyenoord", B)))


@pytest.mark.parametrize("births,apart", [(("2006-01-13", "2004-05-02"), True), (("2006-01-13", "2006-01-13"), False), (("2006-01-13", None), False)])
def test_a_espn_repete_atleta_no_elenco_so_o_nascimento_decide(tmp_path, registry, births, apart):
    """O elenco da ESPN tem o mesmo atleta com dois ids e duas grafias: só nascimentos diferentes dizem que são dois."""
    assert two(espn_roster(store(tmp_path, season(A, B)), ("AZ", A, births[0]), ("AZ", B, births[1]))) is apart


def test_um_candidato_vetado_nao_atrapalha_o_certo(tmp_path, registry):
    """"Beto" pode ser dois atletas da outra fonte com os mesmos minutos; a relação mostra que um deles é outra pessoa: sobra o certo."""
    ms = season(["Norberto Betuncal", "Wilson Teles"], ["Betinho"], rest_fot=REST[1:], rest_esp=REST[1:])
    db = store(tmp_path, ms)
    assert "wilson teles" in rankings(db).index and "betinho" in rankings(db).index          # não se escolhe no chute
    got = rankings(bench(db, 2, "AZ Alkmaar", "Wilson Teles"))
    assert "wilson teles" in got.index and not {"betinho", "norberto betuncal"} <= set(got.index)


def test_o_atleta_nao_e_comparado_com_ele_mesmo_quando_o_clube_tem_duas_grafias(tmp_path, registry):
    """Na base real (51793400332), 16 dos 25 vetos eram do nome consigo mesmo: "Caue Santos" no Bragantino e no Red Bull Bragantino está, claro, na
    própria relação. Aqui a ESPN escreve o clube de outro jeito num jogo só, e as duas grafias do clube não se unem."""
    fot, esp = "Nahuel Bustos", "Nahuel Lautaro Bustos"
    ms = []
    for i, d in enumerate(DAYS):
        ms.append(match(1 + 2 * i, "fotmob", *FM, day=d, rating=7.1, hx=[fot, *REST]))
        ms.append(match(2 + 2 * i, "espn", "AZ" if i else "AZ Alkmaar", "PSV", day=d, season="2026", rich=True, hx=[esp, *REST]))
    got = rankings(store(tmp_path, ms))
    assert len({E.player_core(fot), E.player_core(esp)} & set(got.index)) == 1


def test_o_mesmo_id_da_fotmob_continua_junto(tmp_path, registry):
    ms = [match(i + 1, "fotmob", *FM, day=d, rating=7.0, hx=["Alemao" if i < 2 else "Alexandre Zurawski", *REST]) for i, d in enumerate(DAYS[:4])]
    got = rankings(store(tmp_path, ms, ids={"Alemao": 5, "Alexandre Zurawski": 5}))
    assert not {"alemao", "alexandre zurawski"} <= set(got.index)


def test_a_sondagem_diz_qual_lista_separou_cada_par(tmp_path, registry, monkeypatch):
    from pathlib import Path

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import sondagem_cobertura as SC

    db = bench(store(tmp_path, season(A, B)), 1, "AZ", B)
    espn_roster(db, ("AZ", A, "2006-01-13"), ("AZ", B, "2004-05-02"))
    with db.connect() as conn:
        conn.execute("UPDATE match_lineups SET shirt_number = CASE player_name WHEN ? THEN '7' ELSE '9' END WHERE match_id = 1", (A,))
    seen = {}
    EV.player_games(db, since="2026-01-01", audit=seen)
    text = SC.barred_md(db, seen["antes"])
    assert "Pares que as listas separaram: 1" in text
    assert "benjamin moyano × facundo gallardo (AZ" in text
    assert "relações com os dois: 1 (camisas diferentes 1, iguais 0; um titular e outro no banco 1)" in text
    assert "elenco da FotMob: não" in text and "elenco da ESPN: nascimentos diferentes" in text
