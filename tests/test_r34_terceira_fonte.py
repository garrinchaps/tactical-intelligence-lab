"""Rodada 34 — qual das duas versões está certa? Os minutos do app conferidos, antes e depois das correções, com uma fonte que as notas não
usam: as aparições do Transfermarkt. Antes × depois só diz que mudou; aqui se vê quem acerta."""

import pandas as pd
import pytest

from src.validation import minutes_check as MC

TEAM = [f"atleta {c * 3}" for c in "abcdefghijk"]
DAYS = ["2025-08-16", "2025-08-23", "2025-08-30"]


def apps(names=TEAM, days=DAYS, minutes=90, comp="GB1", ids=None):
    """Aparições como o pacote do Transfermarkt publica: uma linha por atleta e jogo."""
    return pd.DataFrame([{"jogo_id": g, "transfermarkt_id": (ids or {}).get(n, 100 + i), "nome": n.title(), "data": d, "minutos": minutes, "competicao_id": comp}
                         for g, d in enumerate(days) for i, n in enumerate(names)])


def ours(names=TEAM, days=DAYS, minutes=90):
    return pd.DataFrame([{"core": n, "day": d, "minutes": minutes} for d in days for n in names])


def test_tudo_igual():
    r = MC.appearances({"antes": ours(), "depois": ours()}, apps())
    assert r["aparicoes"] == 33 and r["jogos"] == 3 and r["atletas"] == 11
    assert r["versoes"]["depois"] == {"uma_vez_certa": 33, "uma_vez_outros_minutos": 0, "nao_achada": 0, "repetida": 0}


def test_a_mesma_atuacao_duas_vezes_e_a_que_sumiu():
    a = pd.concat([ours(), ours(["atleta aaa"], minutes=88)])
    b = ours()[lambda d: ~((d["core"] == "atleta bbb") & (d["day"] == DAYS[1]))]
    v = MC.appearances({"antes": a, "depois": b}, apps())["versoes"]
    assert v["antes"] == {"uma_vez_certa": 30, "uma_vez_outros_minutos": 0, "nao_achada": 0, "repetida": 3}
    assert v["depois"] == {"uma_vez_certa": 32, "uma_vez_outros_minutos": 0, "nao_achada": 1, "repetida": 0}


def test_um_dia_de_fuso_e_alguns_minutos_nao_sao_erro():
    d = ours(minutes=87).assign(day=lambda x: x["day"].map(lambda s: str((pd.Timestamp(s) + pd.Timedelta(days=1)).date())))
    v = MC.appearances({"antes": d, "depois": ours(minutes=45)}, apps())["versoes"]
    assert v["antes"]["uma_vez_certa"] == 33 and v["depois"]["uma_vez_outros_minutos"] == 33


def test_jogo_que_a_base_nao_tem_nao_conta_contra_ninguem():
    """O jogo só entra na conta se as duas versões acham a maioria dos atletas dele."""
    r = MC.appearances({"antes": ours(days=DAYS[:2]), "depois": ours()}, apps())
    assert r["jogos"] == 2 and r["aparicoes"] == 22


def test_nome_que_so_uma_versao_conhece_fica_de_fora_e_e_contado():
    """Depois das correções fica o nome do cadastro quando as fontes escrevem de dois jeitos: comparar por ele daria vantagem a "depois"."""
    r = MC.appearances({"antes": ours().replace({"core": {"atleta ccc": "outro nome"}}), "depois": ours()}, apps())
    assert r["atletas"] == 10 and r["so_uma_versao"] == {"antes": 0, "depois": 1}
    assert r["versoes"]["antes"]["nao_achada"] == 0


def test_homonimo_no_cadastro_fica_de_fora():
    tm = pd.concat([apps(), apps(["atleta aaa"], ids={"atleta aaa": 999}, comp="IT1")])
    r = MC.appearances({"antes": ours(), "depois": ours()}, tm)
    assert r["atletas"] == 10 and r["homonimos_fora"] == 2


def market(mins, ids=range(100, 111)):
    return pd.DataFrame({"transfermarkt_id": [str(i) for i in ids], "minutos_12m": mins})


def test_total_do_ano_no_mercado_do_scout():
    """Os minutos do ano que o Scout mostra ÷ os do Transfermarkt nas mesmas pessoas, pelo id. Quem está sem número conta como sem número."""
    tm = apps(days=[f"2026-{m:02d}-10" for m in range(1, 12)])                       # 990 minutos no ano
    a, b = market([1980] * 3 + [990] * 8), market([990] * 9 + [400, None])
    r = MC.totals({"antes": a, "depois": b}, tm, today="2026-12-25")
    assert r["n"] == 11 and r["ultima_aparicao"] == "2026-11-10"
    assert r["versoes"]["antes"] == {"com_numero": 11, "perto": 8, "metade_ou_menos": 0, "uma_vez_e_meia_ou_mais": 3, "mediana": 1.0}
    assert r["versoes"]["depois"] == {"com_numero": 10, "perto": 9, "metade_ou_menos": 1, "uma_vez_e_meia_ou_mais": 0, "mediana": 1.0}


def test_pacote_que_acaba_meses_antes_nao_confere_o_total_do_ano():
    """Na base real (51789416163) o pacote acaba em 28/06 e o ano do Scout vai até 22/12: a tabela comparava um ano com meio ano (mediana 1,8) e
    parecia dizer que as duas versões contavam em dobro."""
    tm = apps(days=[f"2026-{m:02d}-10" for m in range(1, 7)], minutes=200)
    r = MC.totals({"antes": market([990] * 11), "depois": market([990] * 11)}, tm, today="2026-12-25")
    assert r == {"desde": "2025-12-25", "ultima_aparicao": "2026-06-10", "versoes": {}}
    text = MC.to_md(None, r)
    assert "Total do ano: sem conferência" in text and "2026-06-10" in text and "| antes |" not in text


CLUBS = pd.DataFrame({"transfermarkt_id": [1, 2], "nome": ["Sport Club Internacional", "Olympiacos"]})


def test_a_repetida_diz_se_e_contagem_dobrada_ou_homonimo():
    """Duas linhas do mesmo nome no mesmo dia: no clube dele, a atuação foi contada duas vezes; em outro clube, é um homônimo que o pacote não tem."""
    tm = apps().assign(clube_id=1)
    o = ours().assign(team_name="Internacional")
    twice = pd.concat([o, ours(["atleta aaa"]).assign(team_name="Sport Club Internacional"), ours(["atleta bbb"], days=DAYS[:2]).assign(team_name="Flamengo")])
    odd = pd.concat([o[o["core"] != "atleta ccc"], ours(["atleta ccc"], days=DAYS[:1]).assign(team_name="Al Hilal"), ours(["atleta ccc"], days=DAYS[:1]).assign(team_name="Bahia")])
    r = MC.appearances({"antes": twice, "depois": odd}, tm, CLUBS)
    assert r["repetidas"]["antes"] == {"duas_no_clube_dele": 3, "so_uma_no_clube_dele": 2, "clube_nao_reconhecido": 0}
    assert r["repetidas"]["depois"] == {"duas_no_clube_dele": 0, "so_uma_no_clube_dele": 0, "clube_nao_reconhecido": 1}
    text = MC.to_md(r, None)
    assert "| antes | 3 | 2 | 0 |" in text and "| depois | 0 | 0 | 1 |" in text and "contagem dobrada" in text
    ex = MC.repeated(twice, tm, CLUBS, n=2)
    assert len(ex) == 2 and "atleta aaa" in ex[0] and "Internacional" in ex[0] and "Sport Club Internacional" in ex[0]


def test_sem_o_clube_no_pacote_nao_inventa_a_causa():
    r = MC.appearances({"antes": pd.concat([ours(), ours()]), "depois": ours()}, apps())
    assert "repetidas" not in r and "contagem dobrada" not in MC.to_md(r, None)


def test_sem_o_pacote_nao_ha_conferencia():
    assert MC.appearances({"antes": ours(), "depois": ours()}, pd.DataFrame()) is None
    assert MC.totals({"antes": market([1] * 11), "depois": market([1] * 11)}, pd.DataFrame(), today="2026-12-25") is None
    assert "sem o pacote" in MC.to_md(None, None).lower()


def test_texto_traz_denominador_e_as_duas_versoes():
    tm = apps(days=[f"2026-{m:02d}-10" for m in range(1, 12)])
    text = MC.to_md(MC.appearances({"antes": ours(), "depois": ours()}, apps()), MC.totals({"antes": market([990] * 11), "depois": market([990] * 11)}, tm, today="2026-12-25"))
    assert "33 aparições" in text and "33 de 33 (100,0%)" in text and "| antes |" in text and "| depois |" in text and "11 de 11 (100,0%)" in text


def test_a_comparacao_de_notas_guarda_as_atuacoes_e_confere(tmp_path):
    from pathlib import Path

    src = (Path(__file__).resolve().parents[1] / "scripts/antes_depois_notas.py").read_text(encoding="utf-8")
    assert '"team_name"' in src and "tm_clubes" in src and "MC.repeated(" in src
    assert "atuacoes.parquet" in src and "MC.appearances(" in src and "MC.totals(" in src and "MC.to_md(" in src


@pytest.mark.parametrize("n", [7, 8])
def test_jogo_com_poucos_atletas_do_pacote_nao_prova_que_a_base_tem_o_jogo(n):
    r = MC.appearances({"antes": ours(TEAM[:n]), "depois": ours(TEAM[:n])}, apps(TEAM[:n]))
    assert (r["jogos"] if r else 0) == (0 if n < MC.FOUND else 3)
