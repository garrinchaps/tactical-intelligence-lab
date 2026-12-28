"""Rodada 34 — a data de fim de contrato é do clube do CADASTRO: não vale para o clube novo, nem depois de vencida para quem segue jogando.

Reproduzido: atleta cujo contrato com o Clube Velho acabou em junho de 2026, que assinou e joga pelo Clube Novo, saía em `transfer_realism` como
"contrato cadastrado como expirado; possível agente livre", com taxa estimada 0, e com −5,8 meses de contrato no Raio-X."""

import datetime as dt

import pandas as pd
import pytest

from src.recruitment import opportunities as O
from src.scout import engine as E


def player(**k):
    base = {"nome": "Fulano", "clube": "Clube Novo", "clube_tm": "Clube Velho", "clube_observado": True, "fim_contrato": pd.Timestamp("2026-06-30"),
            "ultimo_jogo": "2026-12-14", "valor_mercado_eur": 5e6, "minutos_12m": 2000}
    return {**base, **k}


def owned(*rows, loans=None):
    return E.own_contract(pd.DataFrame(list(rows)), loans)


def test_quem_trocou_de_clube_nao_e_agente_livre_pelo_contrato_antigo():
    before = E.transfer_realism(player(), {"orcamento_proxy_eur": 3e6})
    assert before["taxa_estimada_eur"] == 0                                       # é assim que a conta lê uma data vencida
    r = owned(player()).iloc[0].to_dict()
    after = E.transfer_realism(r, {"orcamento_proxy_eur": 3e6})
    assert pd.isna(r["fim_contrato"]) and r["contrato_anterior"] == pd.Timestamp("2026-06-30") and "Clube Velho" in r["contrato_obs"]
    assert after["taxa_estimada_eur"] > 0 and "livre" not in after["base_taxa"] and O._months_left(r, dt.date(2026, 12, 25)) is None


def test_contrato_vencido_de_quem_seguiu_jogando_e_data_velha_e_nao_atleta_livre():
    r = owned(player(clube="Clube Velho", clube_observado=True), player(clube="Clube Velho", clube_observado=False)).to_dict("records")
    assert all(pd.isna(x["fim_contrato"]) and "seguiu jogando" in x["contrato_obs"] for x in r)


@pytest.mark.parametrize("row", [player(clube="Clube Velho", ultimo_jogo="2026-05-20"),                                        # parou antes de vencer
                                 player(clube="Clube Velho", fim_contrato=pd.Timestamp("2027-06-30")),                          # ainda vale
                                 player(clube="Betis", clube_tm="Real Betis Balompié", fim_contrato=pd.Timestamp("2027-06-30")),   # o mesmo clube
                                 player(clube_observado=False, fim_contrato=pd.Timestamp("2027-06-30"), clube_tm=None)])
def test_a_data_que_ainda_descreve_o_vinculo_fica(row):
    out = owned(row).iloc[0]
    assert out["fim_contrato"] == row["fim_contrato"] and not out["contrato_obs"]


def test_emprestado_conhecido_guarda_o_contrato_com_o_dono():
    loans = pd.DataFrame([{"name": "Fulano", "clube": "Clube Novo", "dono": "Clube Velho"}])
    r = owned(player(fim_contrato=pd.Timestamp("2028-06-30")), loans=loans).iloc[0]
    assert r["fim_contrato"] == pd.Timestamp("2028-06-30") and r["clube_proprietario"] == "Clube Velho" and "emprestado" in r["contrato_obs"]
    other = owned(player(nome="Beltrano", fim_contrato=pd.Timestamp("2028-06-30")), loans=loans).iloc[0]
    assert pd.isna(other["fim_contrato"]) and not other["clube_proprietario"]


def test_aplicar_duas_vezes_nao_muda_nada_e_sem_as_colunas_nao_quebra():
    once = owned(player(), player(clube="Clube Velho", fim_contrato=pd.Timestamp("2027-06-30")))
    pd.testing.assert_frame_equal(E.own_contract(once), once)
    assert E.own_contract(pd.DataFrame({"nome": ["x"]})).columns.tolist() == ["nome"]
    assert E.own_contract(pd.DataFrame()).empty


def test_os_emprestimos_ativos_da_fotmob_dizem_o_clube_de_hoje_e_o_dono(tmp_path):
    from src.data_hub.db import DataHubDB
    from src.data_hub.sources.fotmob import FotmobProvider as F

    db = DataHubDB(tmp_path / "x.db")
    assert E.active_loans(db).empty                                               # sem a tabela: nenhum empréstimo conhecido
    with db.connect() as c:
        c.execute(F.LOANS_DDL)
        c.execute(f"CREATE TABLE IF NOT EXISTS {F.TEAMS_TABLE} (name TEXT, team_id INTEGER)")
        c.executemany(f"INSERT INTO {F.TEAMS_TABLE} (name, team_id) VALUES (?, ?)", [("Clube Novo", 1), ("Clube Velho", 2)])
        c.executemany("INSERT INTO fotmob_loans VALUES (?,?,?,?,?,?,?,?)", [
            (1, 10, "Fulano", "in", "Clube Velho", "2026-08-01", "2099-06-30", "2026-12-01"),
            (2, 11, "Beltrano", "out", "Outro Clube", "2026-08-01", "2099-06-30", "2026-12-01"),
            (2, 12, "Acabou", "out", "Outro Clube", "2025-08-01", "2026-06-30", "2026-12-01")])
    got = {(r.name_, r.clube, r.dono) for r in E.active_loans(db).rename(columns={"name": "name_"}).itertuples()}
    assert got == {("Fulano", "Clube Novo", "Clube Velho"), ("Beltrano", "Outro Clube", "Clube Velho")}


# ------------------------------------------------------------------ minutos desconhecidos não são "jogou pouco"
def test_sem_minutos_conhecidos_nao_ha_desconto_por_jogar_pouco():
    fee = lambda m: E.transfer_realism(player(fim_contrato=pd.NaT, minutos_12m=m), {"orcamento_proxy_eur": 3e6})
    assert fee(300)["taxa_estimada_eur"] == pytest.approx(5e6 * .72) and fee(0)["taxa_estimada_eur"] == pytest.approx(5e6 * .72)
    assert fee(None)["taxa_estimada_eur"] == fee(2000)["taxa_estimada_eur"] == pytest.approx(5e6 * 1.18)
    assert "minutos desconhecidos" in fee(None)["base_taxa"] and "desconhecidos" not in fee(2000)["base_taxa"]


def test_o_contrato_sem_data_diz_por_que():
    from src.recruitment import market_intel as MI

    r = owned(player()).iloc[0].to_dict()
    assert "Clube Velho" in MI.contract_status(r, [])["texto"] and MI.contract_status(r, [])["situacao"] == "sem_informacao"
    assert MI.contract_status({"nome": "x"}, [])["texto"] == "contrato sem data na base"


def test_a_ficha_nao_mostra_zero_no_lugar_do_que_nao_se_sabe():
    from src.ui import player_fm as P

    assert "sem dado" in P.key_line({"minutos_12m": None}) and "minutos no ano 0" not in P.key_line({"minutos_12m": None})
    assert "minutos no ano 0" in P.key_line({"minutos_12m": 0})
    assert "Clube Velho" in P.key_line(owned(player()).iloc[0].to_dict())


@pytest.mark.parametrize("current", [True, False])
def test_a_fotografia_ja_pronta_tambem_segue_a_regra(tmp_path, monkeypatch, current):
    """A do dia (feita antes da regra) e a anterior, que a tela usa enquanto a nova não existe."""
    from src.scout import snapshot as S

    path = tmp_path / "foto.pkl"
    pd.to_pickle({"universe": pd.DataFrame([player(papel="ST", idade=25.0, _core="fulano")]), "identidade": S.IDENTITY_VERSION}, path)
    monkeypatch.setattr(S, "SNAP_PATH", path if current else tmp_path / "nao_existe.pkl")
    monkeypatch.setattr(S, "newest_old", lambda: path)
    monkeypatch.setattr(S, "_in_ui", lambda: True)
    u = S.load()["universe"]
    assert len(u) == 1 and pd.isna(u["fim_contrato"].iloc[0]) and u["contrato_anterior"].iloc[0] == pd.Timestamp("2026-06-30")
