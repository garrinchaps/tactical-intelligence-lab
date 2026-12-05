"""Rodada 27x — perguntas frequentes que caíam em leituras vizinhas (teste com 60 perguntas novas × 2 jogos)."""
import pytest

from src.intelligence.lab_ai import benchmark as BM
from src.intelligence.lab_ai import brain as B
from src.intelligence.lab_ai.clean import clean


@pytest.fixture(scope="module")
def box():
    g = BM.atletico_boca()
    return lambda q: B.respond(q, g.meta, None, {}, _game=g)


@pytest.fixture(scope="module")
def lances():
    meta, df = BM._wc_final()
    pt = {"France": "França"}
    return lambda q: B.respond(q, meta, df, {}, pt=lambda t: pt.get(t, t))


def _md(r, q):
    return clean((r or {}).get("markdown", ""), q)


def test_worst_player_is_not_the_best(box, lances):
    q = "qual jogador do França decepcionou?"
    md = _md(lances(q), q)
    assert "pior" in md and "Adrien Rabiot" in md.split("\n")[0]
    q = "qual jogador do Atlético-MG decepcionou?"
    assert "Kevin Castaño" in _md(box(q), q).split("\n")[0]


def test_cards_red_and_violence(box, lances):
    assert _md(lances("teve expulsão?"), "teve expulsão?").startswith("**Não houve expulsão.**")
    md = _md(lances("o jogo foi violento?"), "o jogo foi violento?")
    assert "48 faltas" in md and "6 amarelo" in md
    assert "não traz cartões" in _md(box("teve expulsão?"), "teve expulsão?")        # sem dado = lacuna


def test_penalty_halftime_and_halves(box, lances):
    md = _md(lances("teve pênalti?"), "teve pênalti?")
    assert "3 pênalti" in md and "Messi" in md
    assert "não dá para dizer se houve pênalti" in _md(box("teve pênalti?"), "teve pênalti?")
    assert "No intervalo: Argentina 2 x 0" in _md(lances("qual era o placar no intervalo?"), "x")
    md = _md(lances("a França jogou melhor no primeiro ou no segundo tempo?"), "x")
    assert "2º tempo" in md.split("\n")[0]


def test_metric_words_route_to_the_right_number(box, lances):
    assert "Cruzamentos (tentados): Argentina 17 × 9" in _md(lances("a França cruzou muito?"), "x")
    assert "fora da área" in _md(lances("a França chutou muito de fora?"), "x")
    assert "Precisão de passe" in _md(box("o Atlético-MG errou muitos passes?"), "x")
    md = _md(lances("quem sofreu mais faltas?"), "x")
    assert "faltas sofridas" in md and "De Paul" in md


def test_positions_highlights_grade_and_formation(box, lances):
    md = _md(box("qual lateral mais apoiou o ataque?"), "x")
    assert "Lautaro Blanco" in md.split("\n")[0]
    md = _md(box("o centroavante do Atlético-MG jogou bem?"), "x")
    assert md.count("Centroavante ATL") >= 2 and "Zagueiro ATL" not in md
    assert "Santiago Ascacíbar" in _md(box("quais jogadores do Boca Juniors se destacaram?"), "x")
    assert _md(box("dá uma nota de 0 a 10 para o Atlético-MG"), "x").startswith("**Nota 6,5**")
    assert _md(lances("a França jogou com linha de três?"), "x").startswith("**Não**")


def test_no_tip_with_missing_numbers(box):
    for q in ("o que você mudaria no intervalo no Atlético-MG?", "que mudança tática o Boca Juniors fez no segundo tempo?"):
        md = _md(box(q), q)
        assert "só —" not in md and "parecidos para os dois" not in md


def test_coach_routes_report_known_intent_names(lances):
    assert lances("a Argentina mereceu ganhar?")["intent"] == "veredito"
    assert lances("qual a formação da Argentina?")["intent"] == "formacao"


def test_minutes_ahead_is_one_count_with_extra_time():
    from src.intelligence.lab_ai import analyst_plus as AP
    from src.intelligence.lab_ai import reasoning as R

    meta, df = BM._wc_final()
    g = B._game_memo(meta, df, {}, None, lambda t: t)
    assert R.game_state(g)["lead"]["Argentina"] == AP._minutes_ahead(g)["Argentina"] == 68   # 108' e 118' contam
    g2 = BM.atletico_boca()
    assert R.game_state(g2)["lead"]["Boca Juniors"] == AP._minutes_ahead(g2)["Boca Juniors"] == 74


def test_numbers_in_answers_trace_back_to_the_game():
    """Sugestão da crítica cruzada: cada número da resposta deve existir nos dados do jogo (ou ser derivado deles).
    O verificador genérico reconhece valor exato e conta entre dois valores; somas de vários lances e pesos declarados
    de índices ficam de fora — por isso o piso é 95%, não 100%."""
    import pandas as pd

    from src.reports.report_builder import NumericHallucinationGuard as G

    g = BM.atletico_boca()
    ev = {"T": g.T, "pct": g.pct, "score": [g.hs, g.as_],
          "timeline": [{k: v for k, v in e.items() if isinstance(v, (int, float))} for e in g.timeline],
          "players": g.players.select_dtypes("number").to_dict("records"),
          "formations": " ".join(pd.Series(g.lineups["formation"]).dropna().astype(str).unique())}
    total = bad = 0
    for _, tpl in BM.BROAD:
        q = tpl.format(A=g.home, B=g.away)
        items = G.classify_numbers(_md(B.respond(q, g.meta, None, {}, _game=g), q), ev)
        total += len(items)
        bad += sum(i["classe"] == "NÃO RASTREÁVEL" for i in items)
    assert total > 300 and bad / total < .05, (bad, total)
