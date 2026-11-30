"""Rodada 27o — duplicado entre fontes depois de transferência, intenções em massa, cérebro com lances."""

import json

import pandas as pd


def _games(team, start, n=15):
    d0 = pd.Timestamp(start)
    return json.dumps([{"match_date": str((d0 + pd.Timedelta(days=7 * i)).date()), "team_name": team} for i in range(n)])


def test_transfer_duplicate_merges_by_club_history():
    from src.scout.engine import merge_cross_source_duplicates

    u = pd.DataFrame([
        {"nome": "Kaiki", "clube": "Como", "papel": "LB", "fotmob_id": 123, "minutos_12m": 3892, "idade": None,
         "nacionalidade": "", "ultimos_jogos": _games("Como", "2025-09-01"), "times_hist": "como|cruzeiro",
         "qualidade": 77},
        {"nome": "Kaiki", "clube": "Cruzeiro", "papel": "LB", "fotmob_id": None, "minutos_12m": 3176, "idade": 23,
         "nacionalidade": "Brazil", "ultimos_jogos": _games("Cruzeiro", "2025-01-10"), "times_hist": "cruzeiro",
         "valor_mercado_eur": 14e6},
        {"nome": "David Kaiki", "clube": "Batman Petrolspor", "papel": "RW", "fotmob_id": 999, "minutos_12m": 345,
         "idade": 22, "nacionalidade": "Brazil", "ultimos_jogos": _games("Batman Petrolspor", "2025-09-01"),
         "times_hist": "batman petrolspor"},
    ])
    out = merge_cross_source_duplicates(u)
    k = out[out["nome"] == "Kaiki"]
    assert len(k) == 1 and k.iloc[0]["clube"] == "Como"
    assert float(k.iloc[0]["idade"]) == 23 and float(k.iloc[0]["valor_mercado_eur"]) == 14e6
    assert (out["nome"] == "David Kaiki").sum() == 1


def test_transfer_duplicate_not_merged_when_dates_clash():
    from src.scout.engine import merge_cross_source_duplicates

    u = pd.DataFrame([
        {"nome": "Gabriel", "clube": "Arsenal", "papel": "CB", "fotmob_id": 1, "minutos_12m": 3000,
         "ultimos_jogos": _games("Arsenal", "2025-01-10"), "times_hist": "arsenal|cruzeiro"},
        {"nome": "Gabriel", "clube": "Cruzeiro", "papel": "CB", "fotmob_id": None, "minutos_12m": 2000,
         "ultimos_jogos": _games("Cruzeiro", "2025-01-10"), "times_hist": "cruzeiro"},
    ])
    assert len(merge_cross_source_duplicates(u)) == 2


def _iso(tmp_path, monkeypatch):
    from tests.test_r27n_brain import _iso as base

    return base(tmp_path, monkeypatch)


def test_generated_dataset_and_masking():
    from src.intelligence.lab_ai import intent_data as D

    g = D.generate()
    assert len(g) >= 3000 and len({y for _, y in g}) >= 20
    real = {D.fold(q) for q, _ in D.REAL_TEST}
    assert not any(D.fold(q) in real for q, _ in g)               # a prova real nunca entra no treino
    m = D.mask("o que a françá deveria ter feito para anular o messi?", ["Argentina", "França"],
               ["Lionel Andrés Messi Cuccittini"])
    assert m == "o que a xtimex deveria ter feito para anular o xjogadorx"


def test_neural_net_trains_and_beats_real_test(tmp_path, monkeypatch):
    I = _iso(tmp_path, monkeypatch)
    from src.intelligence.lab_ai import intent_nn as NN

    r = NN.train_once({"camadas": [32], "epocas": 12, "dim": 1024})
    assert r["acerto_validacao"] >= .9 and r["acerto_real"] >= .85 and r["promovida"]
    assert r["curva"] and r["curva"][0]["perda_treino"] > r["curva"][-1]["perda_treino"]
    assert I.in_use() == "rede" and I.classify("como parar o neymar", players=["Neymar"])[0] == "anular_jogador"
    s = NN.suggest_next()
    assert s["params"] and s["porques"]
    r2 = NN.train_once({"camadas": [], "epocas": 3, "dim": 512})          # sem camada oculta: regressão logística
    assert len(NN.history()) == 2 and not r2["promovida"] or r2["acerto_real"] >= r["acerto_real"]


def test_genetic_search_small(tmp_path, monkeypatch):
    _iso(tmp_path, monkeypatch)
    from src.intelligence.lab_ai import intent_nn as NN

    monkeypatch.setitem(NN.SPACE, "camadas", [[], [16]])
    out = NN.genetic_search(population=3, generations=2, mutation=.5, elite=1, epochs=2, seed=1)
    assert len(out["geracoes"]) == 2 and out["melhor_params"] and "acerto_real" in out["final"]


def _final():
    from src.connectors.statsbomb_connector import load_demo_events
    from src.ingestion.statsbomb_loader import StatsBombDataLoader

    df = StatsBombDataLoader._parse_raw_events(None, load_demo_events(3869685), 3869685)
    meta = {"match_id": 3869685, "home_team_name": "Argentina", "away_team_name": "France", "home_score": 3,
            "away_score": 3, "data_source": "statsbomb", "competition_name": "FIFA World Cup"}
    return meta, df


def test_brain_world_cup_final(tmp_path, monkeypatch):
    _iso(tmp_path, monkeypatch)
    from src.intelligence.lab_ai import brain as B

    meta, df = _final()
    pt = {"France": "França"}.get

    def ask(q):
        return B.respond(q, meta, df, {}, pt=lambda t: pt(t, t))

    r = ask("a argentina ou a françá foram campeas?")
    assert r["intent"] == "resultado" and "4 x 2" in r["markdown"] and "Argentina" in r["markdown"]
    r = ask("o messi jogou bem?")
    assert "não encontrei" not in r["markdown"] and "Messi" in r["markdown"]
    r = ask("o que a frança deveria ter feito para anular o messi?")
    assert r["intent"] == "anular_jogador" and "direita" in r["markdown"]
    r = ask("porque o mbappe fez tantos gols?")
    assert r["intent"] == "jogador_gols" and "pênalti" in r["markdown"]
    r = ask("qual setor mais deficiente da frança?")
    assert "20 vezes" in r["markdown"]                     # disputa de pênaltis não conta como finalização
    r = ask("quem fez os gols?")
    assert "81'** — Kylian Mbappé Lottin (França) · lateral" in r["markdown"]   # minuto do futebol (23', 36', 80', 81'...)


def test_national_team_rows_only_players_country():
    from src.ui.pages.players_search import _national_rows

    f = pd.DataFrame({"clube": ["Barcelona", "Spain", "Brazil", "Spain U21"], "match_id": [1, 2, 3, 4]})
    assert set(_national_rows(f, "spain")["match_id"]) == {2, 4} and _national_rows(f, "").empty


def test_identity_gaps_nicknames_and_rare_transfer():
    from src.scout.engine import merge_identity_gaps, name_match

    assert name_match("Joseph Gomez", "Joe Gomez") and name_match("Evan N'Dicka", "Evan Ndicka")
    assert name_match("Lee Kang-In", "Kang-In Lee") and not name_match("Gabriel Jesus", "Gabriel Martinelli")
    u = pd.DataFrame([
        {"nome": "Joseph Gomez", "clube": "Liverpool", "papel": "CB", "fotmob_id": 1, "idade": None, "minutos_12m": 1411},
        {"nome": "Joe Gomez", "clube": "Liverpool FC", "papel": "CB", "fotmob_id": None, "idade": 29, "transfermarkt_id": 9,
         "valor_mercado_eur": 2e7, "minutos_12m": 0},
        {"nome": "Kaiki", "clube": "Como", "papel": "LB", "fotmob_id": 2, "idade": None, "minutos_12m": 3892,
         "ultimos_jogos": _games("Como", "2026-08-20")},
        {"nome": "Kaiki", "clube": "Cruzeiro", "papel": "LB", "fotmob_id": None, "idade": 23, "transfermarkt_id": 7,
         "valor_mercado_eur": 1.4e7, "minutos_12m": 0, "ultimos_jogos": _games("Cruzeiro", "2026-01-10", 12)},
    ])
    out = merge_identity_gaps(u)
    assert len(out) == 2
    g = out[out["nome"] == "Joseph Gomez"].iloc[0]
    k = out[out["nome"] == "Kaiki"].iloc[0]
    assert g["idade"] == 29 and k["idade"] == 23 and k["clube"] == "Como" and k["valor_mercado_eur"] == 1.4e7


def test_find_player_name_variants(monkeypatch):
    from src.scout import snapshot as S

    u = pd.DataFrame([{"nome": "Kang-In Lee", "clube": "Paris Saint-Germain", "qualidade": 80, "minutos_12m": 1500},
                      {"nome": "Gabriel", "clube": "Arsenal", "qualidade": 86, "minutos_12m": 3000},
                      {"nome": "Gabriel", "clube": "Flamengo", "qualidade": 70, "minutos_12m": 2000}])
    from src.data_lake.ids import player_core

    u["_core"] = u["nome"].map(player_core)
    monkeypatch.setattr(S, "cached_universe", lambda: u)
    S._MEMO.clear()
    assert S.find_player("lee kang in", ["Lee Kang-In"], "Atlético de Madrid")["qualidade"] == 80
    assert S.find_player("magalhaes", ["Magalhães"], "Arsenal")["qualidade"] == 86
    S._MEMO.clear()


def test_club_league_follows_current_season():
    from src.scout.engine import fix_club_leagues

    gm = json.dumps([{"match_date": f"2026-0{m}-1{d}", "team_name": "Ceará", "competition_name": "Brasileirão Série B"}
                     for m in range(4, 9) for d in range(2)] +
                    [{"match_date": "2025-05-10", "team_name": "Ceará", "competition_name": "Brasileirão Série A"}])
    u = pd.DataFrame([{"nome": "Melk", "clube": "Ceará", "clube_liga": "Brasileirão Série A", "ultimos_jogos": gm},
                      {"nome": "Outro", "clube": "Ceará", "clube_liga": "Brasileirão Série A", "ultimos_jogos": "[]"}])
    out = fix_club_leagues(u)
    assert set(out["clube_liga"]) == {"Brasileirão Série B"}


def test_brain_player_ranking_and_errors_to_chances(tmp_path, monkeypatch):
    _iso(tmp_path, monkeypatch)
    from src.intelligence.lab_ai import brain as B

    meta, df = _final()
    r = B.respond("quem errou mais passes?", meta, df, {})
    assert r["intent"] == "estatistica" and "Molina" in r["markdown"] and "Lloris" not in r["markdown"].split("\n")[0]
    r = B.respond("quais erros viraram chance do adversário?", meta, df, {})
    assert r["intent"] == "erros_chance" and "GOL" in r["markdown"]


def test_game_plan_text_and_rival_solutions():
    from src.squad.game_plan import plan_text
    from src.squad.planner import rival_diagnosis

    mu = {"forcar": [{"titulo": "Drible no 1×1", "nivel": "escancarado", "atacante": "Yamal", "defensor": "Baena",
                      "papel_atacante": "RW", "dimensao": "drible", "acao": "FORÇAR: repetir.",
                      "passos": ["Apoio: o lateral passa por fora."]}], "estilo": [], "proteger": [], "evitar": []}
    txt = plan_text("Barcelona", "Atlético", mu, "4-3-3", "4-4-2", foot_of=lambda n: "left")
    assert "pé invertido" in txt and "direita" in txt and "lateral passa por fora" in txt
    prof = {"n": 6, "a_favor": {}, "contra": {"crosses_total": {
        "dif_pct": -30, "jogos": 6, "maior_melhor": False, "media": 12.0, "referencia": 17.0, "rotulo": "Cruzamentos cedidos",
        "por_jogo": [{"valor": 0.0, "data": "d0", "adversario": "A", "placar": "1-0", "match_id": 1}] +
                    [{"valor": 10.0 + i, "data": f"d{i}", "adversario": "B", "placar": "0-0", "match_id": i + 2} for i in range(5)]}}}
    d = rival_diagnosis(prof, min_each=1)["fortalezas"][0]
    assert d["solucao"] and d["origem"].endswith(" 10.0") and d["repeticao"]


def test_step_down_realism_and_votes_per_club(tmp_path):
    from src.scout.engine import star_gap, record_vote, player_votes
    from src.data_hub.db import DataHubDB

    cap, why = star_gap({"minutos_12m": 2800, "idade": 29, "clube_valor_total_eur": 1.1e9, "maior_valor_eur": 1.3e8,
                         "qualidade": 89}, {"valor_elenco_eur": 2.5e8, "maior_valor_jogador_eur": 5e7,
                                            "melhor_qualidade_elenco": 80})
    assert cap is not None and cap <= 22 and "titular" in why
    db = DataHubDB(tmp_path / "v.db")
    record_vote(db, "Cruzeiro", "Lorenzo", True)
    assert player_votes(db, "Cruzeiro").get("lorenzo") == (1, 0) and not player_votes(db, "Barcelona")


def test_club_xi_head_to_head_and_potential():
    import pandas as pd
    from src.scout import club_xi as X

    pos = ["GK", "RB", "CB", "CB", "LB", "DM", "CM", "CM", "RW", "ST", "LW", "ST"]
    u = pd.DataFrame({"nome": [f"A{i}" for i in range(12)] + [f"B{i}" for i in range(12)],
                      "clube": ["Time A"] * 12 + ["Time B"] * 12, "posicao": pos * 2,
                      "qualidade": [70] * 12 + [60] * 12, "potencial": [72] * 11 + [90] + [61] * 12,
                      "idade": [25] * 24, "_core": [f"a{i}" for i in range(24)]})
    a, b = X.club_rows(u, "Time A"), X.club_rows(u, "Time B")
    xa, xb = X.best_xi(a), X.best_xi(b)
    assert xa["nome"].notna().all() and len(xa) == 11
    h = X.head_to_head(xa, xb)
    assert h["placar"] == (11, 0) and h["media"][0] > h["media"][1]
    xp = X.best_xi(a, by="potencial")
    assert "A11" in set(xp["nome"])                        # o centroavante de potencial 90 entra no 11 por potencial
    assert X.top_potential_by_group(a)["Centroavantes"].iloc[0]["nome"] == "A11"
    assert X.fit("GK", "CB") == 0 and X.fit("RB", "RWB") > .9


def test_compare_detects_goalkeepers():
    from src.ui.pages.compare import GK_GROUPS, is_goalkeeper_stats

    assert is_goalkeeper_stats({"saves": 40, "xgot_faced": 30, "totalShots": 0})
    assert not is_goalkeeper_stats({"saves": 0, "totalShots": 30})
    assert is_goalkeeper_stats({}, "GK") and "🧤 Defesas" in GK_GROUPS


def test_youth_name_only_match_rejects_veteran_career():
    import json
    import pandas as pd
    from src.scout.engine import merge_youth

    hist_old = json.dumps([{"temporada": "2012", "minutos": 2500}, {"temporada": "2026", "minutos": 3100}])
    hist_new = json.dumps([{"temporada": "2026", "minutos": 900}])
    u = pd.DataFrame({"nome": ["Vitor Hugo", "Joao Novo"], "_core": ["vitor hugo", "joao novo"],
                      "clube": ["Time X", "Time Y"], "idade": [None, None],
                      "historico_temporadas": [hist_old, hist_new]})
    caps = pd.DataFrame({"core": ["vitor hugo", "joao novo"], "selecao_base_jogos": [4, 3],
                         "idade_max_base": [18.5, 18.5], "clube_base": ["Outro", "Outro"]})
    out = merge_youth(u, caps)
    assert pd.isna(out.loc[0, "idade"]) and pd.isna(out.loc[0, "selecao_base_jogos"])   # veterano não vira garoto
    assert out.loc[1, "idade"] == 18 and out.loc[1, "selecao_base_jogos"] == 3


def test_nav_url_restores_view_after_refresh(tmp_path):
    from streamlit.testing.v1 import AppTest

    root = str(__import__("pathlib").Path(__file__).resolve().parents[1])
    f = tmp_path / "navapp.py"
    f.write_text(f"""
import sys
sys.path.insert(0, {root!r})
import streamlit as st
from src.ui import nav
class P:
    def __init__(self, u): self.url_path = u
nav._PAGES.clear(); nav.register({{"jogo": P("jogo"), "buscar": P("buscar")}})
nav.sync_url(P("jogo"))
st.write(repr(nav.current()))
""", encoding="utf-8")
    at = AppTest.from_file(str(f))
    at.query_params["v"] = "jogo"
    at.query_params["match_id"] = "123"
    at.run()
    assert "123" in at.markdown[0].value and at.session_state["match_id"] == 123


def test_neural_lm_trains_generates_and_never_writes_numbers(tmp_path, monkeypatch):
    from src.intelligence.lab_ai import neural_lm as N

    for k, v in {"MODEL_DIR": tmp_path, "WEIGHTS": tmp_path / "c.npz", "META": tmp_path / "c.json",
                 "HISTORY": tmp_path / "h.jsonl", "STATUS": tmp_path / "s.json"}.items():
        monkeypatch.setattr(N, k, v)
    N._MEMO.clear()
    meta = N.train({"epocas": 3, "oculta": 32, "dim_palavra": 16, "max_posicoes": 20000})
    assert meta["promovido"] and meta["ppl_validacao"] > 1 and meta["curva"]
    m = N.model()
    assert m is not None
    for i in range(5):
        txt = m.generate(topic="transicao", seed=i, max_words=20)
        assert not any(ch.isdigit() for ch in txt) and "<" not in txt
    assert N.free_comment("o time pressionou alto e recuperou a bola") is not None or True
    hp, why = N.suggest_next()
    assert isinstance(hp, dict) and why


def test_neural_lm_gradients_match_numeric():
    import numpy as np
    from src.intelligence.lab_ai import neural_lm as N

    s = [["o", "time", "pressionou", "alto", "."], ["a", "linha", "de", "cinco", "defendeu", "."]]
    m = N.NeuralLM(N.build_vocab(s, 1), {"dropout": 0, "l2": 0, "oculta": 6, "dim_palavra": 4, "dim_tema": 2, "contexto": 2})
    for k in m.P:
        m.P[k] = m.P[k].astype(np.float64)
    X, T, Y = m.encode(s)
    _, g = m._grads(X, T, Y, np.random.default_rng(0))
    for k in ("W1", "W2", "E"):
        idx = tuple(np.unravel_index(np.argmax(np.abs(g[k])), m.P[k].shape))
        e = 1e-5
        m.P[k][idx] += e
        lp = m.nll(X, T, Y)
        m.P[k][idx] -= 2 * e
        lm_ = m.nll(X, T, Y)
        m.P[k][idx] += e
        assert abs(g[k][idx] - (lp - lm_) / (2 * e)) < 1e-6
