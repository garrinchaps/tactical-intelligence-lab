"""Rodada 34 — jogo com lances em que a fonte não dá o xG de nenhum chute.

O conector lê o xG "se vier". Sem ele, todas as somas davam zero e o app concluía: "marcou 3 com xG 0: finalização muito acima do esperado", "−3 gols evitados". Agora
entra o xG estimado do laboratório, o mesmo que o Wyscout já usava, e a partida avisa que é estimativa. Onde a fonte mediu algum chute, nada muda."""
import re

import pandas as pd
import pytest

from src.data_hub import service as SV
from src.data_hub.xg import estimate_xg, fill_unmeasured
from src.intelligence.lab_ai import benchmark as BM, brain as B
from src.intelligence.lab_ai.clean import clean
from tests.test_r34_fix_xg_nao_medido import ZERO


@pytest.fixture(scope="module")
def final():
    return BM._wc_final()


def blind(df):
    return df.assign(shot_statsbomb_xg=None)


def test_sem_nenhum_xg_entra_a_estimativa_e_so_nos_chutes(final):
    df, filled = blind(final[1]), fill_unmeasured(blind(final[1]))
    shot = df["type_name"].eq("Shot")
    assert filled is not df and filled.loc[shot, "shot_statsbomb_xg"].between(0, 1, inclusive="neither").all() and filled.loc[~shot, "shot_statsbomb_xg"].isna().all()
    pen = filled[shot & df["shot_type_name"].eq("Penalty")]
    assert len(pen) and pen["shot_statsbomb_xg"].eq(.76).all()
    head = filled[shot & df["shot_body_part_name"].eq("Head")].iloc[0]
    assert head["shot_statsbomb_xg"] == estimate_xg(head["x"], head["y"], is_header=True) < estimate_xg(head["x"], head["y"])
    drop = lambda d: d.drop(columns="shot_statsbomb_xg")
    pd.testing.assert_frame_equal(drop(filled), drop(df))


def test_a_estimativa_fica_perto_do_xg_oficial(final):
    meta, df = final
    play = df[df["type_name"].eq("Shot") & df["period"].le(4)]
    est = fill_unmeasured(blind(df)).loc[play.index]
    a, b = (x.groupby(play["team_name"])["shot_statsbomb_xg"].sum() for x in (play, est))
    assert a.idxmax() == b.idxmax() and (a - b).abs().max() < 1


def test_com_algum_xg_medido_nada_muda(final):
    df = final[1]
    assert fill_unmeasured(df) is df
    some = df.copy()
    some.loc[some.index[some["type_name"].eq("Shot")][1:], "shot_statsbomb_xg"] = None
    assert fill_unmeasured(some) is some
    assert fill_unmeasured(df[df["type_name"].ne("Shot")]).shape[0] and fill_unmeasured(None) is None


@pytest.mark.parametrize("source, mid", [("espn", 500_000_123), ("openplay", 11_000_000_123)])
def test_a_partida_aberta_no_app_traz_a_estimativa_e_o_aviso(final, tmp_path, source, mid):
    from src.data_hub.db import DataHubDB

    db = DataHubDB(db_path=tmp_path / "t.db", schema_path="database/schema.sql")
    with db.connect() as conn:
        conn.execute("INSERT INTO matches (match_id, match_date, competition_name, season_name, home_team_name, away_team_name, home_score, away_score, data_level, data_source)"
                     " VALUES (?,'2026-12-01','Teste','2026','Argentina','France',3,3,'EVENTS',?)", (mid, source))
    ev = blind(final[1]).assign(match_id=mid, event_id=lambda d: str(mid) + "-" + d["event_id"].astype(str))
    db.save_events(mid, ev)
    b = SV.MatchDataService(db).load(mid)
    assert b.events.loc[b.events["type_name"].eq("Shot"), "shot_statsbomb_xg"].gt(0).all()
    assert any("xG estimado" in n for n in b.notes) and b.meta["xg_estimado"] is True


def test_o_assistente_nao_fala_mais_em_xg_zero(final):
    meta, df = final
    df = fill_unmeasured(blind(df))
    for q in ("Qual time foi mais eficiente?", "O placar representa bem o que aconteceu em campo?", "Quem dominou o jogo?", "O França mereceu o resultado?",
              "Identifique um problema tático que não seja óbvio olhando apenas o placar ou as estatísticas mais comuns."):
        a = clean((B.respond(q, meta, df, {}) or {}).get("markdown", ""), q)
        assert a and not ZERO.search(a) and not re.search(r"-\d gols evitados", a), a


# ------------------------------------------------------------------------------------ consultas que somam o xG direto na base
@pytest.fixture
def base(final, tmp_path, monkeypatch):
    """A mesma final duas vezes: com o xG da fonte e, em outra data, sem o xG de nenhum chute."""
    from src.data_hub.db import DataHubDB
    from src.ui import context

    db = DataHubDB(db_path=tmp_path / "t.db", schema_path="database/schema.sql")
    for mid, day, ev in ((101, "2022-12-18", final[1]), (500_000_123, "2026-12-01", blind(final[1]))):
        with db.connect() as conn:
            conn.execute("INSERT INTO matches (match_id, match_date, competition_name, season_name, home_team_name, away_team_name, home_score, away_score, data_level,"
                         " data_source) VALUES (?,?,'Teste','2026','Argentina','France',3,3,'EVENTS','espn')", (mid, day))
        db.save_events(mid, ev.assign(match_id=mid, event_id=lambda d: str(mid) + "-" + d["event_id"].astype(str)))
    svc = SV.MatchDataService(db)
    monkeypatch.setattr(context, "get_service", lambda: svc)
    return db


def test_pagina_do_jogador_estima_e_marca_o_jogo_sem_xg(base):
    from src.ui.pages import players_search as PS

    for g in (PS.player_matches.__wrapped__("Kylian Mbappé Lottin"), PS.player_scout.__wrapped__(("Kylian Mbappé Lottin",))):
        g = g.set_index("match_id")
        assert g["xg_estimado"].to_dict() == {101: False, 500_000_123: True}
        assert g.loc[500_000_123, "xg"] == pytest.approx(g.loc[101, "xg"], abs=1) and g["xg"].gt(1).all()
    keeper = PS.player_matches.__wrapped__("Hugo Lloris").set_index("match_id")
    assert keeper["finalizacoes"].eq(0).all() and keeper["xg"].eq(0).all() and not keeper["xg_estimado"].any(), "sem chute o xG é zero de verdade"


def test_escalacao_nao_recebe_xg_zero_do_jogo_sem_medida(base):
    from src.squad import data as D

    ev = D.event_stats(base, [101, 500_000_123])
    xg = ev[ev["stat_key"].eq("xg")]
    assert set(xg["match_id"]) == {101} and xg["value"].gt(1).all()
    assert set(ev[ev["stat_key"].eq("shots_total")]["match_id"]) == {101, 500_000_123}


def test_o_texto_com_xg_avisa_que_e_estimativa():
    from src.data_hub import xg

    est = {"xg_estimado": True}
    assert xg.label("A França teve xG 2,1.", est).endswith(f"_{xg.NOTE}_")
    assert xg.label("A França teve 10 finalizações.", est) == "A França teve 10 finalizações."
    assert xg.label("A França teve xG 2,1.", {}) == xg.label("A França teve xG 2,1.", None) == "A França teve xG 2,1."
    assert not re.search(r"\d", xg.NOTE), "número no aviso passaria pela conferência como dado do jogo"
