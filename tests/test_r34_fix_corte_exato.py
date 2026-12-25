"""Revisão do ChatGPT no PR #52, P1-2: o estado era reconstruído no início do TRIMESTRE da transferência, não na data.
O modo exato usa só jogos com data < t (inclui o que houve entre o início do trimestre e t, nunca t nem depois)."""

import pandas as pd

from src.validation import backtest as B
from tests.test_r29_validacao import TEAMS, _make_db, _name


def test_corte_por_modo():
    assert B.cut_for("2024-08-17", "trimestre") == "2024-07-01"
    assert B.cut_for("2024-08-17", "exato") == "2024-08-17"
    try:
        B.cut_for("2024-08-17", "mensal")
        assert False, "modo desconhecido devia falhar"
    except ValueError:
        pass


def test_exato_ve_o_trimestre_e_nunca_a_propria_data(tmp_path):
    """Transferência em 26/08/2024. Entre 01/07 e 26/08 o atleta 0 ainda joga pelo Aurora: o corte exato conta esses
    jogos (mais minutos e jogos), o trimestral não; jogos de 26/08 em diante nunca entram."""
    t = "2024-08-26"
    db, _ = _make_db(tmp_path, moves={0: (t, TEAMS[4])}, name="e.db")
    g, m = B.load_games(db, "2023-01-01")
    trf = pd.DataFrame({"nome": [_name(0)], "data": [t], "de_clube": [TEAMS[0]], "para_clube": [TEAMS[4]]})
    T = B.transfers_from_tm(trf)
    Q, _ = B._transfer_rows(g, m, B.config(), T, None, {}, None, mode="trimestre")
    X, _ = B._transfer_rows(g, m, B.config(), T, None, {}, None, mode="exato")
    assert Q["corte_usado"].iloc[0] == "2024-07-01" and X["corte_usado"].iloc[0] == t
    me = g[g["player_name"] == _name(0)]
    between = me[(me["day"] >= "2024-07-01") & (me["day"] < t)]["minutes"].sum()
    assert between > 0
    lo = B._shift(t, -B.LOOKBACK_DAYS)
    expect = me[(me["day"] >= lo) & (me["day"] < t)]["minutes"].sum()
    assert X["minutos"].iloc[0] == expect                    # exatamente os jogos < t (nenhum de t em diante)
    assert me[me["day"] == t]["minutes"].sum() > 0           # havia jogo NA data: ficou de fora
    assert X["minutos"].iloc[0] > Q["minutos"].iloc[0] - 1e-9


def test_sensibilidade_mede_as_mesmas_transferencias(tmp_path):
    moves = {0: ("2024-08-26", TEAMS[3]), 6: ("2024-08-26", TEAMS[4]), 13: ("2024-08-26", TEAMS[0])}
    db, _ = _make_db(tmp_path, moves=moves, name="s.db")
    g, m = B.load_games(db, "2023-01-01")
    trf = pd.DataFrame({"nome": [_name(i) for i in moves], "data": ["2024-08-26"] * 3,
                        "de_clube": [TEAMS[0], TEAMS[0], TEAMS[1]], "para_clube": [TEAMS[3], TEAMS[4], TEAMS[0]]})
    sc = B.cut_sensitivity(g, m, B.config(), B.transfers_from_tm(trf), n_dates=5)
    assert sc["datas"] == 1 and sc["n"] == 3
    assert sc["status"].startswith("inconclusivo")           # 3 transferências: dito
    assert 0 <= sc["decisao_igual_pct"] <= 100
    res = {"regra_do_titular": {}, "corte": B.CUT_LABEL["trimestre"], "sensibilidade_do_corte": sc}
    md = "\n".join(B._starter_md(res))
    assert "Sensibilidade do corte" in md and "trimestre" in md


def test_titular_mudou_e_a_pessoa_nao_os_minutos(tmp_path):
    """No corte exato os minutos do titular crescem; isso não é "trocar de titular"."""
    moves = {0: ("2024-08-26", TEAMS[3]), 6: ("2024-08-26", TEAMS[4]), 13: ("2024-08-26", TEAMS[0])}
    db, _ = _make_db(tmp_path, moves=moves, name="p.db")
    g, m = B.load_games(db, "2023-01-01")
    trf = pd.DataFrame({"nome": [_name(i) for i in moves], "data": ["2024-08-26"] * 3,
                        "de_clube": [TEAMS[0], TEAMS[0], TEAMS[1]], "para_clube": [TEAMS[3], TEAMS[4], TEAMS[0]]})
    T = B.transfers_from_tm(trf)
    Q, _ = B._transfer_rows(g, m, B.config(), T, None, {}, None, mode="trimestre")
    X, _ = B._transfer_rows(g, m, B.config(), T, None, {}, None, mode="exato")
    assert Q["titular"].notna().any()
    sc = B.cut_sensitivity(g, m, B.config(), T, n_dates=5)
    same = (Q.set_index("core")["titular"] == X.set_index("core")["titular"]).mean()
    assert sc["titular_mudou_pct"] == round(100 * (1 - same), 1)
    assert sc["minutos_do_titular_mudaram_pct"] >= sc["titular_mudou_pct"]
