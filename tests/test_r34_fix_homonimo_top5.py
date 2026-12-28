"""3ª conferência do PR #52, achado próprio: o Top 5 (`engine.recommend`) juntava pessoas pelo NOME. Dois atletas de
mesmo nome (ids da FotMob diferentes, idades diferentes) viravam um só, e o de nota menor sumia da lista sem aviso.
A mesma pessoa em duas linhas (fontes diferentes) continua aparecendo uma vez."""

import pandas as pd

from src.scout import engine as E

BUYER = {"club_aliases": ["Meu"], "orcamento_proxy_eur": 6e6, "valor_elenco_eur": 60e6, "maior_valor_jogador_eur": 9e6,
         "estilo": {"tracos": []}}


def _row(pid, nome, clube, idade, q, fid=None, mins=2500.):
    return {"nome": nome, "_core": nome.lower(), "pid": pid, "fotmob_id": fid, "clube": clube, "clube_liga": "Liga X",
            "papel": "CB", "idade": idade, "qualidade": q, "potencial": q + 2, "potencial_teto": q + 2,
            "valor_mercado_eur": 2e6, "minutos_12m": mins, "confianca_pct": 80., "nacionalidade": "Brazil",
            "historico_ambiguo": False}


def _run(rows, needs=("CB",)):
    r = E.recommend(pd.DataFrame(rows), [{"papel": p, "urgencia": 60, "motivo": "t"} for p in needs], BUYER, "Brazil")
    return r["pid"].tolist()


def test_homonimos_com_ids_diferentes_aparecem_os_dois():
    got = _run([_row("fm1", "Danilo", "Time A", 34., 78., 1), _row("fm2", "Danilo", "Time B", 24., 76., 2)])
    assert sorted(got) == ["fm1", "fm2"]


def test_homonimos_da_mesma_idade_com_ids_diferentes_aparecem_os_dois():
    got = _run([_row("fm1", "Gabriel", "Time A", 25., 78., 1), _row("fm2", "Gabriel", "Time B", 25.4, 76., 2)])
    assert sorted(got) == ["fm1", "fm2"]


def test_mesma_pessoa_em_duas_linhas_aparece_uma_vez():
    got = _run([_row("fm1", "Kaiki", "Como", 22., 77., 1), _row("kaiki|cruzeiro", "Kaiki", "Cruzeiro", 22.3, 75.),
                _row("tm:9", "Kaiki", "Como", None, 74., None)])
    assert got == ["fm1"]


def test_homonimo_sem_id_com_idade_diferente_nao_e_a_mesma_pessoa():
    got = _run([_row("a", "Vitor Hugo", "Time A", 34., 74.), _row("b", "Vitor Hugo", "Time B", 18., 73.)])
    assert sorted(got) == ["a", "b"]


def test_quem_serve_em_duas_posicoes_aparece_uma_vez():
    assert _run([_row("fm1", "Danilo", "Time A", 28., 78., 1)], needs=("CB", "DM")) == ["fm1"]


# Regressão de 0340e88 (o CI acusou): sem a coluna `_core`, ou com ela vazia, todos os nomes viravam a mesma pessoa quando a idade batia.
def test_sem_a_coluna_do_nucleo_o_nome_decide():
    d = pd.DataFrame({"nome": ["Ana Prado", "Bia Prado", "Ana Prado", "Caio Prado"], "idade": [20, 20, 20, None]})
    assert E._first_of_each_person(d) == [True, True, False, True]


def test_nome_que_a_normalizacao_apaga_nao_vira_outra_pessoa():
    """O núcleo guarda só letras latinas: "李" e "王" ficam vazios. E linha sem nome nenhum nunca é a mesma pessoa que outra."""
    d = pd.DataFrame({"nome": ["李", "王", "李", None, None], "_core": ["", "", "", "", ""], "idade": [20, 20, 20, 20, 20]})
    assert E._first_of_each_person(d) == [True, True, False, True, True]
