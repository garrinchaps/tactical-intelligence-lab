"""Revisão do ChatGPT no PR #52, P2-6: redundância e sucessão são HEURÍSTICAS editoriais (25 anos/900 min, 33 anos,
4 pontos). A tela não pode afirmar "sobra", "fim de ciclo" ou "sucessor": diz "possível excedente" e "alerta de
planejamento", mostra o critério e avisa que idade sozinha não prevê queda."""

from src.recruitment import squad_intel as SI

BANNED = ("fim de ciclo", "pode ser liberado", "sucessor no elenco", "sem sucessor")


def _p(nome, q, idade, mins, fica=True, jovem=False, pot=None):
    return {"nome": nome, "qualidade": q, "idade": idade, "minutos_12m": mins, "fica": fica, "jovem": jovem,
            "potencial": pot}


def test_excedente_e_possivel_e_mostra_o_criterio():
    ps = [_p("A", 80, 27, 3000), _p("B", 75, 26, 2000), _p("C", 72, 28, 1500), _p("D", 65, 29, 300)]
    e = SI.surplus(ps, 1)[0]
    assert "possível excedente" in e["motivo"] and "critério" in e["motivo"]
    assert not any(b in e["motivo"] for b in BANNED)


def test_sucessao_e_alerta_de_planejamento_nao_previsao():
    h = SI.succession([_p("Veterano", 80, 31, 3000), _p("Reserva", 78, 24, 900)], 1)
    a = h["alertas"][0]
    assert a["texto"].startswith("Alerta de planejamento")
    assert "idade sozinha não prevê queda" in h["regra"] and "critério editorial" in h["regra"]
    assert "opção interna" in a["texto"]
    a2 = SI.succession([_p("Velho", 80, 34, 3000)], 1)["alertas"][0]
    assert "nenhuma opção interna" in a2["texto"]
    for t in (a["texto"], a2["texto"], h["regra"]):
        assert not any(b in t for b in BANNED)
