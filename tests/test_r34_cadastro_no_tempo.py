"""3ª conferência do PR #52 — o cadastro do Transfermarkt no backtest, sempre ponto no tempo: valor só com data < corte,
idade na data, e contratação de verdade (sem volta de empréstimo, base, movimento interno, fim agendado)."""

import pandas as pd

from src.validation import market_history as MH


def _names():
    return pd.DataFrame({"transfermarkt_id": [1, 2, 3, 4], "nome": ["Ana Lima", "Beto Reis", "Caio Sá Luz", "Beto Reis"],
                         "nascimento": ["2003-07-01", "1990-01-01", None, "2001-05-05"]})


def test_valor_e_o_ultimo_publicado_antes_do_corte():
    v = pd.DataFrame({"transfermarkt_id": [1, 1, 1, 2, 3], "data": ["2024-01-10", "2024-06-30", "2024-07-01", "2024-01-01",
                                                                  "2024-02-02"],
                      "valor_mercado_eur": [1e6, 2e6, 9e6, 5e6, 0]})
    h = MH.ValueHistory(v, _names())
    assert h.at("2024-07-01") == {"ana lima": 2e6}        # o de 01/07 é do próprio corte; Beto é homônimo; Caio vale 0
    assert h.at("2024-07-02") == {"ana lima": 9e6}
    assert h.at("2024-01-10") == {} and MH.ValueHistory(None, _names()).at("2024-07-01") == {}


def test_valor_igual_ao_da_funcao_antiga():
    from src.validation import backtest as B

    v = pd.DataFrame({"transfermarkt_id": [1, 1, 2, 3], "data": ["2024-01-10", "2024-06-30", "2024-01-01", "2024-02-02"],
                      "valor_mercado_eur": [1e6, 2e6, 5e6, 3e6]})
    for cut in ("2024-01-10", "2024-03-01", "2025-01-01"):
        assert MH.ValueHistory(v, _names()).at(cut) == B.market_values_at(v, _names(), cut)


def test_idade_na_data_e_homonimo_sem_chute():
    b = MH.Births(_names())
    assert b.age("2024-07-01", core="ana lima") == 21.0
    assert b.age("2024-07-01", core="beto reis") is None             # dois cadastros, nascimentos diferentes
    assert b.age("2024-07-01", core="beto reis", tid="4") == 23.16   # com o id, sabe qual é
    assert b.age("2024-07-01", core="caio sá luz") is None
    assert MH.age_band([18, 21.9, 22, 26, 30, None]).tolist() == ["até 21", "até 21", "22 a 25", "26 a 29", "30 ou mais",
                                                                  "sem idade"]


def test_contratacoes_de_verdade():
    row = lambda tid, nome, data, de, para, i=0, j=0, taxa=None: {
        "transfermarkt_id": tid, "nome": nome, "data": data, "de_clube": de, "para_clube": para, "de_clube_id": i,
        "para_clube_id": j, "taxa_eur": taxa}
    t = pd.DataFrame([
        row(1, "Ana Lima", "2024-01-01", "Aurora", "Boreal", 10, 20),            # empréstimo: conta como contratação
        row(1, "Ana Lima", "2024-06-30", "Boreal", "Aurora", 20, 10),            # volta: não conta
        row(1, "Ana Lima", "2024-07-10", "Aurora", "Boreal", 10, 20, 3e6),       # comprada depois da volta: conta
        row(1, "Ana Lima", "2024-07-10", "Aurora", "Boreal", 10, 20, 3e6),       # repetida
        row(2, "Beto Reis", "2024-07-01", "Cerrado U20", "Cerrado", 31, 30),     # promoção da base
        row(2, "Beto Reis", "2024-08-01", "Cerrado", "Duna B", 30, 41),          # destino é time B
        row(3, "Caio Sá", "2024-07-01", "Duna", "Without Club", 40, 515),
        row(3, "Caio Sá", "2024-09-01", "Without Club", "Estrela", 515, 50),     # contratação de livre no mercado
        row(4, "Beto Reis", "2027-06-30", "Estrela", "Floresta", 50, 60),        # fim de empréstimo agendado
        row(5, "Davi Luz", "2024-07-01", "Barcelona", "Barcelona SC", 131, 999)])  # nomes parecidos, clubes diferentes
    s, n = MH.signings(t, until="2026-12-22")
    got = sorted(zip(s["player_name"], s["data"], s["para_clube"]))
    assert got == [("Ana Lima", "2024-01-01", "Boreal"), ("Ana Lima", "2024-07-10", "Boreal"),
                   ("Caio Sá", "2024-09-01", "Estrela"), ("Davi Luz", "2024-07-01", "Barcelona SC")]
    assert n == {"linhas_no_cadastro": 10, "sem_nome_ou_data": 0, "repetidas": 1, "data_futura": 1,
                 "sem_clube_de_destino": 1, "volta_de_emprestimo": 1, "movimento_interno": 1,
                 "destino_base_ou_reserva": 1, "contratacoes": 4}
    assert n["linhas_no_cadastro"] == sum(v for k, v in n.items() if k != "linhas_no_cadastro")   # a conta fecha
    ana = s[s["player_name"] == "Ana Lima"].set_index("data")
    assert ana.loc["2024-01-01", "proxima"] == "2024-06-30" and ana.loc["2024-07-10", "taxa_eur"] == 3e6


def test_indice_de_clubes_igual_a_comparar_com_todos():
    from src.validation.backtest import club_like

    teams = ["Zenit", "Zenit St. Petersburg", "Santos", "Santos Laguna", "Real Betis Balompié", "Atlético-MG", "Nacional",
             "Atlético Nacional", "CD Nacional", "Barcelona", "Barcelona SC", "FC Porto", "Porto", "Olympique Marseille"]
    m = pd.DataFrame({"day": ["2024-01-01", "2024-02-01"] * 7, "home_team_name": teams,
                      "away_team_name": teams[1:] + teams[:1]})
    idx = MH.ClubIndex.from_matches(m)
    from src.data_lake.ids import team_core

    for q in teams + ["Real Betis", "Marseille", "Clube Inexistente", ""]:
        want = sorted({team_core(t) for t in teams if club_like(t, q)})
        assert idx.cores(q) == want, q
    assert idx.played("Porto", "2024-01-01", "2024-02-02") and not idx.played("Porto", "2024-02-02", "2025-01-01")
    assert not idx.played("Clube Inexistente", "2000-01-01", "2030-01-01")
    g = pd.DataFrame({"day": ["2024-01-01"] * 3 + ["2024-01-08"], "team_name": ["Porto", "Porto", "FC Porto", "Porto"]})
    assert MH.ClubIndex.from_games(g).count("FC Porto", "2024-01-01", "2024-02-01") == 2     # dias, não linhas
