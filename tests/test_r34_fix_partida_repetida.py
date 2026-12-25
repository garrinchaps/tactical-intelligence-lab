"""Rodada 34 — a mesma partida publicada por duas fontes conta UMA vez, mesmo com os clubes escritos de outro jeito.

Sondagem 51719040798 na base real: 64.511 atuações contadas em dobro ("Ajax" na FotMob, "Ajax Amsterdam" na ESPN). A chave era o NOME
do clube do atleta. Quando os nomes batiam, ficava por atleta a linha com mais números — e a ESPN escreve os zeros que a FotMob omite:
sobravam atletas do mesmo jogo em duas partidas (o time "jogava" o dobro e a % dos minutos caía pela metade) e a nota da FotMob sumia.
A temporada também se partia: "2026-2027" na FotMob, "2026" na ESPN."""

import json

import pandas as pd
import pytest

from src.scout import evaluation as EV

XI = ["GK", "RB", "CB", "CB", "LB", "DM", "CM", "AM", "RW", "LW", "ST"]
FIRST = ["Abelardo", "Benicio", "Caetano", "Damiao", "Eliseu", "Fausto", "Genaro", "Horacio", "Inacio", "Justino", "Leonel"]
SUMULA = {"totalGoals": 0, "goalAssists": 0, "totalShots": 1}
FOTMOB = {"accurate_passes": 30, "total_passes": 40, "tackles_succeeded": 2, "interceptions": 1, "recoveries": 5, "clearances": 3,
          "touches_opp_box": 1, "passes_into_final_third": 4, "aerials_won": 1}


def squad(tag, n=11):
    return [f"{f} {tag}" for f in FIRST[:n]]


def match(mid, src, home, away, day="2026-09-05", comp="Eredivisie", season="2026-2027", score=(2, 1), hx=None, ax=None, rating=None, rich=False,
          minutes=90):
    """`hx`/`ax`: nomes dos atletas de cada lado. `rich`: a fonte escreve todos os números, zeros incluídos (a ESPN com a ficha Opta);
    None = só a súmula (gols, assistências, chutes)."""
    return dict(mid=mid, src=src, teams=(home, away), day=day, comp=comp, season=season, score=score, rating=rating, rich=rich, minutes=minutes,
                xi=(hx or squad("Alkmaar"), ax or squad("Eindhoven")))


def base(tmp_path, matches):
    from src.data_hub.db import DataHubDB

    db = DataHubDB(db_path=tmp_path / "t.db", schema_path="database/schema.sql")
    keys = {short: k for short, (k, _, _) in EV.METRICS.items()}
    with db.connect() as conn:
        for m in matches:
            conn.execute("INSERT INTO matches (match_id, match_date, competition_name, season_name, home_team_name, away_team_name, home_score,"
                         " away_score, data_level, data_source) VALUES (?,?,?,?,?,?,?,?,'BOXSCORE',?)",
                         (m["mid"], m["day"], m["comp"], m["season"], *m["teams"], *m["score"], m["src"]))
            for team, names in zip(m["teams"], m["xi"]):
                for i, name in enumerate(names):
                    zeros = {k: 0 for s, k in keys.items() if s not in ("lbp", "drb_past", "err", "saves", "prevented")} if m["rich"] else {}
                    stats = SUMULA if m["rich"] is None else {**zeros, **FOTMOB}
                    conn.execute("INSERT INTO match_lineups (match_id, team_name, player_name, position, is_starter, formation) VALUES "
                                 "(?,?,?,?,1,'4-3-3')", (m["mid"], team, name, XI[i % 11]))
                    conn.execute("INSERT INTO match_player_stats (match_id, team_name, player_name, position, minutes, rating, stats_json) "
                                 "VALUES (?,?,?,?,?,?,?)", (m["mid"], team, name, "", m["minutes"], m["rating"], json.dumps(stats)))
    return db


def read(db):
    g = EV.player_games(db, since="2026-01-01")
    return g, EV.aggregate(g, {})


FM, ES = ("AZ", "PSV"), ("AZ Alkmaar", "PSV Eindhoven")


def test_o_mesmo_jogo_em_duas_fontes_com_outros_nomes_conta_uma_vez(tmp_path):
    g, ag = read(base(tmp_path, [match(1, "fotmob", *FM, rating=7.1), match(2, "espn", *ES, rich=True)]))
    assert len(g) == 22 and not g.duplicated("core").any()
    assert (ag["minutes"] == 90).all() and (ag["games"] == 1).all() and (ag["team_games"] == 1).all() and len(ag) == 22


def test_a_porcentagem_dos_minutos_do_time_nao_cai_pela_metade(tmp_path):
    """Nomes iguais nas duas fontes; a FotMob não lista um atleta e ele vem da súmula da ESPN. Antes o time "jogava" 2 vezes e todos
    ficavam com 50% dos minutos."""
    full = squad("Alkmaar")
    g, ag = read(base(tmp_path, [match(1, "fotmob", *FM, rating=7.1, hx=full[:10]), match(2, "espn", *FM, rich=None)]))
    assert len(g) == 22 and (ag["team_games"] == 1).all() and (ag["min_share"] == 1).all()
    assert ag.set_index("player_name").loc[full[10], "minutes"] == 90                       # quem só a outra fonte lista não se perde


@pytest.mark.parametrize("names", [FM, ES], ids=["mesmos nomes", "outros nomes"])
def test_a_nota_da_fotmob_nao_some_quando_a_espn_escreve_mais_numeros(tmp_path, names):
    g, ag = read(base(tmp_path, [match(1, "fotmob", *FM, rating=7.1), match(2, "espn", *names, rich=True)]))
    assert g["rating"].eq(7.1).all() and (ag["rating_games"] == 1).all()


def test_a_temporada_e_uma_so_quando_a_fonte_escreve_o_ano_sozinho(tmp_path):
    """A FotMob fechou em dezembro de 2026: os jogos seguintes só vêm da ESPN, com a temporada "2026" e o outro nome do clube."""
    ms = [match(1, "fotmob", *FM, rating=7.1), match(2, "espn", *ES, season="2026", rich=True),
          match(3, "fotmob", *FM[::-1], day="2026-10-10", hx=squad("Eindhoven"), ax=squad("Alkmaar"), rating=7.0, score=(0, 0)),
          match(4, "espn", *ES[::-1], day="2026-10-10", season="2026", hx=squad("Eindhoven"), ax=squad("Alkmaar"), rich=True, score=(0, 0)),
          match(5, "espn", *ES, day="2026-12-20", season="2026", rich=True, score=(3, 3)),
          match(6, "fotmob", *FM, day="2026-08-20", rating=7.0), match(7, "fotmob", *FM, day="2026-08-27", rating=7.0)]
    g, ag = read(base(tmp_path, ms))
    assert len(ag) == 22 and (ag["minutes"] == 450).all() and (ag["team_games"] == 5).all() and (ag["min_share"] == 1).all()
    assert set(ag["season"]) == {"2026-2027"} and set(ag["team_name"]) == set(FM)            # o rótulo e o nome mais usados


def test_competicao_de_ano_unico_nao_muda_de_temporada(tmp_path):
    ms = [match(1, "fotmob", *FM, comp="Brasileirão Série A", season="2026", rating=7.0),
          match(2, "espn", *ES, comp="Brasileirão Série A", season="2026", rich=True)]
    assert set(read(base(tmp_path, ms))[1]["season"]) == {"2026"}
    stages = [match(1, "fotmob", *FM, comp="Argentina", season="2026 - Apertura"),
              match(2, "fotmob", *FM, comp="Argentina", season="2026 - Clausura", day="2026-10-20")]
    assert set(read(base(tmp_path / "b", stages))[1]["season"]) == {"2026 - Apertura", "2026 - Clausura"}


def test_atleta_escrito_de_outro_jeito_nao_vira_duas_pessoas_no_jogo(tmp_path):
    es = squad("Alkmaar")[:10] + ["Leonel Alkmaar-Souza"]
    g, _ = read(base(tmp_path, [match(1, "fotmob", *FM, rating=7.0), match(2, "espn", *ES, hx=es, rich=True)]))
    assert len(g) == 22 and g["player_name"].str.startswith("Leonel Alkmaar").sum() == 1


def test_o_ruido_de_um_dia_no_fuso_nao_dobra_o_jogo(tmp_path):
    g, _ = read(base(tmp_path, [match(1, "fotmob", *FM), match(2, "espn", *ES, day="2026-09-06", rich=True)]))
    assert len(g) == 22


# ------------------------------------------------------------------------------------------- o que NUNCA pode ser juntado
def test_homonimos_no_mesmo_dia_continuam_duas_pessoas(tmp_path):
    ms = [match(1, "fotmob", "AZ", "PSV", hx=["Rodrigo Silva"] + squad("Alkmaar", 10)),
          match(2, "espn", "Santos", "Bahia", hx=["Rodrigo Silva"] + squad("Santista", 10), ax=squad("Baiano"))]
    g, _ = read(base(tmp_path, ms))
    assert len(g) == 44 and g[g["player_name"] == "Rodrigo Silva"]["team_name"].nunique() == 2


def test_jogos_seguidos_com_o_mesmo_elenco_sao_dois_jogos(tmp_path):
    """Mesmo time, mesmos onze, dias seguidos: outro rival, ou o mesmo rival com outro placar."""
    ms = [match(1, "fotmob", "AZ", "PSV"), match(2, "espn", "AZ", "Ajax", day="2026-09-06", ax=squad("Amsterdam"), rich=True)]
    assert read(base(tmp_path, ms))[1].set_index("player_name").loc["Abelardo Alkmaar", "minutes"] == 180
    ms = [match(1, "fotmob", "AZ", "PSV", score=(2, 1)), match(2, "espn", "AZ", "PSV", day="2026-09-06", score=(0, 0), rich=True)]
    assert read(base(tmp_path / "b", ms))[1].set_index("player_name").loc["Abelardo Alkmaar", "minutes"] == 180


def test_um_unico_jogo_nao_renomeia_o_clube(tmp_path):
    """Um registro com o time trocado não pode fundir dois clubes: o nome só é aprendido com 2 ou mais jogos em comum."""
    ms = [match(1, "fotmob", "Palmeiras", "PSV", comp="Paulista", season="2026"),
          match(2, "espn", "Mirassol", "PSV", comp="Paulista", season="2026", rich=True),
          match(3, "espn", "Mirassol", "Bahia", comp="Paulista", season="2026", day="2026-10-01", hx=squad("Mirassolense"), ax=squad("Baiano"), rich=True)]
    g, _ = read(base(tmp_path, ms))
    assert set(g[g["day"] == "2026-10-01"]["team_name"]) == {"Mirassol", "Bahia"}


def test_a_ordem_das_linhas_nao_muda_o_resultado(tmp_path):
    ms = [match(1, "fotmob", *FM, rating=7.1), match(2, "espn", *ES, rich=True), match(3, "espn", *ES, day="2026-12-20", season="2026", rich=True)]
    a, b = read(base(tmp_path, ms))[0], read(base(tmp_path / "b", ms[::-1]))[0]
    cols = ["match_id", "team_name", "player_name", "minutes", "rating", "season", "role", "starter"]
    key = ["match_id", "team_name", "player_name"]
    pd.testing.assert_frame_equal(a[cols].sort_values(key).reset_index(drop=True), b[cols].sort_values(key).reset_index(drop=True))


# --------------------------------------------------------------------------------------------------- a prova, regra por regra
def _rows(mid, day, score, **teams):
    return [dict(match_id=mid, team=t, core=c, day=day, home_score=score[0], away_score=score[1]) for t, cs in teams.items() for c in cs]


A, B, C = ([f"{x}{i}" for i in range(11)] for x in "abc")
OTHER = [f"z{i}" for i in range(11)]
CASES = {  # (dia, placar, times do 2º registro) → é o mesmo jogo que "a × b, 2026-09-05, 2 x 1"?
    "os dois times iguais, placar errado": ("2026-09-05", (3, 0), dict(X=A, Y=B), 0),
    "mando trocado (campo neutro)": ("2026-09-05", (1, 2), dict(Y=B, X=A), 0),
    "três de cada lado e o mesmo placar": ("2026-09-05", (2, 1), dict(X=A[:3] + OTHER[:8], Y=B[:3] + C[:8]), 1),
    "três de cada lado e outro placar": ("2026-09-05", (0, 0), dict(X=A[:3] + OTHER[:8], Y=B[:3] + C[:8]), None),
    "um time ilegível, mesmo placar": ("2026-09-05", (2, 1), dict(X=A, Y=OTHER), 2),
    "um time ilegível, outro placar": ("2026-09-05", (0, 0), dict(X=A, Y=OTHER), None),
    "metade de um time só": ("2026-09-05", (2, 1), dict(X=A[:6] + C[:5], Y=OTHER), None),
    "dia seguinte (fuso), mesmo placar": ("2026-09-06", (2, 1), dict(X=A, Y=B), 3),
    "dia seguinte, outro placar": ("2026-09-06", (0, 0), dict(X=A, Y=B), None),
    "dia seguinte, um time só": ("2026-09-06", (2, 1), dict(X=A, Y=OTHER), None),
    "dois dias depois": ("2026-09-07", (2, 1), dict(X=A, Y=B), None),
    "sem placar, os dois times": ("2026-09-05", (None, None), dict(X=A, Y=B), 0),
    "sem placar, um time só": ("2026-09-05", (None, None), dict(X=A, Y=OTHER), None),
}


@pytest.mark.parametrize("name", list(CASES))
def test_o_que_prova_que_e_a_mesma_partida(name):
    from src.data_hub import same_match as SM

    day, score, teams, rule = CASES[name]
    d = pd.DataFrame(_rows(10, "2026-09-05", (2, 1), a=A, b=B) + _rows(20, day, score, **teams)).sample(frac=1, random_state=3)
    e = SM.links(d)
    assert (e["regra"].tolist() == ([] if rule is None else [rule])), e
    game, squad = SM.groups(d)
    assert game.nunique() == (2 if rule is None else 1) and set(game) <= {10, 20} and (rule is None or set(game) == {10})
    if rule is not None:                                        # cada time com o seu par, mesmo com o mando trocado
        assert squad[d["team"] == "a"].iloc[0] == squad[d["team"] == "X"].iloc[0] != squad[d["team"] == "b"].iloc[0] == squad[d["team"] == "Y"].iloc[0]


@pytest.mark.parametrize("rival, junta", [("Atlético Goianiense", False), ("Bahia", False), ("Atletico-MG", True), ("Atlético", True), (None, True)])
def test_torneio_no_mesmo_dia_o_rival_decide(rival, junta):
    """Pré-temporada: o mesmo time joga duas vezes no dia e empata as duas. Quando os atletas do rival não batem, é o nome dele que
    separa os dois jogos; sem nenhum rival escrito (a fonte lista um time só), o elenco, o dia e o placar bastam."""
    from src.data_hub import same_match as SM

    a = [dict(r, name={"a": "Cruzeiro", "b": "Atlético Mineiro"}[r["team"]]) for r in _rows(10, "2026-01-15", (0, 0), a=A, b=B)]
    b = [dict(r, name={"X": "Cruzeiro", "Y": rival}[r["team"]]) for r in _rows(20, "2026-01-15", (0, 0), X=A, **({"Y": OTHER} if rival else {}))]
    game, _ = SM.groups(pd.DataFrame(a + b))
    assert game.nunique() == (1 if junta else 2)


def test_nas_notas_o_torneio_do_mesmo_dia_conta_dois_jogos(tmp_path):
    ms = [match(1, "fotmob", "AZ", "PSV", score=(0, 0)), match(2, "fotmob", "AZ", "Ajax", score=(0, 0), ax=squad("Amsterdam"))]
    db = base(tmp_path, ms)
    g = EV.player_games(db, since="2026-01-01")
    assert g["game"].nunique() == 2 and len(g[g["team_name"] != "AZ"]) == 22


def test_tres_registros_do_mesmo_jogo_viram_um():
    from src.data_hub import same_match as SM

    d = pd.DataFrame(_rows(30, "2026-09-05", (2, 1), a=A, b=B) + _rows(20, "2026-09-05", (2, 1), X=A, Y=B) + _rows(10, "2026-09-06", (2, 1), P=B, Q=A)
                     + _rows(40, "2026-09-05", (2, 1), a=C, b=OTHER))
    game, squad = SM.groups(d)
    assert dict(zip(d["match_id"], game)) == {30: 10, 20: 10, 10: 10, 40: 40} and squad.nunique() == 4
    assert SM.groups(d.iloc[0:0])[0].empty


def test_dia_ou_nome_vazio_nao_liga_nada():
    from src.data_hub import same_match as SM

    d = pd.DataFrame(_rows(10, None, (2, 1), a=A, b=B) + _rows(20, None, (2, 1), X=A, Y=B) + _rows(30, "2026-09-05", (2, 1), a=[""] * 11, b=[None] * 11)
                     + _rows(40, "2026-09-05", (2, 1), X=[""] * 11, Y=[None] * 11))
    assert SM.groups(d)[0].nunique() == 4


def test_no_backtest_o_atleta_do_clube_com_dois_nomes_nao_e_homonimo_e_o_jogo_conta_uma_vez(tmp_path):
    """Antes "AZ" e "AZ Alkmaar" no mesmo dia pareciam duas pessoas: o elenco inteiro saía do backtest como homônimo."""
    from src.validation import backtest as BT
    from src.validation import contexts as CX

    ms = [m for i in range(4) for m in (match(10 + i, "fotmob", *FM, day=f"2026-09-{5 + 7 * i:02d}", rating=7.0),
                                        match(20 + i, "espn", *ES, day=f"2026-09-{5 + 7 * i:02d}", season="2026", rich=True))]
    g, _ = BT.load_games(base(tmp_path, ms), "2026-01-01")
    assert BT.ambiguous_cores(g) == set()
    cov = CX.coverage(g)
    assert cov["partidas"] == 4 and cov["atuacoes"] == 88 and sum(r["partidas"] for r in cov["por_competicao"]) == 4


def test_a_partida_real_vale_na_contagem_mesmo_com_atleta_que_so_a_outra_fonte_lista(tmp_path):
    from src.validation import contexts as CX

    g = EV.player_games(base(tmp_path, [match(1, "fotmob", *FM, hx=squad("Alkmaar", 10)), match(2, "espn", *ES, rich=None)]), since="2026-01-01")
    assert g["match_id"].nunique() == 2 and g["game"].nunique() == 1 and CX.coverage(g)["partidas"] == 1


def test_o_que_foi_unido_fica_a_vista_para_a_auditoria(tmp_path):
    seen = {}
    g = EV.player_games(base(tmp_path, [match(1, "fotmob", *FM), match(2, "espn", *ES, rich=True)]), since="2026-01-01", audit=seen)
    assert len(seen["antes"]) == 44 and len(g) == 22 and {"game", "squad", "src"} <= set(seen["antes"])


def test_a_sondagem_mostra_a_prova_de_cada_uniao_e_o_que_se_perdeu(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend("scripts")
    import sondagem_cobertura as SC

    es = squad("Alkmaar")[:10] + ["Leonel Alkmaar Souza"]
    ms = [match(1, "fotmob", *FM, rating=7.0), match(2, "espn", *ES, season="2026", hx=es, rich=True),
          match(3, "fotmob", *FM, day="2026-09-12", rating=7.0), match(4, "espn", *ES, day="2026-09-13", season="2026", hx=es, rich=True),
          match(5, "espn", *ES, day="2026-12-20", season="2026", hx=es, rich=True),
          match(6, "fotmob", *FM, day="2026-10-01"), match(7, "espn", *FM, day="2026-10-01", score=(5, 5), hx=squad("Alkmaar", 4) + squad("Zz", 7),
                                                          ax=squad("Yy"), rich=True)]
    seen = {}
    g = EV.player_games(base(tmp_path, ms), since="2026-01-01", audit=seen)
    text = SC.linked_md(seen["antes"], g)
    assert "(7 registros de partida → 5 partidas reais)" in text
    assert "| os dois times, metade do elenco | 1 |" in text and "| um dia de diferença, metade do elenco e mesmo placar | 1 |" in text
    assert "Recusadas com 3 ou mais atletas em comum: 1." in text
    assert "Atletas com duas grafias que viraram um nome: 1 pares de nomes, 3 atuações renomeadas. Nomes parecidos: 1" in text
    assert "leonel alkmaar souza = leonel alkmaar (AZ" in text and "Continuam com dois nomes parecidos (mesmo time e jogo): 0 pares" in text
    assert "PSV Eindhoven → PSV" in text or "PSV → PSV Eindhoven" in text
    assert "PSV" in text.split("As trocas MENOS parecidas: ")[1].splitlines()[0]
