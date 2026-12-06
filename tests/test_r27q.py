"""Rodada 27q — identidade (homônimos), Série B, liga do clube, profundidade, Assistente (pênaltis, banco, temas)."""
import json

import numpy as np
import pandas as pd
import pytest


def test_club_like_city_qualifiers_without_merging_homonyms():
    from src.data_lake.ids import team_core
    from src.scout.engine import _club_like

    same = [("Zenit", "Zenit St. Petersburg"), ("Zenit", "FC Zenit Saint Petersburg"), ("CSKA Moscow", "PFK CSKA Moskva"),
            ("Marseille", "Olympique Marseille"), ("Real Betis", "Real Betis Balompié")]
    diff = [("Santos", "Santos Laguna"), ("Nacional", "Atlético Nacional"), ("Lokomotiv Moscow", "Lokomotiv Plovdiv"),
            ("Inter", "Inter Miami"), ("Botafogo", "Botafogo-SP"), ("Atlético", "Atlético Mineiro")]
    for a, b in same:
        assert _club_like(team_core(a), team_core(b)), (a, b)
    for a, b in diff:
        assert not _club_like(team_core(a), team_core(b)), (a, b)


def _hist(years, mins=2500):
    return json.dumps([{"temporada": str(y), "minutos": mins} for y in years])


def test_identity_sanity_separates_homonyms_and_keeps_real_prodigies():
    from src.scout.engine import identity_sanity

    games = json.dumps([{"match_date": "2026-10-01", "team_name": "América-MG"}])
    u = pd.DataFrame([
        # zagueiro veterano com a idade de um homônimo de 18 anos
        dict(nome="Vitor Hugo", clube="Goiás", idade=18.2, valor_mercado_eur=5e5, transfermarkt_id="1",
             historico_temporadas=_hist(range(2021, 2026)), minutos_12m=3162, clube_tm="Goiás", nacionalidade="Brazil",
             ultimos_jogos="[]", times_hist="goias", nascimento_fm="1991-05-20"),
        # lateral do América-MG com cadastro do Emerson Palmieri
        dict(nome="Emerson", clube="América-MG", idade=32, valor_mercado_eur=9e6, transfermarkt_id="2",
             historico_temporadas=_hist([2025], 1200), minutos_12m=2000, clube_tm="Olympique Marseille",
             nacionalidade="Italy", nacionalidade_fm="Brazil", ultimos_jogos=games, times_hist="america mineiro",
             clube_liga="Brasileirão Série B"),
        # prodígio real: estreou aos 16
        dict(nome="Yamal", clube="Barcelona", idade=19.3, valor_mercado_eur=2e8, transfermarkt_id="3",
             historico_temporadas=json.dumps([{"temporada": "2023/2024", "minutos": 2500}]), minutos_12m=3000,
             clube_tm="FC Barcelona", nacionalidade="Spain", ultimos_jogos="[]", times_hist="barcelona"),
        # transferência: cadastro ainda no clube anterior, que aparece nos jogos
        dict(nome="Zé Lucas", clube="Cruzeiro", idade=18.5, valor_mercado_eur=8e6, transfermarkt_id="4",
             historico_temporadas=_hist([2025], 1200), minutos_12m=2000, clube_tm="Sport Recife",
             nacionalidade="Brazil", nacionalidade_fm="Brazil", ultimos_jogos="[]", times_hist="cruzeiro|sport recife"),
    ])
    clubs = pd.DataFrame({"nome": ["Olympique Marseille", "Goiás"], "pais": ["France", "Brazil"]})
    r = identity_sanity(u, clubs)
    vet = r[(r["nome"] == "Vitor Hugo") & (r["minutos_12m"] > 0)].iloc[0]
    assert vet["idade"] > 30 and pd.isna(vet["valor_mercado_eur"]) and vet["identidade_conflito"]
    young = r[(r["nome"] == "Vitor Hugo") & (r["minutos_12m"] == 0)].iloc[0]
    assert young["idade"] == pytest.approx(18.2) and young["pid"] == "tm:1"       # o cadastro não se perde
    em = r[(r["nome"] == "Emerson") & (r["clube"] == "América-MG")].iloc[0]
    assert pd.isna(em["idade"]) and em["nacionalidade"] == "Brazil"
    assert r[r["nome"] == "Yamal"].iloc[0]["valor_mercado_eur"] == 2e8
    assert r[r["nome"] == "Zé Lucas"].iloc[0]["valor_mercado_eur"] == 8e6
    assert len(r) == 6


def test_league_band_fixes_inverted_serie_b():
    from src.scout.overall import league_band

    n = 30
    u = pd.DataFrame({"clube_liga": ["Brasileirão Série B"] * n, "minutos_12m": [2500] * 20 + [300] * 10,
                      "qualidade": [46] * 20 + [68] * 10})
    s = pd.Series(list(np.linspace(-2, 1, 20)) + [0.0] * 10)
    comps = pd.DataFrame({"_zR": [np.nan] * n, "R": [np.nan] * n, "L": [52.0] * n})
    q = league_band(u, comps, s)["qualidade"]
    assert q.iloc[:20].is_monotonic_increasing and q.iloc[19] >= 70           # o melhor titular sobe
    assert q.iloc[20:].max() <= q.iloc[:20].median() + 2                       # quem jogou pouco não passa os titulares
    # quem tem valor de mercado fica como estava
    comps2 = comps.assign(_zR=0.5)
    assert (league_band(u, comps2, s)["qualidade"] == u["qualidade"]).all()


def test_claimed_league_must_appear_in_club_games():
    from src.scout.engine import fix_club_leagues

    g = json.dumps([{"match_date": f"2026-0{m}-1{d}", "team_name": "Barra FC", "competition_name": c}
                    for m, c in ((1, "Catarinense"), (2, "Catarinense"), (3, "Série D")) for d in range(3)])
    u = pd.DataFrame({"nome": ["A", "B"], "clube": ["Barra FC", "Barra FC"],
                      "clube_liga": ["Brasileirão Série B", "Brasileirão Série B"], "ultimos_jogos": [g, g]})
    assert "Série B" not in set(fix_club_leagues(u)["clube_liga"])


def test_depth_counts_wingbacks_and_improvised():
    from src.ui.plan_board import depth_rows

    r = pd.DataFrame({"nome": ["Lorenzo", "Kaiki", "Matheus Pereira", "Wanderson"],
                      "papel": ["LWB", "LB", "AM", "LM"], "qualidade": [68, 70, 80, 72]})
    rows = {d["role"]: d for d in depth_rows(r)}
    lb = [p["nome"] for p in rows["LB"]["players"]]
    assert {"Lorenzo", "Kaiki"} <= set(lb) and not any("só uma opção" in w for w in rows["LB"]["atencao"])
    lw = rows["LW"]["players"]
    assert lw[0]["nome"] == "Wanderson"                      # meia-esquerda conta como ponta
    assert any(p.get("_improvisado") for p in rows["LW"]["players"])


@pytest.fixture(scope="module")
def wc_final():
    from src.connectors.statsbomb_connector import load_demo_events
    from src.ingestion.statsbomb_loader import StatsBombDataLoader

    raw = load_demo_events(3869685)
    if raw is None:
        pytest.skip("lances de demonstração ausentes")
    df = StatsBombDataLoader._parse_raw_events(None, raw, 3869685)
    meta = {"match_id": 3869685, "home_team_name": "Argentina", "away_team_name": "France", "home_score": 3,
            "away_score": 3, "data_source": "statsbomb", "competition_name": "FIFA World Cup"}
    return meta, df


def test_champion_answer_separates_draw_and_shootout(wc_final):
    from src.intelligence.lab_ai import brain as B

    meta, df = wc_final
    g = B.R.build_game(meta, df, {}, None, lambda t: {"France": "França"}.get(t, t))
    so = B.R.shootout_summary(g)
    assert so["winner"] == "Argentina" and (so["w"], so["l"]) == (4, 2)
    md = B.h_why(g, "por que a Argentina foi campeã?", "Argentina", {})
    assert "pênaltis (4 x 2)" in md and "3 x 3" in md and "ficou com o título" in md


def test_bank_split_is_disjoint_and_covers_new_intents():
    from src.intelligence.lab_ai.intent import INTENTS
    from src.intelligence.lab_ai.intent_bank import BANK, split

    tr, te = split()
    assert len(BANK) > 600 and len(te) > 100
    assert not ({q for q, _ in tr} & {q for q, _ in te})
    labels = {y for _, y, _ in BANK}
    assert labels <= set(INTENTS)
    for y in ("criacao", "pressao", "transicao", "goleiro", "bola_parada", "dados_limites", "alvo_jogador"):
        assert y in labels


def test_theme_handlers_answer_from_events(wc_final):
    from src.intelligence.lab_ai import brain as B
    from src.intelligence.lab_ai import themes as T

    meta, df = wc_final
    g = B.R.build_game(meta, df, {}, None, lambda t: {"France": "França"}.get(t, t))
    B.ensure_players(g)
    for name, h in T.THEME_HANDLERS.items():
        md = h(g, "como a argentina criou suas chances?", "Argentina", {})
        assert md and "Resposta direta" in md, name
    gk = T.h_goalkeeper(g, "qual goleiro foi melhor?", "Argentina", {})
    assert "Lloris" in gk and "estimativa" in gk
    lim = T.h_data_limits(g, "quantos km o messi correu?", "Argentina", {})
    assert "NÃO são medidos" in lim and "km" not in lim.split("NÃO")[0]


def test_game_memo_reuses_built_game_even_with_copies(wc_final):
    from src.intelligence.lab_ai import brain as B

    meta, df = wc_final
    B._GAMES.clear()
    g1 = B._game_memo(meta, df.copy(), {}, None, lambda t: t)
    g2 = B._game_memo(meta, df.copy(), {}, None, lambda t: t)
    assert g1 is g2
