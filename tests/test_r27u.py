"""Rodada 27u — perguntas COMPOSTAS de treinador: separar os pedidos, responder cada um, nada repetido."""
import json
from pathlib import Path

from tests.test_r27s import _box_game

QS = json.loads((Path(__file__).resolve().parents[1] / "scripts/seminario/perguntas_compostas.json").read_text("utf-8"))


def test_parts_split_requests_and_skip_context():
    from src.intelligence.lab_ai import composite as CP

    q = QS[0]["pergunta"]
    assert CP.is_composite(q) and not CP.is_composite("quem dominou o jogo?")
    ps = CP.parts(q)
    folded = " | ".join(ps).lower()
    assert len(ps) >= 8 and "controle territorial" in folded and "gestão do placar" in folded
    assert not any(p.lower().startswith("imagine") for p in ps)
    assert CP._title("Separe controle territorial") == "Controle territorial"


def test_composite_answers_each_part_without_repeating():
    from src.intelligence.lab_ai import composite as CP

    g = _box_game()
    a = CP.answer(g, QS[0]["pergunta"], "Rubro")
    b = CP.answer(g, QS[9]["pergunta"], "Rubro")
    assert a and b and a["markdown"] != b["markdown"]
    assert a["n_items"] >= 4 and "**Confiança:" in a["markdown"]
    bullets = [ln for ln in a["markdown"].splitlines() if ln.startswith("- ")]
    assert len(bullets) == len(set(bullets))                    # nenhum número repetido dentro da resposta


def test_event_only_requests_become_honest_gaps():
    from src.intelligence.lab_ai import composite as CP

    g = _box_game()                                             # sem lances
    r = CP.answer(g, QS[17]["pergunta"], "Rubro")
    assert r is None or "Pedem lances com coordenadas" in r["markdown"]


def test_brain_routes_composite_and_all_answers_differ():
    from src.intelligence.lab_ai import brain as B

    g = _box_game()
    outs = []
    for q in QS:
        r = B.respond(q["pergunta"], g.meta, None, {}, _game=g)
        if r:
            assert r["intent"] == "composta"
            outs.append(r["markdown"])
    assert len(outs) >= 15 and len(outs) == len(set(outs))
