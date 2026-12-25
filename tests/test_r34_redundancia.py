"""Rodada 34 — detector de redundância do elenco (quem sobra na posição)."""

from src.recruitment import squad_intel as SI


def _p(nome, q, idade, mins, jovem=False, fica=True):
    return {"nome": nome, "qualidade": q, "idade": idade, "minutos_12m": mins, "jovem": jovem, "fica": fica}


def test_sobra_alem_de_titular_e_dois_reservas():
    ps = [_p("A", 80, 28, 3000), _p("B", 76, 27, 1500), _p("C", 72, 26, 1000),
          _p("D", 70, 29, 300), _p("E", 69, 21, 200, jovem=True), _p("F", 66, 24, 100), _p("G", 65, None, 50)]
    out = SI.surplus(ps, 1)
    assert [x["nome"] for x in out] == ["D"]        # E é jovem, F tem < 25, G sem idade (não chuta)
    assert "liberado" in out[0]["motivo"]


def test_sem_sobra_quando_cabe_ou_joga():
    assert SI.surplus([_p("A", 80, 28, 3000), _p("B", 70, 30, 200)], 1) == []
    ps = [_p(n, 75, 28, 2000) for n in "ABCDE"]
    assert SI.surplus(ps, 1) == []                    # todos jogam 900+
    ps = [_p(n, 75, 28, 100) for n in "ABCDE"]
    assert len(SI.surplus(ps, 2)) == 1                # zagueiro: 2 vagas + 2 reservas = 4
    assert SI.surplus([_p("X", 60, 30, 0, fica=False)] * 6, 1) == []      # quem já sai não conta
