"""Rodada 34 — o clube que cada fonte escreve de um jeito ("Athletic" na ESPN, "Athletic Club MG" na FotMob) é o mesmo clube, com a prova das mesmas partidas.

Sem isso, a regra "a liga vem dos jogos pelo próprio clube" não reconhecia nenhum jogo do clube, e o atleta ficava sem liga (−13 a −15 na nota)."""
import json

import pandas as pd
import pytest

from src.data_hub.db import DataHubDB
from src.scout import engine as E

SQUAD = [f"{a} Moura" for a in "Abel Bento Caio Davi Enzo Fabio Gil Heitor Igor Joao Kaua Luan Marcos Nilo".split()]
DAY = lambda i: (pd.Timestamp.today().normalize() - pd.Timedelta(days=7 * i)).date().isoformat()


@pytest.fixture
def history(tmp_path):
    """Seis partidas da Série B, cada uma nas duas fontes com o clube escrito de dois jeitos."""
    db = DataHubDB(db_path=tmp_path / "t.db", schema_path="database/schema.sql")
    with db.connect() as c:
        for i in range(6):
            for mid, source, home in ((5000 + i, "espn", "Athletic"), (12000 + i, "fotmob", "Athletic Club MG")):
                c.execute("INSERT INTO matches (match_id, match_date, competition_name, season_name, home_team_name, away_team_name, home_score, away_score, "
                          "data_level, data_source) VALUES (?, ?, 'Brasileirão Série B', '2026', ?, ?, 1, 0, 'BOXSCORE', ?)", (mid, DAY(i), home, f"Rival {i}", source))
                for team, names in ((home, SQUAD), (f"Rival {i}", [f"Rival {i} {n}" for n in SQUAD])):
                    for j, n in enumerate(names):
                        js = {"fotmob_id": 100 * (i + 1 if team != home else 0) + j, "goals": 0} if source == "fotmob" else {"goals": 0}
                        c.execute("INSERT INTO match_player_stats (match_id, team_name, player_name, position, minutes, stats_json) VALUES (?, ?, ?, 'M', 90, ?)",
                                  (mid, team, n, json.dumps(js)))
    return E.load_player_history(db)


def test_o_historico_guarda_as_grafias_do_clube_de_hoje(history):
    r = history[history["core_nome"].eq("abel moura")].iloc[0]
    assert set(r["grafias_time"].split("|")) == {"athletic", "athletic mg"}
    assert history.loc[history["ultimo_time"].eq("Rival 0"), "grafias_time"].unique().tolist() == ["rival 0"]


def rows(club, spellings, team="Athletic", comp="Brasileirão Série B", n=2):
    games = json.dumps([{"match_date": DAY(i), "team_name": team, "competition_name": comp} for i in range(6)])
    return pd.DataFrame([{"nome": f"Atleta {i}", "_core": f"atleta {i}", "clube": club, "clube_liga": "", "clube_pais": None, "ultimo_time": team, "grafias_time": spellings,
                          "ultima_competicao": comp, "ultimos_jogos": games, "qualidade": 60.0, "papel": "CM", "clube_observado": False} for i in range(n)])


def league(u, evals=None):
    return E.fix_club_leagues(E.canonical_clubs(E.merge_rankings(u, evals)))["clube_liga"].fillna("").tolist()


def test_o_atleta_do_clube_com_dois_nomes_tem_liga():
    assert league(rows("Athletic Club MG", "athletic|athletic mg")) == ["Brasileirão Série B"] * 2


def test_a_liga_da_temporada_atual_reconhece_o_clube_com_dois_nomes():
    assert E.current_season_leagues(rows("Atlético-GO", "atletico go|atletico goianiense", team="Atlético Goianiense")) == {"atletico go": "Brasileirão Série B"}


def test_sem_a_prova_das_partidas_o_nome_parecido_nao_basta():
    assert league(rows("Athletic Club MG", "athletic")) == ["", ""]
    assert E.current_season_leagues(rows("Athletic Club MG", "athletic")) == {}


def test_quem_trocou_de_clube_nao_ganha_a_liga_do_antigo():
    """As grafias são do clube dos JOGOS (Pisa); o clube de hoje é outro."""
    assert league(rows("Ferencvárosi TC", "pisa|pisa sc", team="Pisa", comp="Serie A")) == ["", ""]


def test_homonimos_nao_se_misturam():
    """"Athletic" também é o Athletic Bilbao: os jogos dele não entram na conta do Athletic Club MG."""
    u = pd.concat([rows("Athletic Club MG", "athletic|athletic mg"), rows("Athletic Club", "athletic", team="Athletic Club", comp="La Liga")], ignore_index=True)
    assert E.current_season_leagues(u)["athletic mg"] == "Brasileirão Série B"
