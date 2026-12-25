"""Rodada 34 — o Scout montado de ponta a ponta numa base pequena com resposta conhecida.

Cada etapa da montagem tinha o seu teste; nenhum rodava `snapshot.build_universe` inteiro. Foi entre duas etapas que nasceu a regressão dos 568 atletas
partidos em dois (91a42d9): uma corrigiu o país do clube, a outra passou a ler toda transferência internacional como outra pessoa. Aqui a base tem jogos em
duas fontes, cadastro com nomes oficiais e os casos da missão, e se confere o que chega à tela: uma linha por pessoa, com os jogos, o clube e a nota."""
import json
from datetime import date, timedelta

import pandas as pd
import pytest

from src.data_lake.ids import player_core

XI = ["GK", "RB", "CB", "CB", "LB", "DM", "CM", "AM", "RW", "LW", "ST"]
FIRST = ["Abelardo", "Benicio", "Caetano", "Damiao", "Eliseu", "Fausto", "Genaro", "Horacio", "Inacio", "Justino", "Leonel"]
TEAMS = {"Lazio": ("Società Sportiva Lazio S.p.A.", "398", "Italy", "Serie A", "Ferrante"), "Roma": ("Associazione Sportiva Roma", "12", "Italy", "Serie A", "Gualtieri"),
         "Augsburg": ("FC Augsburg", "167", "Germany", "Bundesliga", "Hofmeister"), "Mainz 05": ("1. FSV Mainz 05", "39", "Germany", "Bundesliga", "Kirschner"),
         "Rennes": ("Stade Rennais FC", "273", "France", "Ligue 1", "Lacombe"), "Lens": ("RC Lens", "826", "France", "Ligue 1", "Montagnier")}
GAMES = (("Lazio", "Roma"), ("Augsburg", "Mainz 05"), ("Rennes", "Lens"))
# (nome nos jogos, time, posição no XI) no lugar do titular do sorteio
SPECIAL = {("Augsburg", 6): "Martim Neto Sá", ("Mainz 05", 4): "Emerson", ("Roma", 7): "Sverre Halseth Nypan", ("Lazio", 10): "Ivan Lima", ("Rennes", 5): "Łukasz Öztürk"}
ESPN_NAME = {"Sverre Halseth Nypan": "Sverre Nypan", "Łukasz Öztürk": "Lukasz Ozturk"}
YEAR = date.today().year


def day(n):
    return (date.today() - timedelta(days=n)).isoformat()


def eleven(team):
    return [SPECIAL.get((team, i), f"{f} {TEAMS[team][4]}") for i, f in enumerate(FIRST)]


def fid(team, i):
    return 1000 * (1 + list(TEAMS).index(team)) + i


def cadastro(nome, team, i, **kw):
    club, code = TEAMS[team][:2]
    pos = ("Goalkeeper", "Goalkeeper") if XI[i] == "GK" else ("Defender", {"RB": "Right-Back", "LB": "Left-Back"}.get(XI[i], "Centre-Back")) if XI[i] in ("CB", "RB", "LB") else ("Midfield", "Central Midfield") if XI[i] in ("DM", "CM", "AM") \
        else ("Attack", "Centre-Forward")
    return dict({"transfermarkt_id": f"9{fid(team, i)}", "nome": nome, "clube": club, "clube_id": code, "posicao": pos[0], "funcao": pos[1], "nascimento": f"{1996 + i % 8}-05-1{i % 10}",
                 "nacionalidade": TEAMS[team][2], "valor_mercado_eur": 1e6 * (1 + i), "fim_contrato": f"{YEAR + 2}-06-30", "ultima_temporada": YEAR}, **kw)


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    from src.data_hub.db import DataHubDB
    from src.scout import snapshot as S
    from src.squad import data as D

    where = tmp_path_factory.mktemp("montagem")
    db = DataHubDB(db_path=where / "t.db", schema_path="database/schema.sql")
    with db.connect() as conn:
        mid = 0
        for week in range(14):
            for home, away in GAMES:
                for src in ("fotmob", "espn"):                                            # a mesma partida nas duas fontes
                    mid += 1
                    conn.execute("INSERT INTO matches (match_id, match_date, competition_name, season_name, home_team_name, away_team_name, home_score, away_score, data_level,"
                                 " data_source) VALUES (?,?,?,?,?,?,2,1,'BOXSCORE',?)", (mid, day(10 + 7 * week), TEAMS[home][3], str(YEAR), home, away, src))
                    for team in (home, away):
                        for i, name in enumerate(eleven(team)):
                            shown = ESPN_NAME.get(name, name) if src == "espn" else name
                            goals = int(i == 10 and week % 2 == 0)
                            stats = {"totalGoals": goals, "totalShots": 1 + i % 3} if src == "espn" else {
                                "fotmob_id": fid(team, i), "totalGoals": goals, "totalShots": 1 + i % 3, "accuratePasses": 20 + i, "totalPasses": 30 + i, "effectiveTackles": i % 4,
                                "interceptions": 1 + i % 2, "xg": .05 * i, "xa": .02 * i, "chances_created": i % 3, **({"saves": 2 + fid(team, i) // 1000} if i == 0 else {})}
                            conn.execute("INSERT INTO match_lineups (match_id, team_name, player_name, position, is_starter) VALUES (?,?,?,?,1)", (mid, team, shown, XI[i]))
                            conn.execute("INSERT INTO match_player_stats (match_id, team_name, player_name, position, minutes, rating, stats_json) VALUES (?,?,?,?,90,?,?)",
                                         (mid, team, shown, "", 6.5 + .1 * i if src == "fotmob" else None, json.dumps(stats)))
    taken = set(SPECIAL)
    players = [cadastro(name, team, i) for team in TEAMS for i, name in enumerate(eleven(team)) if (team, i) not in taken]
    players += [
        cadastro("Martim Neto Sá", "Rennes", 6, transfermarkt_id="1", nacionalidade="Portugal"),                 # França → Alemanha, sem jogo antigo na base
        cadastro("Emerson", "Lens", 4, transfermarkt_id="2", nacionalidade="Italy"),                             # homônimo: outro clube e outra nacionalidade
        cadastro("Sverre Nypan", "Roma", 7, transfermarkt_id="3"),                                               # nome curto no cadastro
        cadastro("Ivan Lima", "Lazio", 10, transfermarkt_id="4", nascimento="2005-01-05"),
        cadastro("Lima", "Lazio", 10, transfermarkt_id="5", nascimento="1983-08-01", ultima_temporada=2014),
        cadastro("Łukasz Öztürk", "Rennes", 5, transfermarkt_id="6"),
        cadastro("Zagueiro Machucado", "Lazio", 3, transfermarkt_id="7"),                                        # inscrito, sem jogo no ano
    ]
    clubs = pd.DataFrame([dict(transfermarkt_id=c[1], nome=c[0], pais=c[2], liga=c[3], valor_total_eur=1e8) for c in TEAMS.values()])
    tables = {"tm_jogadores": pd.DataFrame(players), "tm_clubes": clubs}
    mp = pytest.MonkeyPatch()
    mp.chdir(where)                                                                        # nada é lido nem gravado na `data/` do projeto
    mp.setattr(D, "table", lambda name, columns=None, col=None, values=None: tables.get(name, pd.DataFrame()).copy())
    from src.scout import engine as E

    roster = E.attach_roster_identity
    mp.setattr(E, "attach_roster_identity", lambda db, h: roster(db, h).assign(nacionalidade_fm=lambda d: d["nome_observado"].map({"Emerson": "Brazil", "Martim Neto Sá": "Portugal"})))
    try:
        yield S.build_universe(db)
    finally:
        mp.undo()


def rows(built, name):
    u = built["universe"]
    return u[u["nome"].map(player_core).eq(player_core(name))]


def playing(built):
    u = built["universe"]
    return u[pd.to_numeric(u["minutos_12m"], errors="coerce") > 0]


def test_nenhuma_etapa_falhou_e_ninguem_se_perdeu(built):
    assert built["montagem"]["falhas"] == [] and built["montagem"]["separados"] == 0                             # ninguém é outra pessoa por ter trocado de país
    assert len(playing(built)) == 66                                                                            # 6 times de 11, uma linha por pessoa


def test_a_partida_de_duas_fontes_conta_uma_vez(built):
    p = playing(built)
    assert set(p["jogos_12m"]) == {14} and set(p["minutos_12m"]) == {1260}


def test_todo_titular_tem_nota_clube_e_liga(built):
    p = playing(built)
    assert p["qualidade"].notna().all() and p["clube_liga"].map(bool).all()
    want = {t: c[3] for t, c in TEAMS.items()}
    assert {(c, lg) for c, lg in zip(p["clube"], p["clube_liga"])} == set(want.items())


def test_o_nome_oficial_nao_parte_o_clube_nem_apaga_o_contrato(built):
    u = built["universe"]
    lazio = u[u["clube"].eq("Lazio")]
    assert len(lazio) == 12 and not u["clube"].astype(str).str.contains("Società|Stade Rennais").any()           # 11 titulares e o machucado
    assert lazio["fim_contrato"].notna().all() and set(lazio["clube_pais"]) == {"Italy"}


def test_quem_trocou_de_pais_e_uma_pessoa_so(built):
    r = rows(built, "Martim Neto Sá")
    assert len(r) == 1 and (r.iloc[0]["clube"], r.iloc[0]["clube_pais"], str(r.iloc[0]["transfermarkt_id"])) == ("Augsburg", "Germany", "1")
    assert r.iloc[0]["valor_mercado_eur"] > 0 and pd.isna(r.iloc[0]["fim_contrato"])                             # o contrato do cadastro era com o Rennes


def test_o_homonimo_nao_recebe_a_ficha_do_outro(built):
    r = playing(built)
    r = r[r["nome"].eq("Emerson")]
    assert len(r) == 1 and r.iloc[0]["clube"] == "Mainz 05" and pd.isna(r.iloc[0]["valor_mercado_eur"]) and r.iloc[0]["nacionalidade"] == "Brazil"


@pytest.mark.parametrize("name, tm", [("Sverre Nypan", "3"), ("Ivan Lima", "4"), ("Łukasz Öztürk", "6")])
def test_nome_curto_letra_de_outro_alfabeto_e_quase_homonimo(built, name, tm):
    p = playing(built)
    r = p[p["transfermarkt_id"].astype(str).eq(tm)]
    assert len(r) == 1 and r.iloc[0]["minutos_12m"] == 1260 and r.iloc[0]["qualidade"] > 0, name
    assert not p["transfermarkt_id"].astype(str).eq("5").any()                                                   # o Lima de 1983 não joga


def test_sem_jogos_no_ano_e_sem_nota_nunca_zero(built):
    r = rows(built, "Zagueiro Machucado")
    assert len(r) == 1 and pd.isna(r.iloc[0]["qualidade"])
