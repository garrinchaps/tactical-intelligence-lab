"""3ª conferência do PR #52 — qual motor acerta mais em cada contexto: a PORTA DE ENTRADA de cada um nas contratações reais,
com a referência que os motores usam (o mais bem avaliado da posição), sem chamar de "barrado" quem não dá para conferir."""

import numpy as np
import pandas as pd
import pytest

from src.recruitment import opportunities as OP
from src.scout.evaluation import FAMILY_OF
from src.scout.trace import Trace
from src.validation import backtest as B
from src.validation import gates as GT
from tests.test_r34_comparacao_motores import ROSTER, cell, market


def signings(n=1200, seed=1, por="nota"):
    """Contratações sintéticas em que o que decide é `por` (a distância ao titular em nota ou em minutos)."""
    rng = np.random.default_rng(seed)
    me, ref = rng.normal(50, 9, n), rng.normal(50, 9, n)
    mins, tmin = rng.uniform(500, 3400, n), rng.uniform(500, 3400, n)
    drive = (me - ref) / 9 if por == "nota" else (mins - tmin) / 900
    return pd.DataFrame({
        "core": [f"p{i}" for i in range(n)], "data": "2025-01-10", "para": "Clube", "modelo": me, "melhor_modelo": ref,
        "segundo_modelo": ref - 3, "minutos": mins, "titular_minutos_total": tmin, "nota_anterior": rng.normal(6.8, .2, n),
        "titular_nota_anterior": rng.normal(6.8, .2, n), "valor": rng.normal(14, 1, n), "titular_valor": rng.normal(14, 1, n),
        "idade": rng.uniform(22, 30.9, n), "familia": rng.choice(["ST", "CB", "FB"], n),
        "competicao": rng.choice(["Premier League", "Brasileirão Série B"], n), "sucesso": drive + rng.normal(0, .9, n) > 0})


def bands(u, c):
    r = OP.scan(u, c.grupo, c.clube, c.financas, c.notas, club_aliases=c.aliases, refs=c.refs, per_band=4, trace=Trace())
    return {x["_linha"]: k for k, names in r["faixas"].items() for x in names}


@pytest.mark.parametrize("papel", ["CB", "RB", "CM", "ST"])
def test_a_porta_e_condicao_necessaria_do_motor(papel):
    """Ninguém que o motor aceitou aparece barrado pela porta dele — fora as exceções que o passado não guarda."""
    from src.validation import engine_compare as EC

    for seed in (3, 4, 5):
        u = market(seed=seed)
        c = cell(u, papel)
        q = ROSTER.loc[ROSTER["papel"] == papel, "qualidade"].sort_values(ascending=False).tolist()
        D = pd.DataFrame({"modelo": u["qualidade"], "idade": u["idade"], "minutos": u["minutos_12m"].fillna(0),
                          "familia": FAMILY_OF[papel], "melhor_modelo": q[0], "segundo_modelo": q[1] if q[1:] else np.nan})
        for m, run in EC.run_all(u, c).items():
            dec = GT.decide(D, GT.engine_gates()[m])
            wrong = [i for i in run.ordem if dec.at[i, "decisao"] == GT.BARRED]
            if m == "A":                                  # a faixa "barato" é de reserva: não passa pela porta de titular
                wrong = [i for i in wrong if bands(u, c)[i] != "barato"]
            assert run.ordem and not wrong, (m, papel, dec.loc[wrong].to_dict("records"))
            if m in "BC":                                 # e quem ele tirou por nível a porta também não deixa passar
                low = [i for i, (stage, _) in run.trace.fora.items() if stage == "nivel"]
                assert (low or m == "C") and not (dec.loc[low, "decisao"] == GT.PASS).any(), (m, papel)


def test_o_que_nao_da_para_conferir_e_indeterminado_nunca_barrado():
    g = GT.engine_gates()
    row = {"modelo": 50.0, "melhor_modelo": 60.0, "segundo_modelo": 58.0, "idade": 27.0, "minutos": 2000.0, "familia": "ST"}
    D = pd.DataFrame([row, {**row, "modelo": np.nan}, {**row, "melhor_modelo": np.nan}, {**row, "idade": np.nan},
                      {**row, "idade": 20.5}, {**row, "idade": 38.0, "melhor_modelo": np.nan}, {**row, "minutos": 60.0}])
    a, c, d = (GT.decide(D, g[k]) for k in "ACD")
    assert a["decisao"].tolist() == [GT.BARRED, GT.UNKNOWN, GT.UNKNOWN, GT.UNKNOWN, GT.UNKNOWN, GT.UNKNOWN, GT.BARRED]
    assert "potencial" in a.at[4, "motivo"] and a.at[6, "motivo"] == "minutos"
    assert c.at[4, "decisao"] == GT.BARRED and c.at[5, "decisao"] == GT.UNKNOWN      # o Recrutamento não tem exceção do jovem
    # as Joias não olham o elenco: só a idade decide
    assert d["decisao"].tolist() == [GT.BARRED] * 3 + [GT.UNKNOWN, GT.PASS, GT.BARRED, GT.BARRED]


def test_com_duas_vagas_a_referencia_do_raio_x_e_o_segundo_zagueiro():
    D = pd.DataFrame({"modelo": 55.0, "melhor_modelo": 60.0, "segundo_modelo": [54.0, np.nan, 54.0], "idade": 27.0,
                      "minutos": 2000.0, "familia": ["CB", "CB", "ST"]})
    g = GT.engine_gates()
    assert GT.decide(D, g["A"])["decisao"].tolist() == [GT.PASS, GT.BARRED, GT.BARRED]
    assert (GT.decide(D, g["B"])["decisao"] == GT.BARRED).all()                      # o Top 5 compara com o melhor


def test_margem_convertida_para_a_escala_da_nota_do_passado():
    D = pd.DataFrame({"modelo": [55.0], "melhor_modelo": [60.0], "segundo_modelo": np.nan, "idade": 27.0, "minutos": 2000.0,
                      "familia": "ST"})
    g = GT.engine_gates()["C"]                                                       # 3 pontos de overall abaixo
    assert GT.decide(D, g)["decisao"].tolist() == [GT.BARRED] and GT.decide(D, g, 2.0)["decisao"].tolist() == [GT.PASS]
    rng = np.random.default_rng(1)
    q = rng.normal(65, 5, 3000)
    u = pd.DataFrame({"qualidade": q, "nota_rankings": 40 + (q - 65) * 2, "minutos_12m": 1500.0})
    u.loc[:500, "minutos_12m"], u.loc[:500, "nota_rankings"] = 100.0, 0.0            # quem quase não jogou não entra na conta
    s = GT.scale_from(u)
    assert s["escala"] == pytest.approx(2.0, abs=.01) and s["n"] == 2499
    assert GT.scale_from(u.head(20)) is None and GT.scale_from(None) is None


@pytest.mark.parametrize("por,sinal", [("nota", 1), ("minutos", -1)])
def test_mesmo_numero_de_nomes_diz_o_que_a_nota_acrescenta(por, sinal):
    r = GT.evaluate(signings(por=por), n_boot=400)
    a = next(x for x in r["geral"] if x["motor"] == "A")
    v = a["mesmo_volume"]["minutos"]
    assert v["k"] == a["passa"] and v["n"] == a["elegiveis"]
    assert sinal * v["diferenca"] > 10 and sinal * v["ic95"][0 if sinal > 0 else 1] > 0
    assert v["veredito"] == ("a porta acerta mais" if sinal > 0 else "só minutos acerta mais")
    assert a["passa"] + a["barrado"] + sum(a["indeterminado"].values()) == a["n"] == 1200
    assert sum(a["barrado_por"].values()) == a["barrado"]
    assert (a["ic95"][0] > 0) == (por == "nota")


def test_volume_no_sorteio_e_a_mesma_conta_refeita_com_as_linhas_repetidas():
    rng = np.random.default_rng(5)
    n = 90
    who = np.array([f"p{i}" for i in rng.integers(0, 50, n)])
    y, ok, s = (rng.random(n) < .5).astype(float), rng.random(n) < .4, rng.permutation(n).astype(float)
    pt, dr = GT._volume(ok, y, s, who, n_boot=25, seed=7)
    for i, ix in enumerate(B._boot_indices(who, 25, 7)):
        k = int(ok[ix].sum())
        top = y[ix][np.argsort(-s[ix], kind="stable")][:k]
        assert dr["porta"][i] == pytest.approx(y[ix][ok[ix]].mean()) and dr["simples"][i] == pytest.approx(top.mean())
        assert dr["base"][i] == pytest.approx(y[ix].mean())
    assert pt["porta"] == pytest.approx(y[ok].mean())


def test_sem_sinal_a_correcao_segura_o_acaso_nos_contextos():
    D = signings(n=2400, seed=8)
    D["sucesso"] = np.random.default_rng(80).random(len(D)) < .55
    r = GT.evaluate(D, n_boot=300)
    tested = [x for x in r["contextos"] if "ic95" in x]
    assert len(tested) >= 20 and not any(x["demonstrado"] for x in tested)
    assert all(x["n"] >= x["passa"] for x in r["contextos"])


def test_distancia_ao_titular_por_faixa_fecha_a_conta():
    D = signings()
    D.loc[:99, "melhor_modelo"] = np.nan
    f = GT.evaluate(D, n_boot=100)["por_distancia"]
    assert sum(x["n"] for x in f["faixas"]) == 1100 == f["n"] and f["auc"] > .6
    pct = [x["acerto"] for x in f["faixas"] if x["n"] >= 40]
    assert pct[-1] > pct[0] + 25                                                     # quanto melhor que o titular, mais jogou


def test_valorizacao_so_com_valor_publicado_depois():
    from src.validation import market_history as MH

    vals = pd.DataFrame({"transfermarkt_id": [1, 1, 2, 2, 3, 4, 4],
                         "data": ["2024-12-01", "2025-11-01", "2024-12-01", "2025-02-01", "2024-12-01", "2024-12-01",
                                  "2025-09-01"], "valor_mercado_eur": [1e6, 2e6, 1e6, 9e6, 1e6, 3e6, 1e6]})
    names = pd.DataFrame({"transfermarkt_id": [1, 2, 3, 4], "nome": ["Ana Um", "Bia Dois", "Cid Três", "Davi Quatro"],
                          "nascimento": "2000-01-01"})
    mk = MH.Market(vals, names)
    from src.data_lake.ids import player_core

    D = pd.DataFrame({"core": [player_core(x) for x in names["nome"]], "tid": ["1", "2", "", "4"], "data": "2025-01-10",
                      "valor": np.log1p([1e6, 1e6, 1e6, 3e6])})
    y = GT.appreciation(D, mk)
    assert y.tolist()[0] == 1.0 and y.tolist()[3] == 0.0
    assert np.isnan(y[1]) and np.isnan(y[2])                # o de fevereiro é cedo demais; o 3 não tem valor depois: lacuna


def test_referencia_e_o_mais_bem_avaliado_do_clube_na_funcao(tmp_path):
    from tests.test_r29_validacao import TEAMS, _make_db, _name
    from tests.test_r34_backtest_cadastro import T_DATE, _tm

    db, _ = _make_db(tmp_path, moves={0: (T_DATE, TEAMS[3])}, name="portas.db")
    g, m = B.load_games(db, "2023-01-01")
    cache = {}
    D, _ = B._transfer_rows(g, m, B.config(), B.transfers_from_tm(_tm([(100, 0, T_DATE, TEAMS[0], TEAMS[3])])), None, cache,
                            None, mode="exato")
    r = D.iloc[0]
    st, cm = B.state_at(g, m, T_DATE), B.club_minutes_at(g, T_DATE)
    mates = cm[(cm["team_name"] == TEAMS[3]) & (cm["family"] == r["familia"]) & (cm["minutos_clube"] >= B.STARTER_MIN)]["core"]
    rated = st.set_index("core").loc[mates, "modelo"].dropna().sort_values(ascending=False).tolist()
    assert r["jogador"] == _name(0) and len(rated) >= 2 and r["opcoes_no_clube"] == len(rated)
    assert r["melhor_modelo"] == pytest.approx(rated[0]) and r["segundo_modelo"] == pytest.approx(rated[1])
    assert r["melhor_modelo"] >= r["titular_modelo"]        # quem mais jogou pode não ser o mais bem avaliado


def test_resumo_com_denominador_e_sem_nome_de_atleta():
    D = signings()
    D["jogador"] = [f"Fulano {i}" for i in range(len(D))]
    D["valorizou"] = np.where(np.random.default_rng(2).random(len(D)) < .4, 1.0, np.nan)
    r = {"virou jogador": GT.evaluate(D, n_boot=60), "valorizou": GT.evaluate(D, "valorizou", n_boot=60)}
    md = "\n".join(GT.to_md(r, {"escala": 1.9, "n": 3000, "dp_overall": 5.0, "dp_desempenho": 9.5}))
    assert "Fulano" not in md and "nan" not in md.lower() and "a porta de entrada, não o motor inteiro" in md
    assert "de 1200" in md and "Holm" in md and "Joias U23" in md
    assert GT.evaluate(D.drop(columns=["melhor_modelo", "segundo_modelo"]), n_boot=20)["geral"][0]["passa"] == 0


def test_o_backtest_traz_as_portas_nos_dois_alvos_sem_valor_individual(tmp_path):
    from tests.test_r29_validacao import CUT, TEAMS, _make_db
    from tests.test_r34_backtest_cadastro import _names, _tm

    days = ["2024-07-08", "2024-08-26", "2024-09-02", "2024-10-07", "2024-11-04"]
    moves = {i: (d, TEAMS[(i + 3) % 6]) for i, d in zip((0, 6, 13, 20, 27), days)}
    db, _ = _make_db(tmp_path, moves=moves, name="run.db")
    trf = _tm([(100 + i, i, d, TEAMS[i % 6], to) for i, (d, to) in moves.items()])
    vals = pd.DataFrame({"transfermarkt_id": [100, 100, 106, 106], "data": ["2024-05-01", "2025-04-01"] * 2,
                         "valor_mercado_eur": [7654321.0, 8765432.0, 7654321.0, 1234567.0]})
    rep = B.run(db, [CUT], B.config(), n_boot=20, transfers=trf, valuations=vals, names=_names(), use_lake=False,
                exact_dates=-1, scale={"escala": 1.5, "n": 900, "dp_overall": 5.0, "dp_desempenho": 7.5})
    c = rep["contratacoes"]
    assert len(c["portas"]) == 2 and c["escala"]["escala"] == 1.5
    grew = c["portas"]["o valor de mercado publicado subiu (4 a 12 meses depois)"]
    assert all(x["n"] == 2 for x in grew["geral"]) and grew["escala"] == 1.5       # só quem tem valor antes e depois
    played = c["portas"]["virou jogador do clube novo (900+ min em um ano)"]
    assert all(x["passa"] + x["barrado"] + sum(x["indeterminado"].values()) == c["n"] for x in played["geral"])
    md = B.summary_md(rep)
    assert "A porta de entrada de cada motor" in md and "1 ponto de overall = 1.50" in md
    assert not any(v in md for v in ("7654321", "7.654.321", "8765432", "1234567"))
    assert "portas" not in rep.get("contratacoes_pelos_jogos", {})                 # só no método principal
