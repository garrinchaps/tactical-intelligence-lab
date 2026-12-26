"""Rodada 34 — o atleta que cada fonte escreve de um jeito ("Andy Robertson" na ESPN, "Andrew Robertson" na FotMob) é uma pessoa só.

Medição antes × depois na base real (execução 51782125280): Robertson caiu de 86 para 68 e Tsimikas de 84 para 65, com os minutos indo de
2.083 para 429 e de 1.339 para 238. A mesma partida em duas fontes passou a contar uma vez, com UMA delas, e a escolhida varia de jogo para
jogo: quem tem um nome em cada fonte ficava com parte dos jogos em cada grafia. 63.129 das 517.420 atuações da segunda fonte (12%) não
achavam par pelo nome. A prova da pessoa são os jogos: os dois nomes ocupam a mesma vaga, um em cada fonte, e nunca a mesma lista."""

import json
from pathlib import Path
from zlib import crc32

import pandas as pd
import pytest

from src.data_hub import same_match as SM
from src.scout import engine as E
from src.scout import evaluation as EV
from tests.test_r34_fix_historico_scout import _sem_elo_guardado  # noqa: F401
from tests.test_r34_fix_partida_repetida import ES, FM, base, match, squad

DAYS = ["2026-08-22", "2026-08-29", "2026-09-05", "2026-09-12", "2026-09-19", "2026-09-26"]
REST = squad("Alkmaar")[1:]
FOT, ESP = "Andrew Robertson", "Andy Robertson"


def season(fot, esp, days=DAYS, first=1, rest_fot=REST, rest_esp=REST, **k):
    """Os mesmos jogos nas duas fontes, com o atleta escrito de um jeito em cada uma. A fonte mais rica alterna: ora a ESPN, ora a FotMob."""
    fot, esp = ([x] if isinstance(x, str) else list(x) for x in (fot, esp))
    out = []
    for i, d in enumerate(days):
        out.append(match(first + 2 * i, "fotmob", *FM, day=d, rating=7.1, hx=[*fot, *rest_fot], **k))
        out.append(match(first + 1 + 2 * i, "espn", *ES, day=d, season="2026", rich=True if i % 2 else None, hx=[*esp, *rest_esp], **k))
    return out


def store(tmp_path, matches, minutes=None, ids=None, known=()):
    """`minutes`: {(partida, atleta): minutos}. `ids`: o id da FotMob de um nome (sem isso, um por nome). `known`: nomes do cadastro."""
    db = base(tmp_path, matches)
    fot = {m["mid"] for m in matches if m["src"] == "fotmob"}
    with db.connect() as conn:
        for rowid, name, stats, mid in conn.execute("SELECT rowid, player_name, stats_json, match_id FROM match_player_stats").fetchall():
            if mid in fot:
                s = {**json.loads(stats), "fotmob_id": (ids or {}).get(name, crc32(name.encode()))}
                conn.execute("UPDATE match_player_stats SET stats_json = ? WHERE rowid = ?", (json.dumps(s), rowid))
        for (mid, name), v in (minutes or {}).items():
            conn.execute("UPDATE match_player_stats SET minutes = ? WHERE match_id = ? AND player_name = ?", (v, mid, name))
    return db


@pytest.fixture
def registry(monkeypatch):
    """O cadastro do Transfermarkt (só os nomes)."""
    names = []
    monkeypatch.setattr(EV, "registry_cores", lambda: frozenset(E.player_core(n) for n in names), raising=False)
    return names


def one(h, *names, col="nome_observado"):
    return h[h[col].isin(names)]


# ------------------------------------------------------------------ Scout e Rankings
@pytest.mark.parametrize("fot,esp", [(FOT, ESP), ("Kang-In Lee", "Lee Kang-In"), ("Evan Ndicka", "Evan N'Dicka"), ("Kaiki Bruno", "Kaiki"),
                                     ("Givanildo Vieira", "Hulk")])
def test_no_scout_o_atleta_fica_com_todos_os_jogos(tmp_path, registry, fot, esp):
    h = E.load_player_history(store(tmp_path, season(fot, esp)), days=1825)
    me = one(h, fot, esp)
    assert len(me) == 1 and len(h) == 22
    r = me.iloc[0]
    assert r["jogos"] == 6 and r["minutos"] == 540 and r["minutos_12m"] == 540 and r["rating_12m"] == pytest.approx(7.1, abs=.6)
    assert r["pid"] == f"fm{crc32(fot.encode())}"


@pytest.mark.parametrize("fot,esp", [(FOT, ESP), ("Givanildo Vieira", "Hulk")])
def test_nos_rankings_o_atleta_fica_com_todos_os_jogos(tmp_path, registry, fot, esp):
    g = EV.player_games(store(tmp_path, season(fot, esp)), since="2026-01-01")
    ag = EV.aggregate(g, {})
    me = ag[ag["player_name"].isin([fot, esp])]
    assert len(me) == 1 and me["minutes"].item() == 540 and me["min_share"].item() == 1 and len(ag) == 22
    assert g["rating"].eq(7.1).all()


def test_o_jogo_so_da_espn_fica_com_a_mesma_pessoa(tmp_path, registry):
    """A FotMob fechou em dezembro de 2026: os jogos novos só vêm da ESPN, com a grafia dela."""
    ms = [*season(FOT, ESP), match(99, "espn", *ES, day="2026-12-20", season="2026", rich=True, score=(0, 0), hx=[ESP, *REST])]
    db = store(tmp_path, ms)
    me = one(E.load_player_history(db, days=1825), FOT, ESP)
    assert len(me) == 1 and me["jogos"].item() == 7 and me["pid"].item() == f"fm{crc32(FOT.encode())}"
    ag = EV.aggregate(EV.player_games(db, since="2026-01-01"), {})
    assert ag.loc[ag["player_name"].isin([FOT, ESP]), "minutes"].tolist() == [630]


def caps(name, nation="Scotland"):
    """Dois jogos de seleção que só a ESPN traz."""
    return [match(90 + i, "espn", nation, "Wales", day=d, comp="Eliminatórias", season="2026", rich=True, score=(i, 0),
                  hx=[name, *squad("Escoces")[1:]], ax=squad("Gales")) for i, d in enumerate(["2026-10-10", "2026-10-14"])]


@pytest.mark.parametrize("fot,esp", [(FOT, ESP), (ESP, ESP)], ids=["outra grafia", "mesma grafia"])
def test_jogo_de_selecao_so_da_espn_nao_cria_outra_pessoa(tmp_path, registry, fot, esp):
    """Sem id, o jogo pela seleção virava uma segunda pessoa sem clube, e o Scout tratava o atleta como homônimo dela."""
    me = one(E.load_player_history(store(tmp_path, [*season(fot, esp), *caps(esp)]), days=1825), fot, esp)
    assert len(me) == 1 and me["jogos"].item() == 8 and me["ultimo_time"].item() in (*FM, *ES) and not me["homonimo"].item()


def test_nome_com_dois_ids_nao_ganha_o_jogo_da_selecao(tmp_path, registry):
    """Dois atletas com o mesmo nome em clubes diferentes: não dá para saber qual deles foi à seleção."""
    other = [match(60 + i, "fotmob", "Santos", "Bahia", day=d, comp="Brasileirão Série A", season="2026", rating=6.5, hx=[ESP, *squad("Santista")[1:]],
                   ax=squad("Baiano")) for i, d in enumerate(DAYS)]
    db = store(tmp_path, [*season(ESP, ESP), *other, *caps(ESP)])
    with db.connect() as conn:
        conn.execute("UPDATE match_player_stats SET stats_json = json_set(stats_json, '$.fotmob_id', 999) WHERE match_id >= 60 AND match_id < 90 "
                     "AND player_name = ?", (ESP,))
    me = one(E.load_player_history(db, days=1825), ESP)
    assert sorted(me["jogos"]) == [2, 6, 6]


# ------------------------------------------------------------------ o nome que fica é o do cadastro; a outra grafia vira apelido
@pytest.mark.parametrize("tm", [FOT, ESP])
def test_o_nome_e_o_do_cadastro_e_a_outra_grafia_continua_achando_o_atleta(tmp_path, registry, tm):
    registry.append(tm)
    db = store(tmp_path, season(FOT, ESP))
    assert set(EV.player_games(db, since="2026-01-01")["core"]) & {E.player_core(FOT), E.player_core(ESP)} == {E.player_core(tm)}
    tmk = pd.DataFrame([{"nome": tm, "clube": "AZ Alkmaar", "posicao": "Goalkeeper", "funcao": "Goalkeeper", "nascimento": "1994-03-11",
                         "nacionalidade": "Scotland", "transfermarkt_id": "77", "valor_mercado_eur": 1e6}])
    u = E.build_market_universe(tmk, E.load_player_history(db, days=1825))
    me = u[u["transfermarkt_id"].notna()]
    other = E.player_core(ESP if tm == FOT else FOT)
    assert me["minutos"].item() == 540 and me["_core"].item() == E.player_core(tm) and me["apelidos_core"].item() == other
    assert not (u["_core"] == other).any() and u["apelidos_core"].notna().sum() == 1


def test_o_homonimo_do_cadastro_casa_pela_outra_grafia_no_clube_certo(tmp_path, registry):
    """Dois "Andy Robertson" no cadastro (por isso o nome que fica é o da FotMob): o do AZ recebe os jogos, o outro não."""
    row = {"posicao": "Goalkeeper", "funcao": "Goalkeeper", "nascimento": "1994-03-11", "nacionalidade": "Scotland", "valor_mercado_eur": 1e6}
    tmk = pd.DataFrame([{"nome": ESP, "clube": c, "transfermarkt_id": i, **row} for i, c in (("76", "Barnsley"), ("77", "AZ Alkmaar"))])
    u = E.build_market_universe(tmk, E.load_player_history(store(tmp_path, season(FOT, ESP)), days=1825)).set_index("transfermarkt_id")
    assert u.loc["77", "minutos"] == 540 and pd.isna(u.loc["76", "minutos"]) and not (u["_core"] == E.player_core(FOT)).any()


# ------------------------------------------------------------------ duas pessoas continuam duas
def names_of(tmp_path, ms, **k):
    g = EV.player_games(store(tmp_path, ms, **k), since="2026-01-01")
    return g.groupby("core")["minutes"].sum()


def test_quem_so_uma_fonte_lista_nao_vira_o_reserva_que_so_a_outra_lista(tmp_path, registry):
    """Cada fonte esqueceu um atleta diferente: minutos diferentes, nomes diferentes."""
    ms = season("Baltazar Prado", "Wilson Teles")
    got = names_of(tmp_path, ms, minutes={(m["mid"], "Wilson Teles"): 25 for m in ms})
    assert {"baltazar prado", "wilson teles"} & set(got.index) == {"baltazar prado", "wilson teles"}


def test_dois_nomes_na_mesma_lista_sao_duas_pessoas(tmp_path, registry):
    """Parecidos, mas a mesma fonte já listou os dois juntos num jogo."""
    a, b = "Lucas Daniel Silva", "Lucas Silva"
    ms = [*season(a, b), match(99, "fotmob", *FM, day="2026-12-20", rating=7.0, score=(0, 0), hx=[a, b, *REST])]
    assert {E.player_core(a), E.player_core(b)} <= set(names_of(tmp_path, ms).index)


def test_o_mesmo_nome_curto_para_dois_atletas_em_epocas_diferentes(tmp_path, registry):
    """A ESPN chamou de "Pedro Silva" dois atletas (ids diferentes na FotMob): sem saber qual é, ninguém é juntado."""
    a, b = "Pedro Henrique Silva", "Pedro Lucas Silva"
    ms = [*season(a, "Pedro Silva", DAYS[:3]), *season(b, "Pedro Silva", DAYS[3:], first=50)]
    got = names_of(tmp_path, ms)
    assert {E.player_core(a), E.player_core(b)} <= set(got.index) and got.loc[[E.player_core(a), E.player_core(b)]].max() <= 270


def test_dois_apelidos_sempre_com_os_mesmos_minutos_nao_sao_chutados(tmp_path, registry):
    """Dois atletas sem nome parecido em cada fonte, todos com 90 minutos sempre: não dá para saber quem é quem."""
    g = EV.player_games(store(tmp_path, season(["Aurelio Prado", "Baltazar Reis"], ["Tita", "Zico"], rest_fot=REST[1:], rest_esp=REST[1:])), since="2026-01-01")
    d = pd.DataFrame({"team_name": g["team_name"], "core": g["core"]}).drop_duplicates()
    assert {"aurelio prado", "baltazar reis", "tita", "zico"} <= set(d["core"])


def test_sem_nome_parecido_dois_jogos_nao_bastam(tmp_path, registry):
    got = names_of(tmp_path, season("Givanildo Vieira", "Hulk", DAYS[:2]))
    assert {"givanildo vieira", "hulk"} <= set(got.index)


# ------------------------------------------------------------------ a regra
def test_o_mesmo_id_com_duas_grafias_na_mesma_fonte(tmp_path, registry):
    """A própria FotMob mudou a grafia ("Kaiki" → "Kaiki Bruno"): o id é o mesmo."""
    ms = [match(i + 1, "fotmob", *FM, day=d, rating=7.0, hx=["Kaiki" if i < 2 else "Kaiki Bruno", *REST]) for i, d in enumerate(DAYS[:4])]
    got = names_of(tmp_path, ms, ids={"Kaiki": 5, "Kaiki Bruno": 5})
    assert got.filter(like="kaiki").to_dict() in ({"kaiki": 360}, {"kaiki bruno": 360})


def test_a_ordem_das_linhas_nao_muda_o_nome():
    rows = [dict(match_id=10 * i + s, squad=i, team_name="AZ", core=c, minutes=90, _fid=(7 if s == 1 and c != "x" else None))
            for i in range(4) for s, c in ((1, "andrew robertson"), (2, "andy robertson"), (1, "x"), (2, "x"))]
    d = pd.DataFrame(rows)
    a = SM.athlete_names(d)
    b = SM.athlete_names(d.sample(frac=1, random_state=3)).sort_index()
    assert a.tolist() == b.tolist() and set(a) == {"andrew robertson", "x"}
    assert set(SM.athlete_names(d, known={"andy robertson"})) == {"andy robertson", "x"}


# ------------------------------------------------------------------ quem lê os números com o nome de outra lista
@pytest.mark.parametrize("roster", [FOT, ESP])
def test_o_elenco_do_scout_acha_os_numeros_com_qualquer_das_grafias(tmp_path, registry, monkeypatch, roster):
    from src.ui import context
    from src.ui.pages import clubs, scout as page

    db = store(tmp_path, season(FOT, ESP))
    monkeypatch.setattr(context, "get_service", lambda: type("S", (), {"db": db}))
    monkeypatch.setattr(clubs, "same_team_names", lambda team: ["AZ", "AZ Alkmaar"])
    r = pd.DataFrame({"nome": [roster], "_core": [E.player_core(roster)], "papel": ["GK"], "minutos_12m": [None]})
    out = page._fill_from_club_games(r, pd.DataFrame(), "AZ")
    assert out["minutos_12m"].tolist() == [540] and out["jogos_12m"].tolist() == [6]


@pytest.mark.parametrize("tm", [FOT, ESP])
def test_o_homonimo_recebe_os_jogos_do_clube_com_qualquer_das_grafias(tmp_path, registry, tm):
    """Dois atletas com o mesmo nome no cadastro: os números vêm dos jogos do clube de cada um."""
    db = store(tmp_path, season(FOT, ESP))
    u = pd.DataFrame({"nome": [tm, tm], "_core": [E.player_core(tm)] * 2, "clube": ["AZ Alkmaar", "Barnsley"], "minutos_12m": [None, None]})
    out = E.fill_homonyms_from_club(db, u)
    assert out["minutos_12m"].tolist()[0] == 540 and pd.isna(out["minutos_12m"].tolist()[1])


def test_o_elenco_da_espn_da_o_nascimento_com_a_grafia_dela(tmp_path, registry):
    db = store(tmp_path, season(FOT, ESP))
    with db.connect() as conn:
        conn.execute("CREATE TABLE espn_rosters (name TEXT, team TEXT, birth TEXT, citizenship TEXT, position TEXT, fetched_at TEXT)")
        conn.execute("INSERT INTO espn_rosters VALUES (?, 'AZ Alkmaar', '1994-03-11', 'Scotland', 'D', '2026-12-20')", (ESP,))
        conn.execute("CREATE TABLE fotmob_rosters (player_id INTEGER, name TEXT, team TEXT, birth TEXT, country TEXT, market_value REAL, height REAL,"
                     " position TEXT, fetched_at TEXT)")
    me = one(E.load_player_history(db, days=1825), FOT, ESP)
    assert me["nascimento_fm"].item() == "1994-03-11" and me["nacionalidade_fm"].item() == "Scotland"


def test_a_nota_dos_rankings_chega_pela_outra_grafia():
    """A janela dos Rankings é mais curta: pode só ter visto a grafia que no Scout virou apelido. O nome de outro atleta não serve de apelido."""
    ev = pd.DataFrame({"core": ["andy robertson", "hulk"], "minutes": [2000, 2000], "comp": ["A", "B"], "geral_entre_ligas": [70.0, 60.0], "nivel_competicao": [.9, .8]})
    u = pd.DataFrame({"nome": ["Andrew Robertson", "Givanildo", "Hulk"], "_core": ["andrew robertson", "givanildo", "hulk"],
                      "apelidos_core": ["andy robertson", "hulk", None], "qualidade": [60.0, 50.0, 55.0]})
    out = E.merge_rankings(u, ev)
    assert out["nota_rankings"].tolist()[0] == 70.0 and pd.isna(out["nota_rankings"].tolist()[1]) and out["nota_rankings"].tolist()[2] == 60.0


# ------------------------------------------------------------------ a sondagem diz qual foi a prova de cada junção
def probe(tmp_path, monkeypatch, ms, **k):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import sondagem_cobertura as SC

    tmp_path.mkdir(exist_ok=True)
    seen = {}
    g = EV.player_games(store(tmp_path, ms, **k), since="2026-01-01", audit=seen)
    return SC.linked_md(seen["antes"], g)


def test_a_sondagem_separa_a_juncao_pelo_id_da_que_so_tem_os_jogos(tmp_path, registry, monkeypatch):
    """O mesmo id da FotMob com dois nomes é prova direta: não pode aparecer como "só pelos jogos" (execução 51788651914: nomes de 1 jogo)."""
    ms = [match(i, "fotmob", *FM, day=d, rating=7, hx=[n, *REST]) for i, (d, n) in enumerate(zip(DAYS, ["Alemão", "Alemão", "Alexandre Zurawski"]), 1)]
    ms.append(match(9, "espn", *ES, day=DAYS[0], season="2026", hx=["Alemão", *REST]))
    text = probe(tmp_path, monkeypatch, ms, ids={"Alemão": 9, "Alexandre Zurawski": 9})
    assert "1 pares de nomes" in text and "pelo mesmo id da FotMob: 1;" in text and "só pelos jogos e minutos: 0." in text


def test_a_sondagem_mostra_a_juncao_so_pelos_jogos_e_a_que_passou_por_uma_terceira_grafia(tmp_path, registry, monkeypatch):
    text = probe(tmp_path, monkeypatch, season("Givanildo Vieira", "Hulk"))
    assert "só pelos jogos e minutos: 1." in text and "pelo mesmo id da FotMob: 0;" in text
    ms = season("Givanildo Vieira", "Givanildo Vieira Souza") + [match(40, "fotmob", *FM, day="2026-10-10", rating=7, hx=["Hulk", *REST])]
    text = probe(tmp_path / "b", monkeypatch, ms, ids={"Givanildo Vieira": 9, "Hulk": 9})
    assert "pelo mesmo id da FotMob: 1;" in text and "só pelos jogos e minutos: 0." in text
