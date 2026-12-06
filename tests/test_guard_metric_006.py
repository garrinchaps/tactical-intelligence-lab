"""GUARD-METRIC-006 — origem número → MÉTRICA (pedido do ChatGPT na fila da Mesa, §23 item 4).

O verificador conferia só o VALOR: "18 finalizações" passava se houvesse um 18 em qualquer lugar (ex.: 18 passes).
Agora, quando o número é uma contagem com substantivo de métrica conhecido, ele tem de estar numa métrica da mesma
família (caminho do dado ou rótulo de texto do mesmo objeto). Substantivo genérico continua só por valor.
"""
from src.guard.present import present, tag_numbers
from src.reports.report_builder import NumericHallucinationGuard as G

EV = {"T": {"Inter": {"passes": 18, "total_shots": 9, "corners": 5},
            "Bragantino": {"passes": 300, "total_shots": 4, "corners": 2}},
      "score": [1, 0]}


def _cls(text, ev=EV):
    return [(i["numero"], i["classe"]) for i in G.classify_numbers(text, ev)]


def test_coincident_number_in_another_metric_is_not_traceable():
    # o caso exato pedido: 18 finalizações não pode ser validado por 18 passes
    assert _cls("O Inter deu 18 finalizações.") == [("18", "NÃO RASTREÁVEL")]
    assert _cls("O Inter teve 5 cruzamentos.") == [("5", "NÃO RASTREÁVEL")]     # 5 é escanteio, não cruzamento
    expl = G.classify_numbers("O Inter deu 18 finalizações.", EV)[0]["explicacao"]
    assert "outra" in expl or "não numa métrica de finalizações" in expl


def test_same_number_in_the_right_metric_still_passes():
    assert _cls("O Inter deu 18 passes.") == [("18", "EXATO")]
    assert _cls("O Inter teve 9 chutes.") == [("9", "EXATO")]
    assert _cls("O Inter teve 5 escanteios.") == [("5", "EXATO")]
    assert _cls("Venceu por 1 gol.") == [("1", "EXATO")]


def test_derivation_only_inside_the_family():
    assert _cls("Os dois somaram 13 finalizações.") == [("13", "DERIVADO")]      # 9 + 4, ambos chutes
    assert _cls("Os dois somaram 23 finalizações.") == [("23", "NÃO RASTREÁVEL")]  # 18 passes + 5 escanteios


def test_label_in_the_same_object_names_the_metric():
    ev = {"stats": [{"name": "Total shots", "home": 18, "away": 4}, {"name": "Passes", "home": 400, "away": 300}]}
    assert _cls("Foram 18 finalizações.", ev) == [("18", "EXATO")]
    assert _cls("Foram 18 passes.", ev) == [("18", "NÃO RASTREÁVEL")]


def test_team_name_in_the_path_is_not_a_metric():
    # "Cruzeiro" contém "cruz", mas não é cruzamento
    ev = {"T": {"Cruzeiro": {"passes": 9}}}
    assert _cls("O Cruzeiro teve 9 cruzamentos.", ev) == [("9", "NÃO RASTREÁVEL")]


def test_generic_nouns_keep_value_only_check():
    assert _cls("Foram 18 ações no terço final.") == [("18", "EXATO")]


def test_present_hides_the_wrong_metric_sentence_and_keeps_the_right_one():
    text = "O Inter deu 18 passes. O Inter deu 18 finalizações."
    out, n = tag_numbers(text, EV, show_tags=False)
    assert "18 passes" in out and "finalizações" not in out and n["ocultadas"] == 1
    res = present({"report_markdown": text, "evidence": EV})
    assert res["guard_status"] == "conferido" and "finalizações" not in res["report_markdown"]


def test_whole_word_decides_the_family():
    # "goleiros" começa com "gol", mas não é gol: segue só pelo valor
    assert _cls("1º entre os 2 goleiros da partida.", {"x": {"n": 2}}) == [("2", "EXATO")]


def test_number_inside_an_evidence_text_keeps_its_words():
    ev = {"gols": [{"lance": "contra-ataque, 5 passes em 10 s"}], "T": {"A": {"total_shots": 5}}}
    assert _cls("Gol em contra-ataque, 5 passes em 10 s.", ev)[0] == ("5", "EXATO")
    ev2 = {"historia": "2 dos 3 gols vieram de contra-ataque"}
    assert _cls("Foram 2 passes até o chute.", ev2) == [("2", "NÃO RASTREÁVEL")]
