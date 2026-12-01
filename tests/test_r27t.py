"""Rodada 27t — auditoria do Assistente (perguntas do Internacional 1 x 0 RB Bragantino), juiz de fidelidade,
perguntas duplas, blocos repetidos, fase recente na nota, fluxo de mercado do Brasil, veredito por função."""
import pandas as pd

from tests.test_r27s import _box_game


def test_judge_rewards_on_topic_and_punishes_market_value():
    from src.intelligence.lab_ai import answer_judge as J

    q = "Qual foi o erro mais caro da partida?"
    assert J.score(q, "Valor de mercado médio: € 2.2 mi") < .3
    assert J.score(q, "**Resposta direta:** 41' chance perdida por Pitta, xG 0,30.") >= .6
    q2 = "quem fez mais desarmes no jogo?"
    assert J.score(q2, "Posse de bola 61% × 39%") < J.score(q2, "Bruno Gomes — 8 desarmes")
    b = J.best(q2, [("posse", "Posse 61%"), ("rank", "Bruno Gomes 8 desarmes")])
    assert b[0] == "rank"


def test_split_two_questions_inherits_head():
    from src.intelligence.lab_ai.brain import split_questions

    assert split_questions("quem fez mais desarmes no jogo? e passes que rasgam linhas?") == \
        ["quem fez mais desarmes no jogo", "quem fez mais passes que rasgam linhas?"]
    assert split_questions("quem foi o melhor em campo?") == []


def test_dedupe_removes_repeated_blocks():
    from src.intelligence.lab_ai.answer_judge import dedupe

    block = "Leitura: " + "posse não é controle " * 6
    prev = ["**Resposta direta:** x\n\n" + block]
    out = dedupe("**Resposta direta:** y\n\n" + block + "\n\nNovo bloco", prev)
    assert block not in out and "Novo bloco" in out and "omitidos" in out


def test_routes_for_audit_questions():
    from src.intelligence.lab_ai import scenarios as SC

    names = lambda q: [n for n, _ in SC.routes(q)]  # noqa: E731
    assert "h_subs_impact" in names("Quem entrou e conseguiu alterar o ritmo da partida?")
    assert "h_bench_unused" in names("Qual jogador do banco teria mais potencial para mudar o cenário do jogo?")
    assert "h_costly_error" in names("Qual foi o erro mais caro da partida?")
    assert "h_three_ways" in names("desmontar a defesa: jogo pelas pontas, triangulações ou passes por dentro?")
    assert "h_first_goal_cf" in names("Se o Bragantino tivesse marcado primeiro, como o jogo mudaria?")
    assert "h_equalizer" in names("Qual seria o plano ideal para buscar o empate após sofrer o gol?")
    from src.intelligence.lab_ai.analyst_plus import h_equalizer

    assert h_equalizer(_box_game(), "que ajuste o rubro fez para buscar o empate no fim?", "Rubro", {}) is None
    assert "h_next_opponent" not in names("como a frança deve jogar no próximo jogo para criar mais?")
    assert "h_stat_rank" in names("quem fez mais passes que rasgam linhas?")


def test_audit_handlers_on_box_game():
    from src.intelligence.lab_ai import analyst_plus as AP

    g = _box_game()
    md = AP.h_control(g, "quem realmente dominou o jogo?", "Azul", {})
    assert "Controle por dimensão" in md and "peso" in md
    md = AP.h_pass_creation(g, "quem teve a pior relação entre passes e criação?", "Azul", {})
    assert md is None or "100 passes" in md
    md = AP.h_off_eff(g, "qual equipe teve maior eficiência ofensiva?", "Azul", {})
    assert "PRODUÇÃO" in md and "QUALIDADE" in md
    md = AP.h_sector_difficulty(g, "qual setor do rubro teve mais dificuldade?", "Rubro", {})
    assert "zaga" in md or "laterais" in md
    md = AP.h_costly_error(g, "qual foi o erro mais caro?", "Rubro", {})
    assert "valor de mercado não entra" in md
    md = AP.h_first_goal_cf(g, "se o rubro tivesse marcado primeiro?", "Rubro", {})
    assert md.startswith("**Resposta direta:** HIPÓTESE")
    md = AP.h_shoot_or_combine(g, "o rubro deveria chutar de fora ou entrar tocando?", "Rubro", {})
    assert "De fora" in md and "dentro" in md
    md = AP.h_fair_result(g, "o placar representa bem o jogo?", "Azul", {})
    assert "Azul 2 x 0 Rubro" in md


def test_control_profile_weights_chances_over_possession():
    from src.intelligence.lab_ai.analyst_plus import control_profile

    g = _box_game()
    g.T["touches_opp_box"] = {"Azul": 20, "Rubro": 14}
    p = control_profile(g)
    assert p["best"] == "Azul"                       # menos posse, mais xG → controle do que decide


def test_stat_rank_does_not_extrapolate_tiny_minutes():
    from src.intelligence.lab_ai.brain import h_stat_rank

    g = _box_game()
    g.players.loc[g.players["player"] == "Gerson", ["minutes", "totalShots"]] = [1, 9]
    md = h_stat_rank(g, "quem finalizou mais?", "Azul", {})
    assert "por 90 min)" not in md.split("**Os números:**")[0] and "pouco tempo" in md


def test_form_adjust_moves_rating_a_little():
    from src.scout.overall import form_adjust

    u = pd.DataFrame({"qualidade": [90.0, 90.0, 80.0], "potencial": [90.0, 90.0, 85.0],
                      "forma_5": [[5.6, 5.8, 6.0, 5.9, 5.7], [8.4, 8.6, 8.2, 8.5, 8.3], [7.0, 7.1]],
                      "rating_12m": [7.6, 7.6, 7.0], "ultimo_jogo": ["2026-11-20", "2026-11-20", "2026-11-20"]})
    out = form_adjust(u)
    assert 87 <= out.loc[0, "qualidade"] < 90 and 90 < out.loc[1, "qualidade"] <= 92
    assert out.loc[2, "qualidade"] == 80                 # só 2 jogos: não mexe
    assert (out["potencial"] >= out["qualidade"]).all()


def test_market_flow_for_brazilian_buyer():
    from src.scout.engine import market_flow

    eu = {"nacionalidade": "Belgium", "clube_liga": "Serie A", "clube": "Atalanta", "idade": 25, "minutos_12m": 3000}
    assert market_flow(eu, "Brazil")[0] <= 20
    sa_old = {"nacionalidade": "Brazil", "clube_liga": "Premier League", "clube": "X", "idade": 30, "minutos_12m": 1500}
    assert market_flow(sa_old, "Brazil")[0] is None
    arg = {"nacionalidade": "Argentina", "clube_liga": "Liga Profesional", "clube": "Boca Juniors", "idade": 20}
    assert market_flow(arg, "Brazil")[0] is None
    assert market_flow(eu, "Italy")[0] is None


def test_role_verdict_explains_who_and_why():
    from src.ui.pages.compare import role_verdict

    dims = {"cre": ("Criação",), "fin": ("Finalização",)}
    xa = {"encaixe": 78, "rendimento_estimado": 85, "minutos": 3000,
          "dimensoes": {"cre": {"pct": 95}, "fin": {"pct": 85}}}
    xb = {"encaixe": 70, "rendimento_estimado": 91, "minutos": 2000,
          "dimensoes": {"cre": {"pct": 94}, "fin": {"pct": 60}}}
    txt = role_verdict(xa, xb, "Pereira", "Olmo", {"cre": .5, "fin": .5}, dims, "Meia ofensivo",
                       {"clube_liga": "Brasileirão Série A"}, {"clube_liga": "La Liga"})
    assert "<b>Pereira</b> encaixa melhor" in txt and "finalização" in txt and "ligas diferentes" in txt


def test_history_estimates_pass_total_from_accuracy():
    from src.analytics import team_history as TH

    assert "passes_accurate" in TH.KEYS
