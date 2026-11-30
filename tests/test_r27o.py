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
    assert "80'** — Kylian Mbappé Lottin (França) · lateral" in r["markdown"]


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
