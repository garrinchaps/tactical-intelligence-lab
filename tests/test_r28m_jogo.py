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


def test_nomes_de_competicao_e_temporada():
    from src.data_hub.comp_names import comp_key, same_competition, season_key

    assert comp_key("Champions League 2004/2005") == comp_key("UEFA Champions League") == "champions league"
    assert comp_key("UEFA Champions League Women") != "champions league"
    assert season_key("2026/2027") == season_key("2026-27") == "2026/27"
    assert same_competition(["Copa do Brasil", "Brazilian Cup", "Copa del Rey"], "Copa do Brasil") == ["Brazilian Cup", "Copa do Brasil"]


def test_tabela_sem_jogo_repetido_e_copa_sem_tabela():
    from src.ui.pages.competition import comp_format, knockout_ties, league_dedupe, standings

    m = pd.DataFrame([
        {"match_id": 1, "home_team_name": "Cruzeiro", "away_team_name": "Internacional", "home_score": 3, "away_score": 2,
         "match_date": "2026-12-03", "data_level": "RESULT"},
        {"match_id": 2, "home_team_name": "Cruzeiro", "away_team_name": "Internacional", "home_score": 3, "away_score": 2,
         "match_date": "2026-12-04", "data_level": "BOXSCORE"},
        {"match_id": 3, "home_team_name": "Internacional", "away_team_name": "Cruzeiro", "home_score": 0, "away_score": 0,
         "match_date": "2026-07-01", "data_level": "RESULT"},
    ])
    d = league_dedupe(m)
    assert len(d) == 2 and 2 in set(d["match_id"])
    t = standings(d).set_index("time")
    assert t.loc["Cruzeiro", "J"] == 2 and t.loc["Cruzeiro", "P"] == 4
    assert comp_format("Copa do Brasil") == "mata" and comp_format("Brasileirão Série A") == "liga"
    ties = knockout_ties(m.iloc[[0, 2]])
    assert len(ties) == 1 and ties[0]["classificado"] == "Cruzeiro"


def test_horario_de_brasilia():
    from src.ui.brt import brt_date, to_brt

    assert to_brt("2027-01-06 22:30") == "06/01/2027 19:30 (Brasília)"
    assert "não confirmado" in to_brt("2027-01-07 00:00")
    assert brt_date("2027-01-07T01:00Z") == "2027-01-06"


def test_rankings_fora_do_menu(monkeypatch):
    from src.ui import ai_visibility as V

    class P:
        def __init__(self, u):
            self.url_path = u

    monkeypatch.delenv("TIL_MOSTRAR_RANKINGS", raising=False)
    assert [p.url_path for p in V.main_menu([P("scout"), P("rankings")])] == ["scout"]
    monkeypatch.setenv("TIL_MOSTRAR_RANKINGS", "1")
    assert len(V.main_menu([P("scout"), P("rankings")])) == 2


def test_profundidade_pela_regra_do_usuario():
    from src.scout.engine import depth_status

    sq = pd.DataFrame([
        {"papel": "LB", "qualidade": 72, "idade": 28}, {"papel": "LB", "qualidade": 70, "idade": 29},
        {"papel": "LB", "qualidade": 68, "idade": 31},
        {"papel": "CB", "qualidade": 75, "idade": 27}, {"papel": "CB", "qualidade": 60, "idade": 19},
        {"papel": "ST", "qualidade": 78, "idade": 26}, {"papel": "ST", "qualidade": 62, "idade": 20},
        {"papel": "ST", "qualidade": 58, "idade": 19},
        {"papel": "GK", "qualidade": 70, "idade": 30},
    ])
    lb = depth_status(sq, "LB")
    assert lb["nivel"] == "profundo" and lb["prefere_jovem"]
    assert depth_status(sq, "CB")["nivel"] == "raso"
    assert depth_status(sq, "ST")["nivel"] == "profundo"          # 1 certeza + 2 jovens
    assert depth_status(sq, "GK")["nivel"] == "carente"
    assert depth_status(sq, "RB")["nivel"] == "carente" and depth_status(sq, "RB")["opcoes"] == 0


def test_club_xi_generic_positions_stay_in_sector():
    import pandas as pd
    from src.scout.club_xi import best_xi, fit
    assert fit("F", "RB") == 0.0 and fit("M", "CB") == 0.0 and fit("D", "CB") > 0.5
    r = pd.DataFrame([{"nome": "Kaio", "posicao": "F", "papel": "ST", "qualidade": 80},
                      {"nome": "Gerson", "posicao": "M", "qualidade": 78},
                      {"nome": "Z1", "posicao": "CB", "qualidade": 70}, {"nome": "Z2", "posicao": "D", "qualidade": 69},
                      {"nome": "GK", "posicao": "G", "qualidade": 70}])
    xi = best_xi(r).dropna(subset=["nome"])
    slot = dict(zip(xi["nome"], xi["slot"]))
    assert slot["Kaio"] == "ST" and slot["Gerson"] in ("DM", "CM", "AM") and slot["GK"] == "GK"


def test_club_games_no_homonym_sum():
    import pandas as pd
    from src.ui.pages.search_all import club_games
    hit = pd.DataFrame([
        {"pessoa": "vitinho", "clube": "Botafogo", "fonte": "fotmob", "jogos": 60},
        {"pessoa": "vitinho", "clube": "Botafogo", "fonte": "espn", "jogos": 55},
        {"pessoa": "vitinho", "clube": "Burnley", "fonte": "fotmob", "jogos": 40},
        {"pessoa": "vitinho", "clube": "Ituano", "fonte": "fotmob", "jogos": 900}])
    assert club_games(hit, "vitinho", "Botafogo") == 60


def test_young_high_potential_not_rejected():
    from src.scout import attributes as AT
    p = {"qualidade": 64, "potencial": 89, "idade": 19}
    v, txt = AT.verdict(AT.contract_score(p, 80))
    assert v >= 70 and txt != "Não recomendado"
    assert AT.contract_kind(p, 80) == "aposta"
    from src.ui.player_fm import _txt
    assert _txt(float("nan")) == "" and _txt("nan") == ""


def test_pick_shot_set_most_complete():
    import pandas as pd
    from src.ui.pages.match_center import pick_shot_set
    sh = pd.DataFrame({"match_id": [1, 1, 2, 2, 2, 2], "xg": [None, None, .1, .2, .3, .05]})
    assert set(pick_shot_set(sh)["match_id"]) == {2}


def test_second_division_signal():
    from src.scout.engine import _second_division
    assert _second_division("Brasileirão Série B") and _second_division("Championship")
    assert not _second_division("Brasileirão Série A") and not _second_division(float("nan"))


def test_team_stat_means_own_and_against(tmp_path):
    import sqlite3
    import pandas as pd
    from src.ui.pages.compare import team_stat_means

    class DB:
        def connect(self):
            return sqlite3.connect(tmp_path / "t.db")
    with sqlite3.connect(tmp_path / "t.db") as c:
        c.execute("CREATE TABLE match_team_stats (match_id, team_name, stat_key, value)")
        rows = []
        for mid in (1, 2, 3):
            rows += [(mid, "Cruzeiro", "shots_total", 10 + mid), (mid, "Rival", "shots_total", 5)]
        c.executemany("INSERT INTO match_team_stats VALUES (?,?,?,?)", rows)
    m = pd.DataFrame({"match_id": [3, 2, 1], "home_team_name": ["Cruzeiro", "Rival", "Cruzeiro"],
                      "away_team_name": ["Rival", "Cruzeiro", "Rival"]})
    r = team_stat_means(DB(), m, "Cruzeiro")
    assert r["jogos"] == 3 and abs(r["medias"]["shots_total"] - 12) < 1e-9 and r["medias"]["shots_total_contra"] == 5


def test_team_competitions_league_first_and_aliases():
    import pandas as pd
    from src.analytics.team_report import team_competitions
    cat = pd.DataFrame({"home_team_name": ["Cruzeiro", "Cruzeiro", "Atl", "Cruzeiro"],
                        "away_team_name": ["Atl", "Fla", "Cruzeiro", "Bahia"], "home_score": [1, 2, 0, 1],
                        "away_score": [0, 1, 0, 1], "match_date": ["2026-11-01", "2026-11-08", "2026-12-01", "2026-10-01"],
                        "competition_name": ["Brasileirão Série A", "Brasileirão Série A", "Copa do Brasil", "Brazil Serie A"],
                        "season_name": ["2026"] * 4})
    c = team_competitions(cat, ["Cruzeiro"])
    assert c[0]["formato"] == "liga" and c[0]["jogos"] == 3 and len(c) == 2


def test_fix_club_leagues_keeps_own_country():
    import json
    import pandas as pd
    from src.scout.engine import fix_club_leagues
    br = json.dumps([{"competition_name": "Brasileirão Série B", "team_name": "Fortaleza", "match_date": f"2026-0{m}-10"}
                     for m in range(1, 9)])
    co = json.dumps([{"competition_name": "Colômbia — Primera A", "team_name": "Fortaleza FC", "match_date": f"2026-0{m}-11"}
                     for m in range(1, 6)])
    u = pd.DataFrame([{"nome": "A", "clube": "Fortaleza", "clube_liga": "Brasileirão Série B", "ultimos_jogos": br},
                      {"nome": "B", "clube": "Fortaleza", "clube_liga": "Brasileirão Série B", "ultimos_jogos": br},
                      {"nome": "Batioja", "clube": "Fortaleza FC", "clube_liga": "", "ultimos_jogos": co}])
    out = fix_club_leagues(u)
    assert out.loc[2, "clube_liga"] == "Colômbia — Primera A" and out.loc[0, "clube_liga"] == "Brasileirão Série B"


def test_merge_identity_nickname_same_club_same_age():
    import pandas as pd
    from src.scout.engine import merge_identity_gaps
    u = pd.DataFrame([
        {"nome": "Pedro Luccas", "clube": "Coritiba", "papel": "GK", "idade": 22.9, "fotmob_id": 1509085,
         "minutos_12m": 2500, "transfermarkt_id": None, "valor_mercado_eur": None},
        {"nome": "Pedro Morisco", "clube": "Coritiba", "papel": "GK", "idade": 22.9, "fotmob_id": None,
         "minutos_12m": 0, "transfermarkt_id": "974488", "valor_mercado_eur": 3e6},
        {"nome": "Pedro Rangel", "clube": "Coritiba", "papel": "GK", "idade": 30.0, "fotmob_id": None,
         "minutos_12m": 0, "transfermarkt_id": "1", "valor_mercado_eur": 1e5}])
    out = merge_identity_gaps(u)
    assert len(out) == 2 and "Pedro Morisco" not in set(out["nome"])
    assert out.loc[out["nome"] == "Pedro Luccas", "valor_mercado_eur"].iloc[0] == 3e6


def test_health_groups_subtasks_and_closed_fotmob():
    from src.data_hub.health import parent_source, CLOSED_SOURCES
    assert parent_source("espn_resumos") == "espn" and parent_source("fotmob_tudo") == "fotmob"
    assert parent_source("espnx") == "espnx" and "fotmob" in CLOSED_SOURCES
