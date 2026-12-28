"""3ª conferência do PR #52 — achado próprio: duas execuções do backtest com a MESMA base davam resultados diferentes
(4.201 × 4.207 linhas de produção; 1.767 × 1.769 contratações) e a conclusão com controles trocava de lado:
[0,2; 10,1] numa, [−0,4; 11,1] na outra. Causas: a linha principal do jogador era decidida por empate nos minutos e o
sorteio do bootstrap dependia da ORDEM das linhas."""

import re
from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest

from src.validation import backtest as B
from tests.test_r29_validacao import TEAMS, _make_db

CUT = "2024-07-01"


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    """Liga sintética com EMPATES de verdade: metade dos jogos numa copa, com os mesmos minutos e outra função."""
    d = tmp_path_factory.mktemp("repro")
    start = date(2023, 1, 2)
    moves = {i: ((start + timedelta(days=7 * (70 + 2 * i))).isoformat(), TEAMS[(i % 6 + 3) % 6]) for i in range(0, 24, 2)}
    db, _ = _make_db(d, moves=moves)
    g, m = B.load_games(db, "2023-01-01")
    odd = g.groupby("core").cumcount() % 2 == 1
    g.loc[odd, "comp"] = "Copa Sintética"
    g.loc[odd, "role"] = "RW"
    return g, m


def _same(a: pd.DataFrame, b: pd.DataFrame) -> None:
    pd.testing.assert_frame_equal(a.set_index("core").sort_index(), b.set_index("core").sort_index(), check_exact=False,
                                  rtol=1e-9)


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_estado_e_resultado_nao_dependem_da_ordem_das_linhas(base, seed):
    g, m = base
    w = B._window(g, "2023-07-02", CUT).groupby(["core", "comp", "season"])["minutes"].sum()
    top = w.groupby("core").apply(lambda x: int((x == x.max()).sum()))
    assert (top >= 2).sum() >= 10                                    # há empate de verdade na linha principal
    g2, m2 = g.sample(frac=1, random_state=seed), m.sample(frac=1, random_state=seed)
    _same(B.state_at(g, m, CUT), B.state_at(g2, m2, CUT))
    _same(B.outcome_after(g, m, CUT), B.outcome_after(g2, m2, CUT))


def test_a_linha_principal_tem_desempate_declarado():
    ev = pd.DataFrame([
        {"core": "a", "minutes": 900, "games": 10, "comp": "Liga", "family": "ST", "team_name": "X", "v": 1},
        {"core": "a", "minutes": 900, "games": 12, "comp": "Copa", "family": "WIDE", "team_name": "X", "v": 2},
        {"core": "b", "minutes": 900, "games": 10, "comp": "Liga", "family": "ST", "team_name": "Y", "v": 3},
        {"core": "b", "minutes": 900, "games": 10, "comp": "Copa", "family": "ST", "team_name": "Y", "v": 4}])
    for s in range(6):
        r = B._main_row(ev.sample(frac=1, random_state=s))
        assert r["core"].tolist() == ["a", "b"]                      # a ordem de saída também é fixa
        assert r.set_index("core")["v"].to_dict() == {"a": 2, "b": 4}


@pytest.mark.parametrize("repeated", [False, True])
def test_o_sorteio_do_bootstrap_e_por_jogador_e_nao_por_linha(repeated):
    rng = np.random.default_rng(0)
    n = 160
    x = rng.normal(size=n)
    y = x + rng.normal(size=n)
    who = [f"jogador {i // 2 if repeated else i:03d}" for i in range(n)]
    d = pd.DataFrame({"x": x, "y": y, "b": rng.normal(size=n), "who": who})
    ref = B.rank_metrics(d["x"], d["y"], d["who"], n_boot=100, seed=7)
    dref = B.paired_delta(d["x"], d["b"], d["y"], d["who"], n_boot=100, seed=7)
    for s in (1, 2, 3):
        e = d.sample(frac=1, random_state=s)
        assert B.rank_metrics(e["x"], e["y"], e["who"], n_boot=100, seed=7) == ref
        assert B.paired_delta(e["x"], e["b"], e["y"], e["who"], n_boot=100, seed=7) == dref


def test_contratacoes_dao_o_mesmo_relatorio_em_qualquer_ordem(base):
    g, m = base
    cfg = B.config()
    ref = B.transfers_backtest(g, m, cfg, n_boot=60, min_n=5)
    assert ref["n"] >= 8 and ref["regra_do_titular"]["n"] >= 5
    for s in (1, 2):
        got = B.transfers_backtest(g.sample(frac=1, random_state=s), m.sample(frac=1, random_state=s), cfg, n_boot=60,
                                   min_n=5)
        assert got == ref


def test_conclusao_no_limite_do_zero_nao_vira_o_sinal_resiste():
    """[0,2; 10,1] com 300 sorteios não é "resiste": a ponta do intervalo muda de sinal com outro sorteio."""
    def rt(range_lo):
        return {"resultado": {"margem_+0": {"status": B.ASSOC_POS, "pct_virou_jogador_passa": 69.9,
                                            "pct_virou_jogador_barrado": 60.8, "diferenca_pontos": 9.1}},
                "controles": {"reguas_simples": {"regua_do_nucleo": {"diferenca_pontos": 9.1},
                                                 "regua_por_minutos": {"diferenca_pontos": 5.0}},
                              "estratificada": {"diferenca_ic95": [0.2, 10.1], "ponta_ic95_erro_do_sorteio": range_lo},
                              "ajustada": {"efeito_ic95": [2.0, 10.8], "ponta_ic95_erro_do_sorteio": [1.6, 2.4]}}}

    limit = B.rule_conclusion(rt([-0.4, 0.8]))
    assert "no limite" in limit and "exploratório" in limit and "resiste aos controles e" not in limit
    assert "resiste aos controles" in B.rule_conclusion(rt([0.1, 0.5]))


def test_a_ponta_do_intervalo_traz_o_erro_do_sorteio():
    rng = np.random.default_rng(1)
    few = B._ci_edge(rng.normal(5, 2.7, 300).tolist())
    many = B._ci_edge(rng.normal(5, 2.7, 5000).tolist())
    assert few[0] < -0.29 < few[1] and many[0] < -0.29 < many[1]     # 5 − 1,96 × 2,7 = −0,29
    assert (many[1] - many[0]) < (few[1] - few[0]) / 2
    assert B._ci_edge([1.0] * 5) is None


def test_nenhum_corte_com_ordenacao_instavel_no_backtest():
    for path in ("src/validation/backtest.py", "src/scout/evaluation.py"):
        s = open(path, encoding="utf-8").read()
        bad = []
        for m in re.finditer(r"sort_values\(", s):
            i = j = m.end()
            depth = 1
            while depth and j < len(s):
                depth += {"(": 1, ")": -1}.get(s[j], 0)
                j += 1
            arg = s[i:j - 1]
            if arg.strip() and "kind=" not in arg and not arg.lstrip().startswith("["):
                bad.append(f"{path}:{s.count(chr(10), 0, m.start()) + 1}")
        assert not bad, f"ordenação de uma chave sem `kind=\"stable\"`: {bad}"
