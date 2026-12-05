"""Rodada 27w — versão final do Assistente: prova fixa de respostas, leituras de treinador, escolha de modelos sem
olhar a prova real, 👍/👎 por fato e treinamento recomendado."""
import inspect


def test_benchmark_atletico_boca_10_of_10():
    from src.intelligence.lab_ai import benchmark as BM

    r = BM.run(verbose=False)
    assert r["aprovadas"] == r["total"] == 10, [c for c in r["casos"] if c["falhas"]]


def test_broad_benchmark_box_game_all_pass():
    from src.intelligence.lab_ai import benchmark as BM

    r = BM.run_broad(verbose=False, games=["box"])
    bad = [(c["pergunta"], c["falhas"]) for c in r["casos"] if c["falhas"]]
    assert not bad, bad
    assert r["pior_s"] < 8


def test_model_choice_never_uses_the_final_test():
    from src.intelligence.lab_ai import intent_nn as NN

    a = {"acerto_validacao": .9, "acerto_banco_top2": .6, "acerto_real": 0.0}
    b = {"acerto_validacao": .9, "acerto_banco_top2": .6, "acerto_real": 1.0}
    assert NN.selection_score(a) == NN.selection_score(b)          # prova real não muda a escolha
    src = inspect.getsource(NN.genetic_search)
    assert "acerto_real\"] or 0) +" not in src and "selection_score" in src
    assert "acerto_real" not in inspect.getsource(NN.selection_score).split('"""')[-1]


def test_feedback_granularity():
    from src.intelligence.lab_ai.trainer import fact_labels

    facts = [{"key": "shots_total", "player": None}, {"key": "possession_pct", "player": None},
             {"key": "corners", "player": None}, {"key": "fouls", "player": None}]
    q = "quantas finalizações cada time teve?"
    # 👎 só por estilo: nenhum fato vira "errado" pela avaliação
    lab = fact_labels(facts, q, 0.0, {"Texto confuso ou longo demais"})
    assert all(src.startswith("automático") for *_, src in lab)
    # 👎 por conteúdo: os primeiros fatos mostrados viram 0, mas o fato do número pedido não
    lab = {i: (y, src) for i, y, _w, src in fact_labels(facts, "quem teve mais posse?", 0.0, {"Número errado"})}
    assert lab[0][0] == 0.0 and "conteúdo" in lab[0][1]
    # 👍 sem rótulo automático: positivo FRACO só nos primeiros fatos
    lab = fact_labels(facts, "como foi o jogo?", 1.0, set(), feedback_weight=3.0)
    assert len(lab) == 3 and all(w == 1.0 and y == 1.0 for _i, y, w, _s in lab)


def test_coach_routes_and_answers():
    from src.intelligence.lab_ai import benchmark as BM, brain as B, coach as CO
    from src.intelligence.lab_ai.clean import clean

    g = BM.atletico_boca()
    assert CO.teams_in_order(g, "como o Boca Juniors parou o Atlético-MG?")[0] == "Boca Juniors"

    def ask(q):
        r = B.respond(q, g.meta, None, {}, _game=g)
        return r["intent"], clean(r["markdown"], q)

    it, md = ask("Qual foi o placar?")
    assert it == "treinador:h_score" and "0 x 2" in md
    it, md = ask("O Atlético-MG mereceu o resultado?")
    assert it == "veredito" and ".0 x" not in md
    it, md = ask("Qual foi o ponto forte do Boca Juniors e qual foi o ponto fraco do Atlético-MG?")
    assert "forte" in md and "fraco" in md.lower()
    it, md = ask("Quem do banco do Atlético-MG poderia ter entrado?")
    assert "Mamady Cissé" in md.split("indicado era")[1] and "(?" not in md       # gol pede atacante
    it, md = ask("Quantos chutes no gol cada time teve? e quem foi o melhor em campo?")
    assert "no alvo" in md and "nota" in md and "**2. E quem" in md


def test_events_game_details():
    from src.intelligence.lab_ai import benchmark as BM, brain as B
    from src.intelligence.lab_ai.clean import clean

    meta, df = BM._wc_final()
    pt = {"France": "França"}

    def ask(q):
        return clean(B.respond(q, meta, df, {}, pt=lambda t: pt.get(t, t))["markdown"], q)

    assert "Para explorar Argentina" in ask("Como a França poderia ter explorado a Argentina?")
    assert "de 5 permitidas" not in ask("Que substituição a França deveria ter feito?")
    assert "4 x 2" in ask("Qual foi o placar?")
    md = ask("Quais jogadores mais apareceram no ataque da Argentina?")
    assert "Mbappé" not in md


def test_clean_strips_leading_separator_and_scene():
    from src.intelligence.lab_ai.clean import clean

    md = "**Leitura do cenário:** x\n\n---\n\n**Resposta direta:** A venceu.\n\n**Os números:**\n- 1"
    out = clean(md, "por que A venceu?")
    assert out.startswith("A venceu")


def test_recommended_plan_shape():
    from src.intelligence import lab_brain as LB

    plan = LB.recommended_plan()
    assert all(set(x) == {"etapa", "porque"} and x["etapa"] in {"intencoes", "seletor", "redacao"} for x in plan)


def test_full_benchmark_runs_in_ci():
    """Pedido do ChatGPT: a prova fixa inteira (10 + 74 × 3 jogos) roda no CI, ligada ao SHA do commit."""
    from src.intelligence.lab_ai import benchmark as BM

    r = BM.run(verbose=False)
    b = BM.run_broad(verbose=False)
    assert r["aprovadas"] == r["total"] == 10
    assert b["aprovadas"] == b["total"] and b["total"] >= 222, (b["aprovadas"], b["total"])
