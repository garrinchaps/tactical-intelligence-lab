"""Rodada 28v — integridade de dados: ausente ≠ zero (TIL-DATA-095), nota ausente no XI (TIL-SQUAD-098), pesos da nota
do elenco (TIL-SQUAD-099), identidade por nome (TIL-ID-100), divergências resolvidas (TIL-DATA-102) e KPIs de Dados &
Fontes (TIL-DATA-080/081). Bases sempre temporárias."""
import json

import numpy as np
import pandas as pd
import pytest

from src.data_hub.db import DataHubDB
from src.data_hub.registry import DataLevel

TEAM = "Cruzeiro"
XI = [("Goleiro", "G"), ("LatEsq", "LB"), ("Zag1", "CD-L"), ("Zag2", "CD-R"), ("LatDir", "RB"), ("Vol1", "DM"),
      ("Vol2", "CM-L"), ("Meia", "AM"), ("PontaE", "AM-L"), ("PontaD", "AM-R"), ("Centroavante", "F")]


def _games(db, stats_by_player, n=6, raw=None):
    """n jogos do Cruzeiro (ESPN) com o mesmo XI; `stats_by_player` = {nome: dict de stats}; `raw` = {nome: texto cru}."""
    recs = [{"match_id": 500_200_000 + i, "home_team_name": TEAM, "away_team_name": f"R{i}",
             "match_date": f"2026-10-{10 + i}", "home_score": 1, "away_score": 0, "competition_name": "Brasileirão",
             "season_name": "2026", "status": "FT", "data_source": "espn", "data_level": DataLevel.BOXSCORE}
            for i in range(n)]
    db.upsert_matches(recs)
    for i in range(n):
        mid = 500_200_000 + i
        lu = [{"team_name": TEAM, "player_name": p, "shirt_number": "", "position": pos, "is_starter": 1,
               "formation": "4-2-3-1", "coach": ""} for p, pos in XI]
        ps = [{"team_name": TEAM, "player_name": p, "position": "", "minutes": 90, "rating": None, "stats": s}
              for p, s in stats_by_player.items()]
        db.save_boxscore(mid, {"team_stats": [], "lineups": lu, "timeline": [], "player_stats": ps})
        for p, txt in (raw or {}).items():
            with db.connect() as c:
                c.execute("INSERT OR REPLACE INTO match_player_stats VALUES (?,?,?,?,?,?,?)",
                          (mid, TEAM, p, "", 90, None, txt))
    return [500_200_000 + i for i in range(n)]


# ------------------------------------------------------------------ TIL-DATA-095
def test_stat_state_ausente_zero_e_erro():
    from src.squad.matchday import NOT_PROVIDED, OBSERVED_NONZERO, OBSERVED_ZERO, SOURCE_ERROR, stat_state

    assert stat_state({}, "gols") == (None, NOT_PROVIDED)
    assert stat_state({"totalGoals": 0}, "gols") == (0.0, OBSERVED_ZERO)
    assert stat_state({"totalGoals": 2}, "gols") == (2.0, OBSERVED_NONZERO)
    assert stat_state({"totalGoals": None}, "gols") == (None, NOT_PROVIDED)
    assert stat_state({"totalGoals": "x"}, "gols") == (None, SOURCE_ERROR)
    assert stat_state(None, "gols") == (None, SOURCE_ERROR)
    assert stat_state({"yellow_cards": 1}, "amarelos") == (1.0, OBSERVED_NONZERO)   # chave da FotMob


def test_recent_player_stats_json_vazio_zero_e_invalido(tmp_path):
    from src.squad.matchday import recent_player_stats

    db = DataHubDB(tmp_path / "t.db")
    ids = _games(db, {"Vazio": {}, "Zerado": {"totalGoals": 0, "goalAssists": 0, "yellowCards": 0}},
                 n=2, raw={"Quebrado": "{isto não é json"})
    d = recent_player_stats(db, ids, [TEAM]).set_index("jogador")
    assert pd.isna(d.loc["Vazio", "gols"]) and pd.isna(d.loc["Vazio", "amarelos"])          # {} → não fornecido
    assert d.loc["Vazio", "jogos_com_numeros"] == 2 and d.loc["Vazio", "cob_gols"] == 0
    assert d.loc["Zerado", "gols"] == 0 and d.loc["Zerado", "cob_gols"] == 2               # zero observado
    assert pd.isna(d.loc["Zerado", "finalizacoes"])                                         # chave ausente
    assert pd.isna(d.loc["Quebrado", "gols"]) and d.loc["Quebrado", "json_invalido"] == 2  # inválido → ausente
    assert d.loc["Quebrado", "jogos_com_numeros"] == 0


def test_soma_parcial_conta_so_os_jogos_com_o_campo(tmp_path):
    from src.squad.matchday import recent_player_stats

    db = DataHubDB(tmp_path / "t.db")
    ids = _games(db, {}, n=3)
    with db.connect() as c:
        c.execute("INSERT OR REPLACE INTO match_player_stats VALUES (?,?,?,?,?,?,?)",
                  (ids[0], TEAM, "Meia", "", 90, None, json.dumps({"totalGoals": 1})))
        c.execute("INSERT OR REPLACE INTO match_player_stats VALUES (?,?,?,?,?,?,?)",
                  (ids[1], TEAM, "Meia", "", 90, None, json.dumps({"saves": 0})))
    d = recent_player_stats(db, ids, [TEAM]).set_index("jogador")
    assert d.loc["Meia", "gols"] == 1 and d.loc["Meia", "cob_gols"] == 1 and d.loc["Meia", "jogos_com_numeros"] == 2


def test_player_table_sem_cartoes_na_fonte_nao_vira_zero(tmp_path):
    from src.squad import matchday as M

    db = DataHubDB(tmp_path / "t.db")
    # a fonte publica gols e assistências, mas NÃO cartões
    _games(db, {p: {"totalGoals": 1 if p == "Centroavante" else 0, "goalAssists": 0} for p, _ in XI})
    pl = M.player_table(db, [TEAM], n=10)["jogadores"].set_index("nome")
    assert pl["amarelos"].isna().all()                       # "sem cartões" exigiria a fonte publicar cartões
    assert pl.loc["Centroavante", "gols"] == 6 and pl.loc["Zag1", "gols"] == 0
    assert pd.isna(pl.loc["Zag1", "finalizacoes"])
    info = {"jogadores": pl.reset_index(), "escalacoes": pd.DataFrame()}
    assert not any(w["tipo"] == "cartões" for w in M.sector_weaknesses(info, TEAM))


def test_player_table_sem_linha_de_numeros_e_none_e_nao_penaliza(tmp_path):
    from src.squad import matchday as M

    db = DataHubDB(tmp_path / "t.db")
    # todos com gols/assistências registrados, MENOS o PontaD (sem linha de números)
    _games(db, {p: {"totalGoals": 0, "goalAssists": 0} for p, _ in XI if p != "PontaD"})
    pl = M.player_table(db, [TEAM], n=10)["jogadores"].set_index("nome")
    assert pl.loc["PontaD", "gols"] is None or pd.isna(pl.loc["PontaD", "gols"])
    # sem registro ≠ zero: recebe a mediana do elenco (aqui 0) — nem acima nem abaixo de quem jogou igual
    assert pl.loc["PontaD", "qualidade"] == pl.loc["PontaE", "qualidade"]
    assert "sem registro na fonte" in pl.loc["PontaD", "nota_base"]
    why = M.reasons(pl.loc["PontaD"].to_dict() | {"nome": "PontaD"}, "RW", pd.DataFrame(), 6)
    assert not any("nan" in w for w in why)


def test_campo_ausente_nao_muda_a_nota_de_ninguem(tmp_path):
    from src.squad import matchday as M

    base = {p: {"totalGoals": 1 if p == "Centroavante" else 0, "goalAssists": 1 if p == "Meia" else 0} for p, _ in XI}
    with_cards = {p: dict(s, yellowCards=0) for p, s in base.items()}
    db1, db2 = DataHubDB(tmp_path / "a.db"), DataHubDB(tmp_path / "b.db")
    _games(db1, base)
    _games(db2, with_cards)
    q1 = M.player_table(db1, [TEAM], n=10)["jogadores"].set_index("nome")[["qualidade", "fase"]]
    q2 = M.player_table(db2, [TEAM], n=10)["jogadores"].set_index("nome")[["qualidade", "fase"]]
    pd.testing.assert_frame_equal(q1.sort_index(), q2.sort_index())


def test_pouca_cobertura_tira_producao_de_todos(tmp_path):
    from src.squad import matchday as M

    db = DataHubDB(tmp_path / "t.db")
    _games(db, {"Centroavante": {"totalGoals": 1, "goalAssists": 0}})     # só 1 de 11 com o dado
    pl = M.player_table(db, [TEAM], n=10)["jogadores"].set_index("nome")
    assert pl["qualidade"].nunique() == 1                    # ninguém ganha nem perde por cobertura desigual
    assert "pouca cobertura" in pl.loc["Zag1", "nota_base"]


def test_threats_nao_mostra_nan():
    from src.squad.matchday import threats

    pl = pd.DataFrame({"nome": ["A", "B"], "indisponivel": ["", ""], "gols": [3.0, np.nan],
                       "assistencias": [np.nan, 2.0], "finalizacoes": [np.nan, 4.0], "papel": ["ST", "AM"], "lado": ["", ""]})
    t = threats({"jogadores": pl})
    assert t[0] == {"nome": "A", "gols": 3, "assistencias": None, "papel": "ST", "lado": ""}
    assert t[1]["gols"] is None and t[1]["assistencias"] == 2
