"""Rodada 27m — base tática estrutural, modelo de linguagem próprio, redator e notas sem injustiça de fama."""
import pandas as pd

from src.intelligence.lab_ai import lm as LM
from src.intelligence.lab_ai import tactical_kb as K
from src.intelligence.lab_ai import voice as V


def test_kb_sides_and_known_mismatches():
    m = K.matchup("4-3-3", "3-5-2", "A", "B")
    tipos = {(f["tipo"], f["quem_ganha"]) for f in m["achados"]}
    assert ("costas_alas", "A") in tipos                 # 4-3-3 explora as costas dos alas do 3-5-2
    assert ("transicao_costas_alas", "A") in tipos        # alas altos do 3-5-2 expõem os lados na perda
    m2 = K.matchup("4-4-2", "4-2-3-1", "A", "B")
    assert ("entrelinhas", "B") in {(f["tipo"], f["quem_ganha"]) for f in m2["achados"]}
    assert K.matchup("x", "4-4-2")["ok"] is False
    assert K.matchup("4-4-2", "4-4-2")["achados"][0]["tipo"] == "espelho"


def test_kb_text_only_side_requested():
    lines = K.text("4-3-3", "3-5-2", "Cruzeiro", "Flamengo", side="A")
    assert lines and all("Como explorar" in x for x in lines)


def test_language_model_prefers_natural_order_and_trains(tmp_path, monkeypatch):
    monkeypatch.setattr(LM, "MODEL_DIR", tmp_path)
    monkeypatch.setattr(LM, "CHAMPION", tmp_path / "c.json")
    monkeypatch.setattr(LM, "HISTORY", tmp_path / "h.jsonl")
    info = LM.train(discounts=(0.5, 0.75))
    assert info["promovido"] and info["ppl_validacao"] > 1
    assert len(info["curva"]) == 5
    m = LM.model()
    assert m.score_text("Ter mais posse não significou controlar o jogo.") > \
        m.score_text("Jogo controlar não posse significou mais ter.")
    assert len(m.generate("o time", 10, 0.7, seed=1).split()) >= 2
    again = LM.train(discounts=(0.5, 0.75))           # mesmo corpus: não promove versão igual
    assert again["promovido"] is False


def test_numbers_are_never_touched_by_voice():
    t = ("**Resposta direta:** o time teve 58% de posse e xG 1,40 × 0,62. Ou seja, posse foi volume.\n\n"
         "**Leitura:**\n- Isso indica que o rival escolheu onde jogar. Em resumo, controle sem chance.")
    for seed in range(6):
        out = V.realize(t, seed=seed)["texto"]
        assert V._digits(out) == V._digits(t)


def test_tokenizer_hides_numbers():
    assert LM.tokenize("xG de 1,40 em 12 chutes") == ["xg", "de", LM.NUM, "em", LM.NUM, "chutes"]


def test_performance_over_fame_lifts_cheap_starter():
    from src.scout import overall as O

    c = pd.DataFrame({"R": [10.0, 90.0], "P": [95.0, 60.0], "T": [90.0, 60.0], "L": [70.0, 70.0],
                      "_m": [1.0, 1.0], "_avail": [1.0, 1.0], "_elig": [True, True], "_zR": [-1.5, 1.5],
                      "_fam": ["GK", "GK"]})
    z_new = O.zscore(c, O.DEFAULT_WEIGHTS)
    assert z_new.iloc[0] > (O.DEFAULT_WEIGHTS["wR"] * -1.5 + O.DEFAULT_WEIGHTS["wP"] * O._probit(c["P"]).iloc[0]
                            + O.DEFAULT_WEIGHTS["wT"] * O._probit(c["T"]).iloc[0] + O.DEFAULT_WEIGHTS["wL"] * 1.0)
