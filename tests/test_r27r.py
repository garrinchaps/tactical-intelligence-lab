"""Rodada 27r — cenários do Assistente, desenho pelos lances, plano de jogo, visitante, notas do Brasil, funções FM."""
import numpy as np
import pandas as pd
import pytest


@pytest.fixture(scope="module")
def wc():
    from src.connectors.statsbomb_connector import load_demo_events
    from src.ingestion.statsbomb_loader import StatsBombDataLoader
    from src.intelligence.lab_ai import brain as B

    raw = load_demo_events(3869685)
    if raw is None:
        pytest.skip("lances de demonstração ausentes")
    df = StatsBombDataLoader._parse_raw_events(None, raw, 3869685)
    meta = {"match_id": 3869685, "home_team_name": "Argentina", "away_team_name": "France", "home_score": 3,
            "away_score": 3, "data_source": "statsbomb"}
    g = B._game_memo(meta, df, {}, None, lambda t: {"France": "França"}.get(t, t))
    return meta, df, g


def test_formation_comes_from_events(wc):
    from src.intelligence.lab_ai import reasoning as R

    _, _, g = wc
    assert R.formation_of(g, "Argentina") == "4-3-3" and R.formation_of(g, "France") == "4-2-3-1"
    sh = R.formation_shifts(g, "France")
    assert sh[0] == (0, "4-2-3-1") and any(fm == "4-4-2" for _, fm in sh)


def test_scenarios_answer_from_events(wc):
    from src.intelligence.lab_ai import scenarios as SC

    _, _, g = wc
    assert SC.route("quem foi o jogador que mais sofreu para marcar o messi?")[0] == "h_who_marked"
    assert SC.route("se messi nao jogasse, quem seria seu substituto?")[0] == "h_replacement"
    assert SC.route("e se o camavinga fizesse marcação individual perseguindo o messi?")[0] == "h_man_marking"
    assert SC.route("qual jogador poderia entrar em campo e mudar o jogo?")[0] == "h_bench"
    assert SC.route("quem fez os gols?") is None
    md = SC.h_who_marked(g, "quem mais sofreu para marcar o messi?", "France", {})
    assert "Messi" in md and "pressionou" in md
    md = SC.h_replacement(g, "se o messi nao jogasse quem entraria", "Argentina", {})
    assert "substituto" in md and "JOGARAM" in md
    md = SC.h_man_marking(g, "camavinga perseguindo o messi", "France", {})
    assert "Camavinga" in md and "zona 14" in md and "lado esquerda" not in md
    md = SC.h_bench(g, "quem poderia entrar e mudar o jogo", "France", {})
    assert md and "fraco em finalizações" not in md.split("Otamendi")[-1][:80]


def test_shootout_head_only_when_asked_about_result(wc):
    from src.intelligence.lab_ai import brain as B

    _, _, g = wc
    assert B._shootout_head(g, "por que a argentina foi campeã?", "Argentina")
    assert B._shootout_head(g, "o que fez a frança conseguir empatar em tão pouco tempo?", "France") == ""


def test_game_plan_words_and_sections():
    from src.squad import game_plan as G

    assert G._pela("meio") == "pelo meio" and G._pela("esquerda") == "pela esquerda"
    assert G._name("****") == "" and G._name("Huguinho") == "Huguinho"
    mu = {"forcar": [{"atacante": "Neymar", "defensor": "Huguinho", "papel_atacante": "AM", "nivel": "escancarado",
                      "dimensao": "faltas", "acao": "FORÇAR: x"}],
          "proteger": [{"atacante": "Montoro", "defensor": "Gustavo Henrique", "acao": "PROTEGER: y"}],
          "evitar": [{"atacante": "Gabriel Barbosa", "defensor": "****", "acao": "EVITAR: z"}]}
    txt = G.plan_text("Santos", "Botafogo", mu)
    prot = txt.split("Sem a bola")[1].split("**⚠️")[0]
    assert "Gabriel Barbosa" not in prot and "****" not in txt and "Onde não insistir" in txt and "pela meio" not in txt


def test_visitor_can_train_but_not_sync(monkeypatch):
    from src.ui import gate

    monkeypatch.setattr(gate, "is_visitor", lambda headers=None: True)
    monkeypatch.delenv("TIL_VISITANTE_TREINA", raising=False)
    assert gate.visitor_blocked("O treino", training=True) is False
    assert gate.visitor_blocked("A sincronização") is True
    monkeypatch.setenv("TIL_VISITANTE_TREINA", "0")
    assert gate.visitor_blocked("O treino", training=True) is True


def test_brazil_bump_veteran_and_reserve():
    from src.scout.overall import brazil_bump

    u = pd.DataFrame({"clube_liga": ["Brasileirão Série A"] * 3, "minutos_12m": [3000, 3000, 800],
                      "idade": [38, 27, 30], "_fam": ["CB", "CB", "ST"]})
    q = pd.Series([74.0, 74.0, 74.0])
    out = brazil_bump(u, q)
    assert out[0] > out[1] > out[2]                         # veterano titular > titular > reserva


def test_stale_cadastro_and_transliteration():
    from src.scout.engine import drop_stale_cadastro, name_match

    u = pd.DataFrame({"nome": ["Hübschman", "Jovem", "Titular"], "transfermarkt_id": ["1", "2", "3"],
                      "minutos_12m": [0, 0, 2000], "minutos": [0, 0, 5000], "idade": [45, 19, 30],
                      "ultima_temporada": [2016, 2016, 2025]})
    r = drop_stale_cadastro(u)
    assert list(r["nome"]) == ["Jovem", "Titular"]
    assert name_match("Mykola Matviyenko", "Mykola Matvienko") and name_match("Aleksandr Sobolev", "Alexander Sobolev")
    assert not name_match("Gabriel Silva", "Gabriel Simoes")


def test_roles_engine_ranks_profiles():
    from src.scout import roles as RL

    rng = np.random.default_rng(0)
    n = 200
    u = pd.DataFrame({"papel": ["ST"] * n, "minutos_12m": [2000] * n,
                      "xg_p90": rng.uniform(0, .8, n), "shots_on_target_p90": rng.uniform(0, 2, n),
                      "goals_p90": rng.uniform(0, .8, n), "touches_opp_box_p90": rng.uniform(0, 8, n),
                      "xa_p90": rng.uniform(0, .4, n), "chances_created_p90": rng.uniform(0, 3, n),
                      "aerials_won_p90": rng.uniform(0, 6, n), "was_fouled_p90": rng.uniform(0, 3, n)})
    refs = RL.reference(u)
    poacher = {"xg_p90": .79, "shots_on_target_p90": 1.9, "goals_p90": .78, "touches_opp_box_p90": 7.9,
               "xa_p90": .02, "chances_created_p90": .2, "aerials_won_p90": 1, "was_fouled_p90": .5}
    best = RL.best_roles(poacher, "ST", refs, 2500, 80, k=3, neighbors=False)
    assert best[0]["funcao"] in ("p", "af")
    f9 = RL.fit(poacher, refs["ST"], "f9", 2500, 80)
    assert f9["encaixe"] < best[0]["encaixe"] and abs(best[0]["rendimento_estimado"] - 80) <= 5
    m = RL.metrics_from_fotmob({"xg": .5, "totalShots": 3}, {"accurate_passes": 30, "accurate_passes_total": 40})
    assert m["xg_p90"] == .5 and m["pass_accuracy_pct"] == 75.0


def test_catalog_filtered_matches_sql():
    from src.data_hub.db import DataHubDB

    db = DataHubDB()
    w = "(data_level IN ('EVENTS','BOXSCORE','SIMULATED','UPLOAD')) AND data_level NOT IN ('SIMULATED', 'UPLOAD')"
    a, b = db.catalog(w), db.catalog_filtered(w)
    assert sorted(a["match_id"]) == sorted(b["match_id"])


def test_sem_dados_reasons():
    from src.tools.sem_dados import diagnose

    u = pd.DataFrame({"nome": ["Dodô", "Nino"], "clube": ["Fiorentina", "Zenit St Petersburg"], "minutos_12m": [2700, 2200],
                      "idade": [np.nan, np.nan], "nacionalidade": [None, None], "valor_mercado_eur": [np.nan, np.nan],
                      "fotmob_id": [1.0, np.nan], "clube_liga": ["Serie A", "Premier Liga"]})
    ro = pd.DataFrame({"player_id": [1], "player_name": ["Dodô"], "team": ["Fiorentina"]})
    tm = pd.DataFrame({"nome": ["Dodô", "Nino"], "clube": ["ACF Fiorentina", "Fluminense"]})
    out = diagnose(u, ro, tm).set_index("jogador")
    assert "MESMO clube" in out.loc["Dodô", "motivos"]
    assert "não está baixado" in out.loc["Nino", "motivo_principal"] and "outro clube" in out.loc["Nino", "motivos"]
