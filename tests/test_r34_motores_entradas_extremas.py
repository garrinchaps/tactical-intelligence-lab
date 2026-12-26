"""Rodada 34 (missão forense, §10) — os 4 motores do Scout com entradas controladas, dados que faltam, identidade em conflito e valores extremos.

Quatro listas iguais não provam qualidade: aqui cada motor responde sozinho ao que TEM de acontecer num mercado em que a resposta certa é conhecida."""

import numpy as np
import pandas as pd
import pytest

from src.validation import engine_compare as EC
from tests.test_r34_comparacao_motores import cell, market

ALL = "ABCD"
STAR = {"nome": "Reforço Ideal", "_core": "reforco ideal", "pid": "ideal", "clube": "Clube Pequeno", "clube_liga": "Liga X", "clube_pais": "Spain", "papel": "CB", "idade": 21.0,
        "qualidade": 81.0, "potencial": 87.0, "potencial_teto": 88.0, "valor_mercado_eur": 3e6, "minutos_12m": 3000.0, "confianca_pct": 95.0, "nacionalidade": "Spain",
        "clube_valor_total_eur": 2e7, "historico_ambiguo": False, "rating_12m": 7.5}


def planted(*rows, base=None, seed=3):
    """Um mercado fraco (ninguém passa de 68, nem no potencial de 72) com atletas plantados no fim: a resposta certa é conhecida."""
    u = market(seed=seed) if base is None else base
    u = u.assign(qualidade=u["qualidade"].clip(upper=68), potencial=u["potencial"].clip(upper=72), potencial_teto=u["potencial_teto"].clip(upper=73))
    return pd.concat([u, pd.DataFrame([{**STAR, **r} for r in rows])], ignore_index=True)


def lists(u, engines=ALL, **k):
    runs = EC.run_all(u, cell(u, "CB", **k), engines)
    assert {m: r.erro for m, r in runs.items() if r.erro} == {}
    return {m: u.loc[r.lista, "nome"].tolist() for m, r in runs.items()}, runs


# ------------------------------------------------------------------ a resposta certa é conhecida
@pytest.mark.parametrize("seed", [3, 4, 5])
def test_o_reforco_ideal_aparece_nos_quatro(seed):
    got, _ = lists(planted({}, seed=seed))
    assert all(v[:1] == ["Reforço Ideal"] for v in got.values()), got


@pytest.mark.parametrize("bad", [{"qualidade": 40.0, "potencial": 42.0, "potencial_teto": 43.0}, {"papel": "ST"}, {"valor_mercado_eur": 9e8, "clube_valor_total_eur": 9e8},
                                 {"clube": "Meu", "nome": "T1", "_core": "t1", "idade": 28.0}], ids=["fraco", "outra posição", "fora da verba", "já é do clube"])
def test_quem_nao_serve_nao_aparece_em_nenhum(bad):
    who = {**STAR, **bad}["nome"]
    got, _ = lists(planted(bad), ours=("T1",))
    assert not [m for m, v in got.items() if who in v], got


@pytest.mark.parametrize("seed", [3, 6, 7])
def test_melhorar_a_nota_de_quem_ja_esta_na_lista_nunca_o_tira(seed):
    """No Raio-X, o jovem que chegava ao nível de titular passava da faixa "jovem" para a "pronto", cheia de gente de nota maior, e sumia."""
    u = market(seed=seed)
    _, runs = lists(u)
    for m, r in runs.items():
        for i in r.lista[:4]:
            for up in (1, 2, 4):
                v = u.copy()
                v.loc[i, ["qualidade", "potencial", "potencial_teto"]] += up
                again = EC.run_all(v, cell(v, "CB"), m)[m]
                assert i in again.lista, (m, i, up, r.lista, again.lista)


# ------------------------------------------------------------------ dado que falta não é zero nem é bom
def test_sem_nota_ninguem_e_sugerido():
    got, _ = lists(planted({"qualidade": np.nan, "potencial": np.nan, "potencial_teto": np.nan}))
    assert not [m for m, v in got.items() if "Reforço Ideal" in v], got


@pytest.mark.parametrize("gone", ["valor_mercado_eur", "minutos_12m", "idade", "nacionalidade", "clube_valor_total_eur", "rating_12m", "confianca_pct"])
def test_faltar_um_dado_nao_derruba_motor_nenhum(gone):
    u = planted({gone: np.nan if gone != "nacionalidade" else None})
    _, runs = lists(u)
    assert all(r.trace.balance()["fecha"] for r in runs.values())
    v = u.copy()
    v[gone] = None if gone == "nacionalidade" else np.nan                    # a coluna inteira vazia
    _, runs = lists(v)
    assert all(r.trace.balance()["fecha"] for r in runs.values())


def test_valor_desconhecido_nunca_vira_barato_nem_gratis():
    from src.recruitment import opportunities as OP

    u = planted({"valor_mercado_eur": np.nan})
    c = cell(u, "CB")
    r = OP.scan(u, c.grupo, c.clube, c.financas, c.notas, club_aliases=c.aliases, refs=c.refs, per_band=60)
    where = {b: x for b, v in r["faixas"].items() for x in v if x["nome"] == "Reforço Ideal"}
    assert not {"sem_custo", "barato"} & set(where), where


# ------------------------------------------------------------------ identidade em conflito
def test_a_mesma_pessoa_em_duas_linhas_aparece_uma_vez():
    got, _ = lists(planted({"fotmob_id": 5.0}, {"fotmob_id": 5.0, "pid": "outra linha", "qualidade": 83.0}))
    assert all(v.count("Reforço Ideal") == 1 for v in got.values()), got


# ------------------------------------------------------------------ extremos
def test_mercado_vazio_ou_de_um_so():
    u = market()
    runs = EC.run_all(u.iloc[:0], cell(u, "CB"))
    assert all(r.erro is None and not r.lista for r in runs.values()), {m: r.erro for m, r in runs.items()}
    got, _ = lists(planted({}, base=u.iloc[:0]))
    assert all(v in (["Reforço Ideal"], []) for v in got.values()), got


def test_sem_mercado_o_raio_x_diz_isso_e_nao_que_ninguem_serve(tmp_path, monkeypatch):
    """Quebrava com KeyError; e a frase de lista vazia ("nenhum nome passou") seria mentira: nenhum nome foi conferido."""
    from src.intelligence.agents.provider import FrameProvider
    from src.intelligence.agents.team import Coordenador
    from tests.test_r34_comparacao_motores import BUYER, ROSTER

    monkeypatch.setenv("TIL_AGENTS_DIR", str(tmp_path))
    ask = lambda u: Coordenador().run("Qual zagueiro o Meu deveria contratar?", FrameProvider(u, {"Meu": ROSTER}, buyers={"Meu": BUYER}))["texto"]
    empty, one = ask(market().iloc[:0]), ask(market().iloc[:1])
    assert "não está carregado" in empty and "Nenhum nome passou" not in empty
    assert "não está carregado" not in one and "Nenhum nome passou" in one


@pytest.mark.parametrize("odd", [{"qualidade": 0.0}, {"qualidade": 99.0, "potencial": 99.0}, {"idade": 60.0}, {"idade": 14.0}, {"valor_mercado_eur": 0.0}, {"minutos_12m": 0.0},
                                 {"minutos_12m": 6000.0}, {"valor_mercado_eur": np.inf}, {"potencial": 50.0, "potencial_teto": 50.0}], ids=str)
def test_valor_extremo_nao_derruba_e_a_conta_fecha(odd):
    _, runs = lists(planted(odd))
    assert all(r.trace.balance()["fecha"] for r in runs.values())


def test_minutos_desconhecidos_nao_sao_zero_na_explicacao_do_raio_x():
    for mins, said in ((np.nan, "minutos do ano desconhecidos"), (120.0, "amostra pequena (120 min no ano)"), (0.0, "amostra pequena (0 min no ano)")):
        u = planted({"minutos_12m": mins, "idade": 27.0, "valor_mercado_eur": 5e6})
        run = EC.raio_x(u, cell(u, "CB"))
        assert run.trace.fora[len(u) - 1] == ("amostra", f"Fiscalizador: {said}")


def test_jovem_do_nivel_de_titular_so_e_pronto_com_jogos_que_provem():
    """Sem minutos ele continua na lista, como jovem; com minutos, vem como pronto e à frente dos por desenvolver."""
    from src.recruitment import opportunities as OP

    for mins, band in ((3000.0, "pronto"), (np.nan, "jovem"), (100.0, "jovem")):
        u = planted({"minutos_12m": mins})
        c = cell(u, "CB")
        r = OP.scan(u, c.grupo, c.clube, c.financas, c.notas, club_aliases=c.aliases, refs=c.refs)
        assert [b for b, v in r["faixas"].items() if any(x["nome"] == "Reforço Ideal" for x in v)] == [band]
        assert lists(u, "A")[0]["A"][0] == "Reforço Ideal"
