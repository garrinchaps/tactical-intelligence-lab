"""Rodada 34 — a segunda divisão não herda o nível da primeira.

A tabela de níveis (`evaluation.TIERS`, estimativa declarada) é lida por padrão de texto, na ordem. "La Liga 2" casava com a regra da La Liga
(0,96), "Argentina — Primera Nacional" com a da Argentina (0,74, e a linha própria dela nunca valia), "Ucrânia — Premier League" com a da
Inglaterra (1,0). O nível entra na nota "geral entre ligas" dos Rankings, em metade do nível usado na qualidade do Scout e no backtest."""

import pandas as pd
import pytest

from src.scout.evaluation import evaluate, prior_level, second_division

# (segunda divisão, primeira do mesmo país), com os nomes que as fontes gravam
PAIRS = [("La Liga 2", "La Liga"), ("laliga2", "laliga"), ("Liga Portugal 2", "Primeira Liga"), ("Bélgica — Challenger Pro League", "Bélgica — Pro League"),
         ("Turquia — 1. Lig", "Süper Lig"), ("Argentina — Primera Nacional", "Argentina — Liga Profesional"), ("México — Liga de Expansión", "Liga MX"),
         ("Escócia — Championship", "Escócia — Premiership"), ("Chile — Primera B", "Chile — Primera División"), ("Colômbia — Primera B", "Colômbia — Primera A"),
         ("Uruguai — Segunda División", "Uruguai — Primera División"), ("Championship", "Premier League"), ("Brasileirão Série B", "Brasileirão Série A"),
         ("Serie B", "Serie A"), ("Serie B (ITA)", "Serie A"), ("2. Bundesliga", "Bundesliga"), ("Ligue 2", "Ligue 1"), ("Eerste Divisie", "Eredivisie")]


@pytest.mark.parametrize("second, first", PAIRS)
def test_segunda_divisao_fica_abaixo_da_primeira_do_mesmo_pais(second, first):
    ratio = prior_level(second) / prior_level(first)
    assert .55 <= ratio <= .85, f"{second} {prior_level(second)} × {first} {prior_level(first)}"
    assert second_division(second) and not second_division(first)


@pytest.mark.parametrize("name, namesake", [("Ucrânia — Premier League", "Premier League"), ("Sérvia — Super Liga", "Süper Lig"),
                                             ("CAF Champions League", "UEFA Champions League"), ("Copa de la Liga Profesional", "La Liga"),
                                             ("Egyptian Premier League", "Premier League")])
def test_competicao_homonima_nao_herda_o_nivel_da_famosa(name, namesake):
    assert prior_level(name) <= .75 < prior_level(namesake) or prior_level(name) < prior_level(namesake) == .75


def test_as_outras_competicoes_continuam_com_o_mesmo_nivel():
    """Os níveis que já estavam certos: a correção não mexe na régua das primeiras divisões, das copas nem dos estaduais."""
    same = {"Premier League": 1.0, "premier-league": 1.0, "UEFA Champions League": 1.0, "Champions League": 1.0, "La Liga": .96, "Bundesliga": .95,
            "Serie A": .93, "Coppa Italia": .93, "Ligue 1": .9, "UEFA Europa League": .9, "Primeira Liga": .82, "Liga Portugal": .82,
            "CONMEBOL Libertadores": .82, "Brasileirão Série A": .8, "Eredivisie": .8, "Championship": .78, "UEFA Conference League": .78,
            "Bélgica — Pro League": .76, "Bélgica": .76, "Pro League": .76, "Süper Lig": .75, "super-lig": .75, "Turquia": .75, "Copa do Brasil": .75,
            "Argentina — Liga Profesional": .74, "Liga Profesional (ARG)": .74, "Liga MX": .72, "CONMEBOL Sul-Americana": .72, "MLS": .7,
            "Brasileirão Série B": .64, "brasileiro serie b": .64, "brazilian serie b": .64, "Serie B": .64, "Arábia Saudita — Saudi Pro League": .64, "2. Bundesliga": .6, "Ligue 2": .6,
            "Áustria — Bundesliga": .6, "Dinamarca — Superligaen": .6, "Rússia — Premier Liga": .6, "Emirados — Pro League": .58,
            "Catar — Stars League": .55, "Brasileirão Série C": .52, "Paulistão A1": .5, "Mineiro": .5, "Bolívia — División Profesional": .5,
            "Brasileirão Série D": .38, "Colômbia — Primera A": .6, "Equador — LigaPro Serie A": .6}
    assert {c: prior_level(c) for c in same} == same


def test_o_mesmo_desempenho_vale_menos_na_segunda_divisao():
    """Dois centroavantes no topo da própria competição: o da La Liga 2 não pode sair com a nota do da La Liga."""
    row = lambda i, comp: {"core": f"p{i}{comp}", "player_name": f"p{i}", "comp": comp, "season": "2025-26", "team_name": f"t{i % 6}", "role": "ST", "family": "ST",
                           "games": 30, "minutes": 2600, "starts": 30, "subs": 0, "min_share": .9, "team_games": 34, "last_game": "2026-05-01", "rating": 6.5 + i / 50,
                           "rating_sd": .4, "rating_games": 30, "good_games": 10, "goals_p90": i / 60, "xg_p90": i / 60, "sot_p90": i / 20, "tob_p90": i / 10,
                           "xa_p90": i / 200, "chances_p90": i / 30, "share_att": i / 100, "rating_vs_team": i / 50, "rating_strong": 6.5, "rating_weak": 6.5,
                           "games_strong": 5}
    d = evaluate(pd.DataFrame([row(i, c) for c in ("La Liga", "La Liga 2") for i in range(30)]))
    best = d.sort_values("desempenho_90").groupby("comp").tail(1).set_index("comp")
    assert best.loc["La Liga", "desempenho_90"] == best.loc["La Liga 2", "desempenho_90"]
    assert best.loc["La Liga 2", "geral_entre_ligas"] < .9 * best.loc["La Liga", "geral_entre_ligas"]


def test_o_scout_reconhece_a_segunda_divisao_pelo_nome_que_o_app_usa():
    """A regra "vem da 2ª divisão" do Scout tinha lista própria, com "laliga 2" e sem "La Liga 2", o nome que o app grava."""
    from src.scout.engine import _second_division

    assert all(_second_division(s) and not _second_division(f) for s, f in PAIRS)
    assert not any(_second_division(x) for x in ("", None, float("nan"), "nan", "Paulistão A1", "Copa do Brasil"))
