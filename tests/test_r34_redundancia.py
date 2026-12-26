"""Rodada 34 — detector de redundância do elenco (quem sobra na posição)."""

from src.recruitment import squad_intel as SI


def _p(nome, q, idade, mins, jovem=False, fica=True):
    return {"nome": nome, "qualidade": q, "idade": idade, "minutos_12m": mins, "jovem": jovem, "fica": fica}


def test_sobra_alem_de_titular_e_dois_reservas():
    ps = [_p("A", 80, 28, 3000), _p("B", 76, 27, 1500), _p("C", 72, 26, 1000),
          _p("D", 70, 29, 300), _p("E", 69, 21, 200, jovem=True), _p("F", 66, 24, 100), _p("G", 65, None, 50)]
    out = SI.surplus(ps, 1)
    assert [x["nome"] for x in out] == ["D"]        # E é jovem, F tem < 25, G sem idade (não chuta)
    assert "possível excedente" in out[0]["motivo"]


def test_sem_sobra_quando_cabe_ou_joga():
    assert SI.surplus([_p("A", 80, 28, 3000), _p("B", 70, 30, 200)], 1) == []
    ps = [_p(n, 75, 28, 2000) for n in "ABCDE"]
    assert SI.surplus(ps, 1) == []                    # todos jogam 900+
    ps = [_p(n, 75, 28, 100) for n in "ABCDE"]
    assert len(SI.surplus(ps, 2)) == 1                # zagueiro: 2 vagas + 2 reservas = 4
    assert SI.surplus([_p("X", 60, 30, 0, fica=False)] * 6, 1) == []      # quem já sai não conta


def test_sucessao_em_tres_temporadas():
    ps = [_p("Veterano", 80, 31.5, 3000), _p("Reserva", 77, 24, 1200), _p("Outro", 60, 30, 500)]
    h = SI.succession(ps, 1)
    a = h["alertas"][0]
    assert a["titular"] == "Veterano" and a["em_temporadas"] == 2 and a["sucessor"] == "Reserva"
    ps2 = [_p("Veterano", 80, 34, 3000), _p("Fraco", 65, 24, 1200)]
    a2 = SI.succession(ps2, 1)["alertas"][0]
    assert a2["em_temporadas"] == 0 and a2["sucessor"] is None and "reposição" in a2["texto"]
    assert SI.succession([_p("Jovem", 80, 24, 3000)], 1)["alertas"] == []       # longe dos 33
    assert SI.succession([_p("Sem idade", 80, None, 3000)], 1)["alertas"] == []
    jov = _p("Promessa", 70, 19, 400, jovem=True)
    jov["potencial"] = 84
    assert SI.succession([_p("Veterano", 80, 32, 3000), jov], 1)["alertas"][0]["sucessor"] == "Promessa"
