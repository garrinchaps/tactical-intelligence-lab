"""Rodada 34 — confrontos do pré-jogo: número que a fonte não mediu naquela partida é lacuna, não zero.

A FotMob mede xG em 69% das partidas e passes que quebram linhas em 15% (medição da rodada na base real). Somados como zero, a régua tinha ~85% de
zeros falsos em "quebra linhas": quem joga numa liga medida aparecia no topo e o plano dizia "rompe linhas com passe"."""

import json

import pandas as pd
import pytest

from src.data_hub.db import DataHubDB
from src.squad import advice as AD
from src.squad import matchups as MU


def base(tmp_path, matches):
    """`matches`: (liga, mandante, {atleta: stats}); três partidas iguais de cada, 90 minutos por atleta."""
    db = DataHubDB(tmp_path / "x.db")
    day, mid = pd.Timestamp.today().normalize() - pd.Timedelta(days=40), 0
    with db.connect() as c:
        for comp, home, players in matches:
            for k in range(6):
                mid += 1
                c.execute("INSERT INTO matches (match_id, match_date, competition_name, season_name, home_team_name, away_team_name, home_score, away_score) "
                          "VALUES (?,?,?,?,?,?,1,0)", (mid, str((day + pd.Timedelta(days=k)).date()), comp, "2026", home, f"Rival {comp}"))
                for name, stats in players.items():
                    c.execute("INSERT INTO match_player_stats (match_id, team_name, player_name, minutes, stats_json) VALUES (?,?,?,90,?)",
                              (mid, home, name, json.dumps({"dribbled_past": 0, **(stats(k) if callable(stats) else stats)})))
    return db


@pytest.fixture
def ref_path(tmp_path, monkeypatch):
    monkeypatch.setattr(MU, "REF_PATH", tmp_path / "ref.parquet")


def test_o_que_a_partida_nao_mediu_fica_vazio_e_o_zero_medido_continua_zero(tmp_path, ref_path):
    db = base(tmp_path, [("Com xG", "Time A", {"Fulano": {"xg": .3}, "Beltrano": {}}), ("Sem xG", "Time B", {"Sicrano": {}})])
    ref = MU.reference(db, force=True).set_index("player_name")
    assert ref.at["Fulano", "xg_p90"] == pytest.approx(.3) and ref.at["Beltrano", "xg_p90"] == 0      # medido: não finalizou
    assert pd.isna(ref.at["Sicrano", "xg_p90"]) and pd.isna(ref.at["Sicrano", "xg"])                  # ninguém tem xG naquele jogo
    assert ref.at["Sicrano", "drb_past_p90"] == 0 and ref["jogos"].eq(6).all() and ref["mins"].eq(540).all()


def test_por_90_divide_so_pelos_minutos_medidos(tmp_path):
    db = base(tmp_path, [("Mista", "Time A", {"Fulano": lambda k: {"xg": .4} if k < 3 else {}, "Outro": lambda k: {"xg": .1} if k < 3 else {}})])
    d = MU.team_players(db, ["Time A"]).set_index("player_name")
    assert d.at["Fulano", "xg_p90"] == pytest.approx(.4)                                               # antes 0,2: três jogos sem xG contavam como zero
    d = MU.team_players(base(tmp_path / "b", [("Rara", "Time A", {"Fulano": lambda k: {"xg": .4} if k < 1 else {}})]), ["Time A"])
    assert pd.isna(d["xg_p90"].iloc[0])                                                                # 1 jogo de 6: pouco para uma taxa


def test_a_liga_que_mede_nao_poe_todo_mundo_no_topo(tmp_path, ref_path):
    """40 atletas em liga sem o número e 40 na liga que mede: o mais fraco dos medidos não pode ser "rompe linhas com passe"."""
    db = base(tmp_path, [("Sem", "Time S", {f"Sem {i}": {} for i in range(40)}),
                         ("Mede", "Time M", {f"Mede {i}": {"line_breaking_passes": 1 + i} for i in range(40)})])
    ref = MU.reference(db, force=True)
    weak = ref[ref["player_name"] == "Mede 0"].iloc[0].to_dict()
    strong = ref[ref["player_name"] == "Mede 39"].iloc[0].to_dict()
    lines = lambda row: [x for x in AD._profile(row, ref) if x[3] == "lbp_p90"]
    assert MU._pct(ref, "lbp_p90", weak["lbp_p90"]) == 0 and not lines(weak) and lines(strong)


def test_a_regua_antiga_em_disco_nao_e_reaproveitada():
    assert MU.REF_PATH.name != "matchup_ref_v2.parquet"
