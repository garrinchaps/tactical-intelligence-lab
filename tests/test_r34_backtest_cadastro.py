"""3ª conferência do PR #52 — o backtest com o cadastro real: contratação de verdade, valor e idade da ÉPOCA, clube sem
números por jogador = lacuna (nunca 0 minuto) e corte exato em todas as contratações."""

import numpy as np
import pandas as pd
import pytest

from src.validation import backtest as B
from tests.test_r29_validacao import CUT, TEAMS, _make_db, _name

T_DATE = "2024-08-26"


def _tm(rows):
    cols = ["transfermarkt_id", "nome", "data", "de_clube", "para_clube", "de_clube_id", "para_clube_id", "taxa_eur"]
    ids = {t: i + 1 for i, t in enumerate(TEAMS)}
    return pd.DataFrame([(tid, _name(i), d, a, b, ids.get(a, 90), ids.get(b, 91), None) for tid, i, d, a, b in rows],
                        columns=cols)


def _names(n=60, births=None):
    births = births or {}
    return pd.DataFrame({"transfermarkt_id": range(100, 100 + n), "nome": [_name(i) for i in range(n)],
                         "nascimento": [births.get(i, "2000-01-01") for i in range(n)]})


@pytest.fixture()
def base(tmp_path):
    moves = {0: (T_DATE, TEAMS[3]), 6: (T_DATE, TEAMS[4]), 13: (T_DATE, TEAMS[0])}
    db, _ = _make_db(tmp_path, moves=moves, name="cad.db")
    trf = _tm([(100, 0, T_DATE, TEAMS[0], TEAMS[3]), (106, 6, T_DATE, TEAMS[0], TEAMS[4]),
               (113, 13, T_DATE, TEAMS[1], TEAMS[0])])
    return db, trf


def test_clube_novo_so_com_placar_e_lacuna_nao_zero(base):
    """O clube novo tem jogos na base, mas só com PLACAR (sem números por jogador): ninguém sabe se ele jogou. Antes
    entrava com 0 minuto = "não virou jogador"."""
    db, trf = base
    g, m = B.load_games(db, "2023-01-01")
    assert ((m["day"] >= T_DATE) & ((m["home_team_name"] == TEAMS[3]) | (m["away_team_name"] == TEAMS[3]))).sum() > 20
    g = g[~((g["team_name"] == TEAMS[3]) & (g["day"] >= T_DATE))]
    D, excl = B._transfer_rows(g, m, B.config(), B.transfers_from_tm(trf), None, {}, None)
    assert TEAMS[3] not in set(D["para"]) and excl["sem_cobertura"] == 1
    # com 4 jogos medidos em um ano, 900 minutos são impossíveis pela cobertura: também é lacuna
    g2, _ = B.load_games(db, "2023-01-01")
    days = sorted(set(g2.loc[(g2["team_name"] == TEAMS[3]) & (g2["day"] >= T_DATE), "day"]))
    g2 = g2[~((g2["team_name"] == TEAMS[3]) & (g2["day"] >= T_DATE)) | g2["day"].isin(days[:4])]
    D2, excl2 = B._transfer_rows(g2, m, B.config(), B.transfers_from_tm(trf), None, {}, None)
    assert TEAMS[3] not in set(D2["para"]) and excl2["sem_cobertura"] == 1


def test_time_so_com_placar_depois_do_corte_e_desconhecido(base):
    db, _ = base
    g, m = B.load_games(db, "2023-01-01")
    who = g.loc[(g["team_name"] == TEAMS[2]) & (g["day"] < CUT), "core"].unique()
    g = g[~((g["team_name"] == TEAMS[2]) & (g["day"] >= CUT))]           # placar continua em `m`
    out = B.cutoff_rows(g, m, CUT, B.config())
    after = out["linhas"].set_index("core").loc[who, "minutos_depois"]
    assert after.isna().all() and out["contagens"]["sem_cobertura_depois"] == len(who)


def test_volta_de_emprestimo_sai_e_identidade_vale_pelo_clube_do_emprestimo(tmp_path):
    """Emprestado A→B, volta B→A em 30/06 e é vendido A→C no dia seguinte: jogou o ano por B, não por A. A volta não é
    contratação e a venda é medida (o cadastro prova que ele era o jogador de B)."""
    db, _ = _make_db(tmp_path, moves={0: ("2024-07-01", TEAMS[3])}, name="emp.db")       # atleta 0 joga por TEAMS[0] antes
    trf = _tm([(100, 0, "2023-02-01", TEAMS[5], TEAMS[0]), (100, 0, "2024-06-30", TEAMS[0], TEAMS[5]),
               (100, 0, "2024-07-01", TEAMS[5], TEAMS[3])])
    g, m = B.load_games(db, "2023-01-01")
    res = B.transfers_backtest(g, m, B.config(), transfers=trf, n_boot=20)
    assert res["cadastro"]["volta_de_emprestimo"] == 1 and res["cadastro"]["contratacoes"] == 2
    assert res["n"] == 1 and res["exclusoes"]["identidade_nao_confirmada"] == 0
    assert res["exclusoes"]["antes_da_base"] == 1                          # a de 2023 não tem um ano de jogos antes


def test_valor_e_idade_da_epoca(base):
    db, trf = base
    from src.validation import market_history as MH

    vals = pd.DataFrame({"transfermarkt_id": [100, 100, 100, 106], "data": ["2024-05-01", "2024-08-01", "2024-08-26",
                                                                             "2025-01-01"],
                         "valor_mercado_eur": [1e6, 3e6, 99e6, 50e6]})
    nm = _names(births={0: "2003-08-26", 6: "1990-01-01"})
    nm = pd.concat([nm, pd.DataFrame({"transfermarkt_id": [999], "nome": [_name(0)], "nascimento": ["1980-01-01"]})])
    mk = MH.Market(vals, nm)                                 # o atleta 0 tem homônimo no cadastro: vale o id
    g, m = B.load_games(db, "2023-01-01")
    T = B.transfers_from_tm(trf)
    X = B._transfer_rows(g, m, B.config(), T, mk, {}, None, mode="exato")[0].set_index("jogador")
    Q = B._transfer_rows(g, m, B.config(), T, mk, {}, None, mode="trimestre")[0].set_index("jogador")
    assert X.loc[_name(0), "valor"] == pytest.approx(np.log1p(3e6))       # o de 26/08 é do próprio dia: não entra
    assert Q.loc[_name(0), "valor"] == pytest.approx(np.log1p(1e6))       # corte em 01/07
    assert X.loc[_name(0), "idade"] == 21.0 and X.loc[_name(6), "idade"] > 34
    assert pd.isna(X.loc[_name(6), "valor"])                              # só tem valor publicado DEPOIS
    assert "titular_valor" in X and "titular_idade" in X


def test_regua_por_valor_e_diferenca_pareada():
    """A comparação que decide: régua − régua simples nas MESMAS contratações, com intervalo próprio."""
    rng = np.random.default_rng(12)
    n = 700
    val, tv = rng.normal(15, 1, n), rng.normal(15, 1, n)
    D = pd.DataFrame({"core": [f"p{i}" for i in range(n)], "modelo": rng.normal(60, 6, n),
                      "titular_modelo": rng.normal(60, 6, n), "minutos": rng.uniform(300, 3000, n),
                      "titular_minutos_total": rng.uniform(300, 3000, n), "nota_anterior": rng.normal(6.8, .2, n),
                      "titular_nota_anterior": rng.normal(6.8, .2, n), "valor": val, "titular_valor": tv,
                      "familia": rng.choice(["ST", "CB"], n), "idade": rng.uniform(18, 34, n), "nota_novo": np.nan,
                      "sucesso": (val - tv + rng.normal(0, 1, n)) > 0})
    D["minutos_novo"] = np.where(D["sucesso"], 1500, 200)
    r = B.starter_rule(D, n_boot=300)
    c = r["controles"]
    assert c["reguas_simples"]["regua_por_valor"]["diferenca_pontos"] > 30
    assert c["mesmas_contratacoes"] == n and set(c["diferenca_nas_mesmas"]) == set(c["reguas_simples"])
    p = c["regua_menos_simples"]["regua_por_valor"]
    assert p["n"] == n and p["ic95"][1] < 0                               # o valor separa MAIS, com margem
    assert "margem_-2" in r["resultado"]                                  # a margem do Top 5
    assert "valor" in r["conclusao"]                                      # dito na conclusão, não escondido
    # sem valor na base: a régua some da lista comparável, e as outras três continuam comparadas
    c2 = B.starter_rule(D.drop(columns=["valor", "titular_valor"]), n_boot=50)["controles"]
    assert c2["reguas_simples"]["regua_por_valor"]["status"] == "indisponível" and c2["mesmas_contratacoes"] == n


def test_idade_da_epoca_entra_no_ajuste():
    """Confusão pela idade: jovens têm nota melhor E jogam mais; sem a idade o efeito "resiste", com ela some."""
    rng = np.random.default_rng(3)
    n = 1500
    idade = rng.uniform(17, 36, n)
    mod = 60 + (27 - idade) * 1.2 + rng.normal(0, 3, n)
    D = pd.DataFrame({"core": [f"p{i}" for i in range(n)], "modelo": mod, "titular_modelo": rng.normal(60, 4, n),
                      "minutos": rng.uniform(900, 3000, n), "familia": "ST", "idade": idade, "nota_novo": np.nan,
                      "sucesso": rng.random(n) < 1 / (1 + np.exp((idade - 27) / 2.5))})
    D["minutos_novo"] = np.where(D["sucesso"], 1500, 200)
    com = B.starter_rule(D, n_boot=200)["controles"]
    sem = B.starter_rule(D.drop(columns="idade"), n_boot=200)["controles"]
    assert sem["ajustada"]["efeito_ic95"][0] > 0 and com["ajustada"]["efeito_ic95"][0] <= 0
    assert "idade" in com["ajustada"]["modelo"] and "idade" not in sem["ajustada"]["modelo"]
    assert com["ajustada"]["com_idade"] == n and "indisponível" in sem["nota"]


@pytest.mark.parametrize("workers", [1, 2])
def test_corte_exato_em_todas_as_contratacoes(tmp_path, workers):
    days = ["2024-07-08", "2024-08-26", "2024-09-02", "2024-10-07", "2024-11-04"]
    moves = {i: (d, TEAMS[(i + 3) % 6]) for i, d in zip((0, 6, 13, 20, 27), days)}
    db, _ = _make_db(tmp_path, moves=moves, name=f"x{workers}.db")
    trf = _tm([(100 + i, i, d, TEAMS[i % 6], to) for i, (d, to) in moves.items()])
    rep = B.run(db, [CUT], B.config(), n_boot=20, transfers=trf, valuations=pd.DataFrame(), names=_names(),
                use_lake=False, exact_dates=-1, workers=workers)
    c = rep["contratacoes"]
    assert c["corte"] == B.CUT_LABEL["exato"] and c["n"] == 5
    assert c["sensibilidade_do_corte"]["datas"] == 5 and c["sensibilidade_do_corte"]["n"] == 5
    g, m = B.load_games(db, "2023-01-01")
    want, _ = B._transfer_rows(g, m, B.config(), B.transfers_from_tm(trf), None, {}, None, mode="exato")
    assert c["resultado"]["mediana_minutos_novo"] == round(want["minutos_novo"].median())
    assert rep["contratacoes_pelos_jogos"]["n"] >= 1                      # o método antigo ao lado, para comparar


def test_resumo_publico_diz_base_e_conta_e_nao_traz_valor_individual(base):
    db, trf = base
    trf["taxa_eur"] = 8765432.0
    vals = pd.DataFrame({"transfermarkt_id": [100], "data": ["2024-01-01"], "valor_mercado_eur": [7654321.0]})
    rep = B.run(db, [CUT], B.config(), n_boot=20, transfers=trf, valuations=vals, names=_names(), use_lake=False)
    md = B.summary_md(rep)
    assert "Por função" in md and "Atuações por temporada" in md and "Cadastro de transferências" in md
    assert not any(v in md for v in ("7654321", "7.654.321", "15.85", "8765432", "8.765.432"))     # nem log(valor)
    for e in rep["contratacoes"].get("maiores_erros", []):
        assert set(e) == {"jogador", "data", "de", "para", "colocacao_prevista", "colocacao_real"}
    t = rep["cobertura"]
    assert sum(r["atuacoes"] for r in t["por_temporada"]) == t["atuacoes"] == sum(r["atuacoes"] for r in t["por_funcao"])


def test_processo_travado_nao_perde_a_medicao(tmp_path, monkeypatch):
    """Um filho que não responde: o resto é feito em sequência e o resultado é o mesmo."""
    days = ["2024-07-08", "2024-08-26", "2024-09-02", "2024-10-07"]
    moves = {i: (d, TEAMS[(i + 3) % 6]) for i, d in zip((0, 6, 13, 20), days)}
    db, _ = _make_db(tmp_path, moves=moves, name="trava.db")
    trf = _tm([(100 + i, i, d, TEAMS[i % 6], to) for i, (d, to) in moves.items()])
    g, m = B.load_games(db, "2023-01-01")
    T = B.transfers_from_tm(trf)
    want = B._transfer_rows(g, m, B.config(), T, None, {}, None, mode="exato")[0]
    monkeypatch.setattr(B, "JOB_TIMEOUT_S", 0.001)
    said = []
    got = B._transfer_rows(g, m, B.config(), T, None, {}, None, mode="exato", workers=2, say=said.append)[0]
    pd.testing.assert_frame_equal(got, want)
    assert any("sequência" in s for s in said)


def test_sorteio_vetorizado_da_os_mesmos_numeros_do_antigo():
    """As contas em bloco são só mais rápidas: mesmas reamostras, mesmos números que refazer a conta em cada cópia."""
    rng = np.random.default_rng(5)
    n = 240
    who = np.array([f"p{i:03d}" for i in rng.integers(0, 170, n)])                  # jogador com 1 a 5 linhas
    ok, suc = rng.random(n) < .4, rng.random(n) < .55
    strata = rng.integers(0, 6, n)
    X = np.column_stack([ok.astype(float), rng.normal(size=n), rng.normal(size=n)])
    idx = B._boot_indices(who, 60, 7)
    a = B._sep_draws({"r": ok}, suc, who, 60, 7)["r"]
    assert np.allclose(a, [B._sep(ok[i], suc[i]) for i in idx])
    b = B._stratified_draws(ok, suc, strata, who, 60, 7)
    assert np.allclose(b, [B._stratified_diff(ok[i], suc[i], strata[i])[0] for i in idx])
    c = B._logit_draws(X, suc.astype(float), who, 60, 7)
    assert np.allclose(c, [B._logit_effect(X[i], suc[i].astype(float)) for i in idx], atol=1e-4)


def test_contratacao_antes_do_corte_principal_usa_o_ano_inteiro(tmp_path, monkeypatch):
    """O corte principal é dezembro e a contratação é de julho: o ano de jogos dela começa ANTES do que se carregava
    (um ano antes do corte principal). Os minutos e a nota saíam de meio histórico, sem aviso."""
    db, _ = _make_db(tmp_path, moves={0: ("2024-07-01", TEAMS[3])}, name="meio.db")
    trf = _tm([(100, 0, "2024-07-01", TEAMS[0], TEAMS[3])])
    g, _m = B.load_games(db, "2023-01-01")
    me = g[(g["player_name"] == _name(0)) & (g["day"] >= "2023-07-02") & (g["day"] < "2024-07-01")]["minutes"].sum()
    seen, orig = [], B.starter_rule
    monkeypatch.setattr(B, "starter_rule", lambda D, *a, **k: (seen.append(D), orig(D, *a, **k))[1])
    B.run(db, ["2024-12-02"], B.config(), n_boot=20, transfers=trf, valuations=pd.DataFrame(), names=_names(),
          use_lake=False, exact_dates=-1)
    assert seen[0]["minutos"].tolist() == [me] and me > 4000


@pytest.mark.parametrize("mode", ["trimestre", "exato"])
def test_cadastro_do_futuro_nao_muda_o_passado(base, mode):
    """Valores publicados, transferências e fim de empréstimo de DEPOIS da data não mexem em nada do que se sabia antes."""
    from src.validation import market_history as MH

    db, trf = base
    g, m = B.load_games(db, "2023-01-01")
    vals = pd.DataFrame({"transfermarkt_id": [100 + i for i in range(40)], "data": "2024-05-01",
                         "valor_mercado_eur": np.linspace(1e6, 9e6, 40)})
    late = pd.DataFrame({"transfermarkt_id": [100 + i for i in range(40)] * 2, "data": [T_DATE] * 40 + ["2025-02-02"] * 40,
                         "valor_mercado_eur": 9e8})
    more = _tm([(100, 0, "2024-12-01", TEAMS[3], TEAMS[5]), (106, 6, "2025-06-30", TEAMS[4], TEAMS[0]),
                (113, 13, "2027-06-30", TEAMS[0], TEAMS[1])])
    prior = ["core", "data", "para", "modelo", "minutos", "valor", "idade", "titular", "titular_valor", "titular_idade"]
    out = []
    for v, t in ((vals, trf), (pd.concat([vals, late]), pd.concat([trf, more], ignore_index=True))):
        T = B.transfers_from_tm(t, "2025-12-22")
        D, _ = B._transfer_rows(g, m, B.config(), T, MH.Market(v, _names()), {}, None, mode=mode)
        out.append(D[D["data"] == T_DATE].sort_values("core")[prior].reset_index(drop=True))
    assert len(out[0]) == 3 and out[0]["valor"].notna().all() and out[0]["titular_valor"].notna().any()
    pd.testing.assert_frame_equal(*out)


def test_json_do_registro_publico_nao_tem_nome_de_atleta(base):
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    from scripts.validacao_backtest import aggregated
    import json

    db, trf = base
    rep = B.run(db, [CUT], B.config(), n_boot=20, transfers=trf, valuations=pd.DataFrame(), names=_names(),
                use_lake=False, exact_dates=-1)
    out = json.dumps(aggregated(json.loads(json.dumps(rep, default=str))), ensure_ascii=False)
    assert "Atleta" in json.dumps(rep, default=str, ensure_ascii=False)          # o completo tem casos com nome
    assert "Atleta" not in out and "regua_menos_simples" in out and "contextos" in out
