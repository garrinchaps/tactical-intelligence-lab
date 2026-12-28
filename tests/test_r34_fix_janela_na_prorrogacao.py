"""Rodada 34 — janelas que paravam nos 95': em jogo com prorrogação, a troca aos 102' e o que veio depois do gol aos 118' apareciam como "0 chutes (xG 0)"."""
import pandas as pd
import pytest

from src.intelligence.lab_ai import analyst_plus as AP, benchmark as BM, brain as B, reasoning as R


@pytest.fixture(scope="module")
def game():
    meta, df = BM._wc_final()
    return B._game_memo(meta, df, {}, None, lambda t: t)


def window(g, team, a, b):
    s = g.shots[g.shots["team_name"].eq(team) & g.shots["minute"].ge(a) & g.shots["minute"].lt(b)]
    return len(s), R.fmt(float(s["xg"].sum()))


@pytest.mark.parametrize("team, first", [("France", 41), ("Argentina", 100)])
def test_a_troca_diz_a_janela_e_vale_na_prorrogacao(game, team, first, monkeypatch):
    """Só "xG 0 → 0", ao lado de "3 gols depois da 1ª troca", parecia o resto do jogo; e troca depois dos 95' tinha janela vazia, lida como zero."""
    g = game
    kept = [e for e in g.timeline if e.get("type") != "Substitution" or (e.get("team") == team and R._f(e["minute"]) >= first)]
    monkeypatch.setattr(g, "timeline", kept)
    md = R.r_subs(g, "as substituições funcionaram?", team)
    m0 = min(R._f(e["minute"]) for e in kept if e.get("type") == "Substitution")
    assert f"xG {window(g, team, m0 - 15, m0)[1]} nos 15 min antes → {window(g, team, m0, m0 + 15)[1]} nos 15 depois" in md, md


def test_quem_entrou_na_prorrogacao_tem_os_chutes_que_vieram_depois(game):
    md = AP.h_subs_impact(game, "Quem entrou e conseguiu alterar o ritmo da partida?", "Argentina", None)
    n, xg = window(game, "Argentina", 102, 117)
    assert n >= 3 and f"→ {n} (xG {xg}) nos 15 depois" in next(x for x in md.splitlines() if "Lautaro" in x), md


def test_depois_do_ultimo_gol_vai_ate_o_apito_final(game):
    md = R.r_story(game, "por que o jogo virou?", "France")
    n, xg = window(game, "France", 118, 200)
    assert n >= 2 and f"{n} chute(s) (xG {xg})" in next(x for x in md.splitlines() if "Depois do último gol" in x), md


def test_quem_nao_entrou_e_lido_pelo_placar_final(game, monkeypatch):
    asked = []
    monkeypatch.setattr(game, "lineups", pd.DataFrame([{"team_name": "France", "player_name": "Reserva", "is_starter": 0, "position": "FW"}]))
    monkeypatch.setattr(AP, "_score_at", lambda g, m: asked.append(m) or {})
    AP.h_bench_unused(game, "Quem no banco poderia ter entrado?", "France", None)
    assert asked and all(m >= R.match_end(game) for m in asked)
