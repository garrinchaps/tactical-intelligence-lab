"""3ª conferência do PR #52 — achado próprio: com a MESMA base e o MESMO código, os motores do Scout mostravam nomes
diferentes em máquinas diferentes. A qualidade é um número inteiro, há dezenas de empatados por posição, e
`sort_values` com uma chave só não preserva a ordem dos empatados (o NumPy escolhe o algoritmo pelo processador).

A prova independe do processador: embaralhar as LINHAS do mercado não pode mudar quem aparece nem a ordem."""

import re

import numpy as np
import pandas as pd
import pytest

from src.recruitment import decide as Dc
from src.recruitment import opportunities as OP
from src.recruitment import profile as PR
from src.recruitment import squad_intel as SI
from src.scout import engine as E


def _market(n: int = 700, seed: int = 3) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    q = rng.integers(66, 84, n)
    return pd.DataFrame({
        "nome": [f"Jogador {i:04d}" for i in range(n)], "_core": [f"jogador {i:04d}" for i in range(n)],
        "pid": [f"p{i}" for i in range(n)], "clube": [f"Clube {i % 90}" for i in range(n)], "clube_liga": "Liga X",
        "papel": rng.choice(["CB", "RB", "CM"], n), "idade": rng.integers(18, 33, n).astype(float),
        "qualidade": q.astype(float), "potencial": (q + rng.integers(0, 9, n)).astype(float),
        "potencial_teto": (q + rng.integers(0, 9, n)).astype(float),
        "valor_mercado_eur": rng.integers(1, 9, n) * 1e6, "minutos_12m": rng.integers(5, 32, n) * 100.0,
        "confianca_pct": rng.integers(4, 10, n) * 10.0, "nacionalidade": rng.choice(["Brazil", "Spain", "France"], n),
        "historico_ambiguo": False})


def _roster() -> pd.DataFrame:
    return pd.DataFrame({"nome": ["T1", "T2", "R1", "L1", "M1"], "_core": ["t1", "t2", "r1", "l1", "m1"],
                         "papel": ["CB", "CB", "CB", "RB", "CM"], "idade": [28., 30., 25., 27., 29.],
                         "qualidade": [75., 73., 66., 72., 74.], "potencial": [75., 73., 70., 72., 74.],
                         "minutos_12m": [2800., 2500., 700., 2600., 2400.], "clube": "Meu",
                         "nacionalidade": "Brazil"})


BUYER = {"club_aliases": ["Meu"], "orcamento_proxy_eur": 6e6, "valor_elenco_eur": 60e6, "maior_valor_jogador_eur": 9e6,
         "estilo": {"tracos": []}}
SEEDS = (1, 2, 3)


def _shuffled(u, seed):
    return u.sample(frac=1, random_state=seed)


def _scan(u):
    x = SI.xray(_roster(), u, [], None, club="Meu", club_aliases=["Meu"])
    g = next(g for g in x["grupos"] if g["chave"] == "CB")
    r = OP.scan(u, g, "Meu", {"teto_eur": 6e6, "tipica_eur": 4e6, "nivel": "normal"}, [], club_aliases=["Meu"],
                per_band=4)
    return {k: [c["pid"] for c in v] for k, v in r["faixas"].items()}


def test_raio_x_nao_muda_com_a_ordem_das_linhas():
    u = _market()
    base = _scan(u)
    assert sum(len(v) for v in base.values()) >= 6
    for s in SEEDS:
        assert _scan(_shuffled(u, s)) == base


def test_recrutamento_nao_muda_com_a_ordem_das_linhas():
    u = _market()

    def run(m):
        p = PR.from_need({"papel": "CB", "motivo": "teste"}, "Meu", 6e6)
        r = Dc.evaluate(m, p, buyer=BUYER, buyer_country="Brazil", roster=_roster(), limit=60)
        return r["ranking"]["pessoa"].tolist() + sorted(r["fora_do_perfil"].get("pessoa", pd.Series(dtype=str)))

    base = run(u)
    assert len(base) >= 20
    for s in SEEDS:
        assert run(_shuffled(u, s)) == base


def test_top5_nao_muda_com_a_ordem_das_linhas():
    u = _market()

    def run(m):
        r = E.recommend(m, [{"papel": "CB", "urgencia": 60, "motivo": "teste"}], BUYER, "Brazil", "", roster=_roster(),
                        max_per_position=60)
        return r["pid"].tolist()

    base = run(u)
    assert len(base) >= 20
    for s in SEEDS:
        assert run(_shuffled(u, s)) == base


def test_sugestoes_por_perfil_nao_mudam_com_a_ordem_das_linhas():
    from src.ui.pages import scout as SP

    u = _market()
    first = E.recommend(u, [{"papel": "CB", "urgencia": 60, "motivo": "teste"}], BUYER, "Brazil", "", roster=_roster(),
                        max_per_position=60)

    def run(m):
        return [d["pid"].tolist() for _, _, d in SP._profile_groups(first.head(5), _roster(), 6e6, pool=m)]

    base = run(u)
    assert [len(x) for x in base] == [3, 3, 3]
    for s in SEEDS:
        assert run(_shuffled(u, s)) == base


def test_verba_do_clube_nao_muda_com_a_ordem_do_elenco():
    """O valor do time titular (os 11 de maior qualidade) entra na verba estimada: 12 empatados não podem dar valores
    diferentes conforme a ordem das linhas."""
    r = pd.DataFrame({"nome": [f"J{i:02d}" for i in range(30)], "papel": "CB", "qualidade": 70.0,
                      "minutos_12m": [100.0 * i for i in range(30)], "valor_mercado_eur": [1e6 * (i + 1) for i in range(30)]})
    vals = {E.buyer_financial_profile(None, None, r.sample(frac=1, random_state=s), None).get("orcamento_proxy_eur")
            for s in range(6)}
    assert len(vals) == 1 and None not in vals


def test_empate_fica_com_quem_tem_mais_minutos_depois_potencial_depois_idade():
    from src.scout.ordering import rank_by

    d = pd.DataFrame([
        {"nome": "poucos minutos", "qualidade": 80, "minutos_12m": 900, "potencial": 90, "idade": 19},
        {"nome": "sem minutos medidos", "qualidade": 80, "minutos_12m": None, "potencial": 95, "idade": 18},
        {"nome": "mais novo", "qualidade": 80, "minutos_12m": 2000, "potencial": 82, "idade": 21},
        {"nome": "mais velho", "qualidade": 80, "minutos_12m": 2000, "potencial": 82, "idade": 29},
        {"nome": "mais potencial", "qualidade": 80, "minutos_12m": 2000, "potencial": 86, "idade": 27},
        {"nome": "melhor nota", "qualidade": 81, "minutos_12m": 100, "potencial": 81, "idade": 33},
        {"nome": "sem nota", "qualidade": None, "minutos_12m": 3000, "potencial": 99, "idade": 17}])
    want = ["melhor nota", "mais potencial", "mais novo", "mais velho", "poucos minutos", "sem minutos medidos", "sem nota"]
    for s in range(5):
        assert rank_by(d.sample(frac=1, random_state=s), "qualidade")["nome"].tolist() == want


def test_rank_by_nao_mexe_nos_dados_nem_no_indice():
    from src.scout.ordering import rank_by

    d = pd.DataFrame({"nome": ["b", "a", "c"], "qualidade": [1.0, 1.0, 2.0]}, index=[7, 7, 3])
    r = rank_by(d, "qualidade")
    assert r["nome"].tolist() == ["c", "a", "b"] and r.index.tolist() == [3, 7, 7]
    assert list(r.columns) == ["nome", "qualidade"] and d["nome"].tolist() == ["b", "a", "c"]
    assert rank_by(d.iloc[0:0], "qualidade").empty and rank_by(None, "qualidade") is None


# quem ESCOLHE linhas (corta com head/iloc/drop_duplicates/tail) não pode ordenar por uma chave só sem ordenação estável
GUARDED = ["src/recruitment/decide.py", "src/recruitment/opportunities.py", "src/recruitment/squad_intel.py",
           "src/recruitment/needs.py", "src/recruitment/market_intel.py", "src/scout/engine.py", "src/scout/overall.py",
           "src/scout/potential.py", "src/squad/data.py", "src/squad/matchday.py", "src/squad/planner.py",
           "src/squad/matchups.py", "src/analytics/team_report.py", "src/ui/pages/scout.py", "src/ui/pages/squad.py",
           "src/ui/pages/rankings.py", "src/ui/pages/squad_xray_view.py"]
CUT_AFTER = re.compile(r'[\]\)]*\s*\\?\s*(\.index\b|\.groupby\([^\n]*\)\.tail\(|\[["\w]+\]\s*\.(head|tail|iloc)|\.head\(|\.iloc|'
                       r'\.drop_duplicates\(|\[:|\.tail\()')


@pytest.mark.parametrize("path", GUARDED)
def test_nenhum_corte_com_ordenacao_instavel(path):
    s = open(path, encoding="utf-8").read()
    bad = []
    for m in re.finditer(r"\.sort_values\(", s):
        i = j = m.end()
        depth = 1
        while depth and j < len(s):
            depth += {"(": 1, ")": -1}.get(s[j], 0)
            j += 1
        arg, tail = s[i:j - 1], " ".join(s[j:j + 160].split())
        multi = arg.lstrip().startswith("[") and not re.match(r'\s*\[\s*["\w]+\s*\]', arg)
        if not multi and "kind=" not in arg and CUT_AFTER.match(tail):
            bad.append(f"{path}:{s.count(chr(10), 0, m.start()) + 1}")
    assert not bad, f"ordenação de uma chave, sem kind=\"stable\", decide quem fica: {bad}"
