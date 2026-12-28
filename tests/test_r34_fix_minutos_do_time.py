"""Rodada 34 — minutos pela súmula quando a mesma fonte escreve o time de dois jeitos no MESMO jogo.

A ESPN grava "Athletico-PR" nos números e "Athletico Paranaense" na escalação. O preenchimento procurava o par (time, atleta) exato, não achava ninguém, e o time inteiro
ficava sem minutos: o jogo sumia da carreira dos 15 atletas e nem era reconhecido como o mesmo jogo da FotMob."""
import pytest

from src.data_hub import minutes as M
from src.data_hub.db import DataHubDB

XI = [f"Titular {c}" for c in "ABCDEFGHIJK"]
BENCH = ["Reserva L", "Reserva M"]


def game(tmp_path, stats_team, lineup_team, stats_names=None, rival=("Brusque", "Brusque")):
    db = DataHubDB(db_path=tmp_path / "t.db", schema_path="database/schema.sql")
    with db.connect() as c:
        c.execute("INSERT INTO matches (match_id, match_date, competition_name, season_name, home_team_name, away_team_name, home_score, away_score, data_level, "
                  "data_source) VALUES (1, '2025-05-01', 'Copa do Brasil', '2025', ?, ?, 0, 0, 'BOXSCORE', 'espn')", (rival[0], stats_team))
        for team, names in ((lineup_team, XI + BENCH), (rival[1], [f"Rival {n}" for n in XI + BENCH])):
            for i, n in enumerate(names):
                c.execute("INSERT INTO match_lineups (match_id, team_name, player_name, is_starter) VALUES (1, ?, ?, ?)", (team, n, int(i < 11)))
        for team, names in ((stats_team, stats_names or XI + BENCH), (rival[0], [f"Rival {n}" for n in XI + BENCH])):
            for n in names:
                c.execute("INSERT INTO match_player_stats (match_id, team_name, player_name, stats_json) VALUES (1, ?, ?, '{}')", (team, n))
        c.execute("INSERT INTO match_timeline (match_id, minute, player_name, related_player, event_type) VALUES (1, 60, 'Reserva L', 'Titular A', 'Substitution')")
        M.fill_from_timeline(c)
        return {(t, n): m for t, n, m in c.execute("SELECT team_name, player_name, minutes FROM match_player_stats")}


@pytest.mark.parametrize("lineup", ["Athletico-PR", "Athletico Paranaense"])
def test_o_time_com_dois_nomes_no_mesmo_jogo_tem_minutos(tmp_path, lineup):
    m = game(tmp_path, "Athletico-PR", lineup)
    assert [m[("Athletico-PR", n)] for n in ("Titular A", "Titular B", "Reserva L", "Reserva M")] == [60, 90, 30, 0]
    assert m[("Brusque", "Rival Titular A")] == 90


def test_sem_atletas_em_comum_o_time_fica_sem_minutos(tmp_path):
    """O nome não bate e os atletas também não: não se chuta de que time são."""
    m = game(tmp_path, "Outro Time", "Athletico Paranaense", stats_names=[f"Desconhecido {i}" for i in range(12)])
    assert all(v is None for (t, _), v in m.items() if t == "Outro Time")


def test_os_dois_times_com_outro_nome(tmp_path):
    m = game(tmp_path, "Athletico-PR", "Athletico Paranaense", rival=("Brusque FC", "Brusque"))
    assert m[("Athletico-PR", "Titular B")] == 90 and m[("Brusque FC", "Rival Titular B")] == 90 and m[("Brusque FC", "Rival Reserva M")] == 0
