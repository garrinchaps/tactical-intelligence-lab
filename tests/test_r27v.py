"""Rodada 27v — memória da conversa, respostas limpas, temas curtos, treino automático conservador, notas da lista."""
from tests.test_r27s import _box_game


def test_followup_links_memory_and_never_invents():
    from src.intelligence.lab_ai import followup as FU

    g = _box_game()                                          # sem lances
    assert FU.is_followup("como isso influenciou no jogo do Gerson?")
    assert not FU.is_followup("quem mais deu desarmes?")
    md = FU.answer(g, "como isso influenciou no jogo do Gerson?", {"intent": "estatistica", "foco_jogador": "Volante A",
                                                                     "estat": "desarmes"})
    assert "só traz os TOTAIS" in md and "inventar" in md
    md = FU.answer(g, "como isso influenciou no jogo do Gerson?", {"intent": "x"})
    assert md.startswith("Não consegui ligar")


def test_brain_keeps_focus_for_next_question():
    from src.intelligence.lab_ai import brain as B

    g = _box_game()
    r = B.respond("quem mais deu desarmes?", g.meta, None, {}, _game=g)
    assert r["foco_jogador"] == "Volante A" and r["estat"] == "desarmes"
    r2 = B.respond("e isso atrapalhou o Gerson?", g.meta, None, {}, _game=g,
                   memory={"intent": r["intent"], "foco_jogador": r["foco_jogador"], "estat": r["estat"]})
    assert r2["intent"] == "continuacao"


def test_clean_keeps_only_the_answer():
    from src.intelligence.lab_ai.clean import clean

    md = ("**Resposta direta:** quem mais errou foi **X**: 17.\n\n**Os números:**\n- X 17\n\n**Leitura:**\n- longo\n\n"
          "_Limite: nota._\n\n_Fonte: lances; A 1 x 0 B._\n\n_(2 bloco(s) iguais aos de uma resposta anterior foram omitidos.)_")
    out = clean(md, "quem mais errou passes?")
    assert out.lower().startswith("quem mais errou") and "Limite" not in out and "Fonte" not in out and "longo" not in out
    assert "longo" in clean(md, "por que ele errou tanto?")      # análise: completa


def test_short_multi_part_and_bogus_not_found():
    from src.intelligence.lab_ai import brain as B
    from src.intelligence.lab_ai import composite as CP

    assert len(CP.parts("qual hipótese explica melhor o jogo, qual hipótese rival pode refutá-la e o que investigar depois?")) == 3
    assert CP.is_composite("que problema deve virar exercício e como medir se foi corrigido?")
    g = _box_game()
    assert B.h_player(g, "quem oferece a melhor resposta para a necessidade tática específica?", "Azul", {}) is None


def test_auto_judge_is_conservative():
    from src.intelligence.lab_ai.auto_train import judge

    assert judge("quem fez mais desarmes?", {"markdown": "Não achei nos dados um alvo exato para essa pergunta"})[0] is False
    assert judge("quem fez mais desarmes?", {"markdown": "os desarmes foram parecidos dos dois lados, sem destaque",
                                             "intent": "x", "confianca": .3})[0] is None     # incerto: sem voto
    assert judge("quem fez mais desarmes?", None) == (None, [])


def test_user_list_targets():
    from src.scout.overall import REFERENCE_TARGETS

    assert REFERENCE_TARGETS["Rodrygo|Real Madrid"] == 83 and REFERENCE_TARGETS["Dominik Szoboszlai|Liverpool"] < 91
    assert REFERENCE_TARGETS["Khvicha Kvaratskhelia|Paris Saint-Germain"] > 89
