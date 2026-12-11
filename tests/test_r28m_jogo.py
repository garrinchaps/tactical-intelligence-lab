"""Rodada 28m — gols × placar (TIL-MATCH-001), "marcadores" = gols (TIL-MATCH-002), linha do tempo padronizada,
gols da ESPN com outros nomes e "escancarado" só com amostra."""
import pandas as pd

from src.data_hub.quality import canon_timeline_event, canon_timeline_frame, clean_timeline
from src.data_hub.sources import espn_core as C
from src.intelligence.lab_ai import brain as B
from src.intelligence.lab_ai import reasoning as R
from src.squad.matchups import sample_guard
from src.ui.pages.match_center import timeline_icon, timeline_text


def test_tipos_de_gol_da_espn_viram_gol():
    assert C.norm_type({"type": {"text": "Goal - Header"}}) == "Goal"
    assert C.norm_type({"type": {"text": "Goal - Free-kick"}}) == "Goal"
    it = {"type": {"text": "Penalty - Scored"}}
    assert C.norm_type(it) == "Penalty Goal" and it["penaltyKick"]
    assert C.norm_type({"type": {"text": "Penalty - Saved"}}) == "Shot On Target"
    assert C.norm_type({"type": {"text": "Weird"}, "scoringPlay": True}) == "Goal"
    assert C.norm_type({"type": {"text": "Pass"}}) == "Pass"


def test_lances_da_espn_nao_perdem_gol_de_cabeca():
    teams = {"1": "Barcelona", "2": "Man City"}
    items = [
        {"id": "1", "type": {"text": "Goal - Header"}, "team": {"$ref": "x/teams/1"}, "period": {"number": 1},
         "clock": {"value": 600, "displayValue": "10'"}, "fieldPositionX": 95, "fieldPositionY": 50,
         "participants": [{"athlete": {"$ref": "x/athletes/9"}}]},
        {"id": "2", "type": {"text": "Penalty - Scored"}, "team": {"$ref": "x/teams/1"}, "period": {"number": 2},
         "clock": {"value": 4680, "displayValue": "78'"}, "fieldPositionX": 88, "fieldPositionY": 50,
         "participants": [{"athlete": {"$ref": "x/athletes/11"}}]},
    ]
    df = C.plays_frame(items, teams, {"9": "Lewandowski", "11": "Raphinha"})
    assert list(df["type"]) == ["goal", "goal"]
    assert bool(df.iloc[1]["q_penalty"])
    shots = C.shots_rows(items, teams, {"9": "Lewandowski", "11": "Raphinha"})
    assert [s["outcome"] for s in shots] == ["Goal", "Goal"] and shots[1]["situation"] == "Penalty"


def test_linha_do_tempo_um_formato_so():
    assert canon_timeline_event("Penalty - Scored", "Raphinha converts") == ("Goal", "Penalty")
    assert canon_timeline_event("Goal - Header", "") == ("Goal", "Header")
    assert canon_timeline_event("Own Goal", "") == ("Goal", "Own Goal")
    assert canon_timeline_event("Red Card", "") == ("Card", "Red Card")
    assert canon_timeline_event("Yellow Card", "texto") == ("Card", "Yellow Card")
    assert canon_timeline_event("Card", "Red Card") == ("Card", "Red Card")
    assert canon_timeline_event("Substitution", "x") == ("Substitution", "x")
    assert clean_timeline([{"minute": 3, "event_type": "Penalty - Scored"}])[0]["event_type"] == "Goal"
    df = canon_timeline_frame(pd.DataFrame([{"event_type": "Red Card", "detail": "texto longo"}]))
    assert df.iloc[0]["event_type"] == "Card" and df.iloc[0]["detail"] == "Red Card"


def test_icone_do_vermelho_e_do_penalti():
    assert timeline_icon("Card", "Red Card") == "🟥"
    assert timeline_icon("Card", "Second Yellow card") == "🟥"
    assert timeline_icon("Card", "Yellow Card") == "🟨"
    assert timeline_icon("Goal", "Penalty") == "⚽"
    assert timeline_text("Goal", "Penalty") == "Gol de pênalti"


def _game(timeline, shots=None, box_goals=None, hs=2, as_=1):
    g = R.Game("Barcelona", "Man City", hs, as_, {})
    g.timeline = timeline
    g.shots = shots if shots is not None else pd.DataFrame()
    g.box_goals = box_goals or []
    return g


def test_gols_fecham_com_o_placar_usando_outra_fonte():
    g = _game([{"minute": 78, "team": "Barcelona", "player": "Raphinha", "type": "Goal"}],
              box_goals=[{"minute": 30, "team": "FC Barcelona", "player": "Lewandowski", "type": "Goal"},
                         {"minute": 78, "team": "Barcelona", "player": "Raphinha", "type": "Goal"},
                         {"minute": 55, "team": "Manchester City", "player": "Haaland", "type": "Goal"}])
    goals, missing = R.reconcile_goals(g)
    assert len(goals) == 3 and not missing
    assert [e["player"] for e in goals] == ["Lewandowski", "Haaland", "Raphinha"]
    md = B.h_goals(g, "quem marcou?", "Barcelona", {})
    assert "3 gol(s)" in md and "Lewandowski" in md and "INCOMPLETOS" not in md


def test_gols_incompletos_sao_ditos_nunca_inventados():
    g = _game([{"minute": 78, "team": "Barcelona", "player": "Raphinha", "type": "Goal"}])
    goals, missing = R.reconcile_goals(g)
    assert missing == {"Barcelona": 1, "Man City": 1}
    md = B.h_goals(g, "quem marcou?", "Barcelona", {})
    assert "INCOMPLETOS" in md and "1 gol(s) em" not in md and "Haaland" not in md


def test_mapa_de_chutes_completa_gols_sem_a_disputa_de_penaltis():
    shots = pd.DataFrame([{"minute": 30, "team_name": "Barcelona", "player_name": "Lewandowski", "outcome": "Goal",
                           "period": "1", "situation": "RegularPlay"},
                          {"minute": 120, "team_name": "Man City", "player_name": "X", "outcome": "Goal", "period": "5"}])
    g = _game([{"minute": 78, "team": "Barcelona", "player": "Raphinha", "type": "Goal"}], shots=shots, as_=0)
    goals, missing = R.reconcile_goals(g)
    assert len(goals) == 2 and not missing


def test_marcadores_e_pergunta_de_gols():
    for q in ("quem foram os autores dos marcadores?", "quem balançou a rede?", "quem marcou?", "quem fez os gols do jogo"):
        assert B.is_scorer_question(q), q
    for q in ("por que o barcelona fez os gols?", "qual foi o melhor jogador?"):
        assert not B.is_scorer_question(q), q


def test_escancarado_so_com_amostra():
    f = [{"nivel": "escancarado", "base": "régua"}, {"nivel": "claro", "base": ""}]
    one = sample_guard(f, 1, 12)
    assert {x["nivel"] for x in one} == {"indicio"} and "amostra pequena" in one[0]["base"]
    four = sample_guard(f, 4, 10)
    assert [x["nivel"] for x in four] == ["claro", "claro"]
    many = sample_guard(f, 8, 10)
    assert [x["nivel"] for x in many] == ["escancarado", "claro"] and not many[0].get("amostra_pequena")


def test_autosync_falha_fechado_no_site(monkeypatch):
    import src.data_hub.db as D
    from src.data_hub import autosync

    def boom():
        raise RuntimeError("x")

    monkeypatch.setattr(D, "light_memory", boom)
    monkeypatch.setenv("TIL_SITE_REPO", "dono/base")
    monkeypatch.delenv("TIL_MODO_PUBLICO", raising=False)
    assert autosync.enabled() is False
    monkeypatch.delenv("TIL_SITE_REPO")
    monkeypatch.delenv("TIL_SITE", raising=False)
    monkeypatch.delenv("TIL_POUCA_MEMORIA", raising=False)
    monkeypatch.setenv("AUTO_SYNC", "1")
    assert autosync.enabled() is True
