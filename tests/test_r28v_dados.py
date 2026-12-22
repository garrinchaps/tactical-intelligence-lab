"""Rodada 28v — integridade de dados: ausente ≠ zero (TIL-DATA-095), nota ausente no XI (TIL-SQUAD-098), pesos da nota
do elenco (TIL-SQUAD-099), identidade por nome (TIL-ID-100), divergências resolvidas (TIL-DATA-102) e KPIs de Dados &
Fontes (TIL-DATA-080/081). Bases sempre temporárias."""
import json

import numpy as np
import pandas as pd
import pytest

from src.data_hub.db import DataHubDB
from src.data_hub.registry import DataLevel

TEAM = "Cruzeiro"
XI = [("Goleiro", "G"), ("LatEsq", "LB"), ("Zag1", "CD-L"), ("Zag2", "CD-R"), ("LatDir", "RB"), ("Vol1", "DM"),
      ("Vol2", "CM-L"), ("Meia", "AM"), ("PontaE", "AM-L"), ("PontaD", "AM-R"), ("Centroavante", "F")]


def _games(db, stats_by_player, n=6, raw=None):
    """n jogos do Cruzeiro (ESPN) com o mesmo XI; `stats_by_player` = {nome: dict de stats}; `raw` = {nome: texto cru}."""
    recs = [{"match_id": 500_200_000 + i, "home_team_name": TEAM, "away_team_name": f"R{i}",
             "match_date": f"2026-10-{10 + i}", "home_score": 1, "away_score": 0, "competition_name": "Brasileirão",
             "season_name": "2026", "status": "FT", "data_source": "espn", "data_level": DataLevel.BOXSCORE}
            for i in range(n)]
    db.upsert_matches(recs)
    for i in range(n):
        mid = 500_200_000 + i
        lu = [{"team_name": TEAM, "player_name": p, "shirt_number": "", "position": pos, "is_starter": 1,
               "formation": "4-2-3-1", "coach": ""} for p, pos in XI]
        ps = [{"team_name": TEAM, "player_name": p, "position": "", "minutes": 90, "rating": None, "stats": s}
              for p, s in stats_by_player.items()]
        db.save_boxscore(mid, {"team_stats": [], "lineups": lu, "timeline": [], "player_stats": ps})
        for p, txt in (raw or {}).items():
            with db.connect() as c:
                c.execute("INSERT OR REPLACE INTO match_player_stats VALUES (?,?,?,?,?,?,?)",
                          (mid, TEAM, p, "", 90, None, txt))
    return [500_200_000 + i for i in range(n)]


# ------------------------------------------------------------------ TIL-DATA-095
def test_stat_state_ausente_zero_e_erro():
    from src.squad.matchday import NOT_PROVIDED, OBSERVED_NONZERO, OBSERVED_ZERO, SOURCE_ERROR, stat_state

    assert stat_state({}, "gols") == (None, NOT_PROVIDED)
    assert stat_state({"totalGoals": 0}, "gols") == (0.0, OBSERVED_ZERO)
    assert stat_state({"totalGoals": 2}, "gols") == (2.0, OBSERVED_NONZERO)
    assert stat_state({"totalGoals": None}, "gols") == (None, NOT_PROVIDED)
    assert stat_state({"totalGoals": "x"}, "gols") == (None, SOURCE_ERROR)
    assert stat_state(None, "gols") == (None, SOURCE_ERROR)
    assert stat_state({"yellow_cards": 1}, "amarelos") == (1.0, OBSERVED_NONZERO)   # chave da FotMob


def test_recent_player_stats_json_vazio_zero_e_invalido(tmp_path):
    from src.squad.matchday import recent_player_stats

    db = DataHubDB(tmp_path / "t.db")
    ids = _games(db, {"Vazio": {}, "Zerado": {"totalGoals": 0, "goalAssists": 0, "yellowCards": 0}},
                 n=2, raw={"Quebrado": "{isto não é json"})
    d = recent_player_stats(db, ids, [TEAM]).set_index("jogador")
    assert pd.isna(d.loc["Vazio", "gols"]) and pd.isna(d.loc["Vazio", "amarelos"])          # {} → não fornecido
    assert d.loc["Vazio", "jogos_com_numeros"] == 2 and d.loc["Vazio", "cob_gols"] == 0
    assert d.loc["Zerado", "gols"] == 0 and d.loc["Zerado", "cob_gols"] == 2               # zero observado
    assert pd.isna(d.loc["Zerado", "finalizacoes"])                                         # chave ausente
    assert pd.isna(d.loc["Quebrado", "gols"]) and d.loc["Quebrado", "json_invalido"] == 2  # inválido → ausente
    assert d.loc["Quebrado", "jogos_com_numeros"] == 0


def test_soma_parcial_conta_so_os_jogos_com_o_campo(tmp_path):
    from src.squad.matchday import recent_player_stats

    db = DataHubDB(tmp_path / "t.db")
    ids = _games(db, {}, n=3)
    with db.connect() as c:
        c.execute("INSERT OR REPLACE INTO match_player_stats VALUES (?,?,?,?,?,?,?)",
                  (ids[0], TEAM, "Meia", "", 90, None, json.dumps({"totalGoals": 1})))
        c.execute("INSERT OR REPLACE INTO match_player_stats VALUES (?,?,?,?,?,?,?)",
                  (ids[1], TEAM, "Meia", "", 90, None, json.dumps({"saves": 0})))
    d = recent_player_stats(db, ids, [TEAM]).set_index("jogador")
    assert d.loc["Meia", "gols"] == 1 and d.loc["Meia", "cob_gols"] == 1 and d.loc["Meia", "jogos_com_numeros"] == 2


def test_player_table_sem_cartoes_na_fonte_nao_vira_zero(tmp_path):
    from src.squad import matchday as M

    db = DataHubDB(tmp_path / "t.db")
    # a fonte publica gols e assistências, mas NÃO cartões
    _games(db, {p: {"totalGoals": 1 if p == "Centroavante" else 0, "goalAssists": 0} for p, _ in XI})
    pl = M.player_table(db, [TEAM], n=10)["jogadores"].set_index("nome")
    assert pl["amarelos"].isna().all()                       # "sem cartões" exigiria a fonte publicar cartões
    assert pl.loc["Centroavante", "gols"] == 6 and pl.loc["Zag1", "gols"] == 0
    assert pd.isna(pl.loc["Zag1", "finalizacoes"])
    info = {"jogadores": pl.reset_index(), "escalacoes": pd.DataFrame()}
    assert not any(w["tipo"] == "cartões" for w in M.sector_weaknesses(info, TEAM))


def test_player_table_sem_linha_de_numeros_e_none_e_nao_penaliza(tmp_path):
    from src.squad import matchday as M

    db = DataHubDB(tmp_path / "t.db")
    # todos com gols/assistências registrados, MENOS o PontaD (sem linha de números)
    _games(db, {p: {"totalGoals": 0, "goalAssists": 0} for p, _ in XI if p != "PontaD"})
    pl = M.player_table(db, [TEAM], n=10)["jogadores"].set_index("nome")
    assert pl.loc["PontaD", "gols"] is None or pd.isna(pl.loc["PontaD", "gols"])
    # sem registro ≠ zero: recebe a mediana do elenco (aqui 0) — nem acima nem abaixo de quem jogou igual
    assert pl.loc["PontaD", "qualidade"] == pl.loc["PontaE", "qualidade"]
    assert "sem registro na fonte" in pl.loc["PontaD", "nota_base"]
    why = M.reasons(pl.loc["PontaD"].to_dict() | {"nome": "PontaD"}, "RW", pd.DataFrame(), 6)
    assert not any("nan" in w for w in why)


def test_campo_ausente_nao_muda_a_nota_de_ninguem(tmp_path):
    from src.squad import matchday as M

    base = {p: {"totalGoals": 1 if p == "Centroavante" else 0, "goalAssists": 1 if p == "Meia" else 0} for p, _ in XI}
    with_cards = {p: dict(s, yellowCards=0) for p, s in base.items()}
    db1, db2 = DataHubDB(tmp_path / "a.db"), DataHubDB(tmp_path / "b.db")
    _games(db1, base)
    _games(db2, with_cards)
    q1 = M.player_table(db1, [TEAM], n=10)["jogadores"].set_index("nome")[["qualidade", "fase"]]
    q2 = M.player_table(db2, [TEAM], n=10)["jogadores"].set_index("nome")[["qualidade", "fase"]]
    pd.testing.assert_frame_equal(q1.sort_index(), q2.sort_index())


def test_pouca_cobertura_tira_producao_de_todos(tmp_path):
    from src.squad import matchday as M

    db = DataHubDB(tmp_path / "t.db")
    _games(db, {"Centroavante": {"totalGoals": 1, "goalAssists": 0}})     # só 1 de 11 com o dado
    pl = M.player_table(db, [TEAM], n=10)["jogadores"].set_index("nome")
    assert pl["qualidade"].nunique() == 1                    # ninguém ganha nem perde por cobertura desigual
    assert "pouca cobertura" in pl.loc["Zag1", "nota_base"]


def test_threats_nao_mostra_nan():
    from src.squad.matchday import threats

    pl = pd.DataFrame({"nome": ["A", "B"], "indisponivel": ["", ""], "gols": [3.0, np.nan],
                       "assistencias": [np.nan, 2.0], "finalizacoes": [np.nan, 4.0], "papel": ["ST", "AM"], "lado": ["", ""]})
    t = threats({"jogadores": pl})
    assert t[0] == {"nome": "A", "gols": 3, "assistencias": None, "papel": "ST", "lado": ""}
    assert t[1]["gols"] is None and t[1]["assistencias"] == 2


# ------------------------------------------------------------------ TIL-SQUAD-098
def _sq(rows):
    return pd.DataFrame(rows, columns=["nome", "papel", "nota"])


def test_best_xi_sem_nota_so_entra_sem_alternativa():
    from src.squad.planner import best_xi

    # dois centroavantes: um com nota 30 (baixa) e um sem nota — antes o "40" artificial passava o medido
    sq = _sq([("Medido", "ST", 30.0), ("SemNota", "ST", np.nan)] + [(f"J{i}", r, 70.0) for i, r in enumerate(
        ["GK", "LB", "CB", "CB", "RB", "CM", "CM", "CM", "LW", "RW"])])
    xi = best_xi(sq, "4-3-3")
    st_ = next(p for p in xi if p["papel"] == "ST")
    assert st_["jogador"] == "Medido" and st_["nota"] == 30 and not st_["sem_nota"]


def test_best_xi_todos_sem_nota_escolhe_pelo_encaixe_e_marca():
    from src.squad.planner import UNRATED_SELECTION, best_xi

    roles = ["GK", "LB", "CB", "CB", "RB", "CM", "DM", "CM", "LW", "RW", "ST"]
    sq = _sq([(f"J{i}", r, np.nan) for i, r in enumerate(roles)])
    xi = best_xi(sq, "4-3-3")
    assert all(p["sem_nota"] and p["nota"] is None for p in xi)
    assert all(p["nota_escolha"] == UNRATED_SELECTION for p in xi)
    assert all(p["encaixe"] == 1.0 for p in xi)                       # cada um na posição de origem
    assert all("falta de alternativa com nota" in p["motivo_sem_nota"] for p in xi)
    assert all(p["porque"] == [p["motivo_sem_nota"]] for p in xi)


def test_best_xi_mistura_e_vaga_sem_jogador():
    from src.squad.planner import best_xi

    sq = _sq([("Goleiro", "GK", 60.0), ("Zagueiro", "CB", np.nan), ("Atacante", "ST", 75.0)])
    xi = best_xi(sq, "4-3-3")
    got = {p["jogador"]: p for p in xi if p["jogador"]}
    assert set(got) == {"Goleiro", "Zagueiro", "Atacante"}
    assert got["Zagueiro"]["sem_nota"] and got["Zagueiro"]["nota"] is None
    assert not got["Goleiro"]["sem_nota"] and got["Goleiro"]["nota_escolha"] == 60
    assert sum(1 for p in xi if p["jogador"] is None) == 8              # vagas sem jogador continuam vazias


def test_best_xi_sem_nota_com_titularidade_explica_a_outra_evidencia():
    from src.squad.planner import best_xi

    sq = _sq([("Medido", "ST", 50.0), ("Titular", "ST", np.nan)])
    xi = best_xi(sq, "4-3-3", bonus={"Titular": 150.0})
    st_ = next(p for p in xi if p["papel"] == "ST")
    assert st_["jogador"] == "Titular" and st_["sem_nota"] and "outra evidência" in st_["motivo_sem_nota"]


# ------------------------------------------------------------------ TIL-SQUAD-099
def test_pesos_da_nota_uma_fonte_e_docstring_alinhada():
    import re

    from src.squad.planner import LAB_RATING_WEIGHTS, applied_weights, lab_rating

    assert abs(sum(LAB_RATING_WEIGHTS.values()) - 1.0) < 1e-9
    doc = lab_rating.__doc__
    for k, w in LAB_RATING_WEIGHTS.items():
        assert re.search(rf"peso {f'{w:.2f}'.replace('.', ',')}", doc), k
    assert "0,55" not in doc
    for comps in (["valor"], ["valor", "uso"], ["uso", "externa", "desempenho"], list(LAB_RATING_WEIGHTS)):
        assert abs(sum(applied_weights(comps).values()) - 1.0) < 1e-9
    assert applied_weights([]) == {}


def test_lab_rating_renormaliza_sem_base_e_manual():
    from src.squad.planner import lab_rating

    sq = pd.DataFrame({"nome": ["Com Externa", "Sem Nada", "Manual"], "papel": ["ST", "ST", "CB"],
                       "valor_mercado_eur": [np.nan, np.nan, np.nan], "nota_manual": [np.nan, np.nan, 77]})
    ext = pd.DataFrame({"nome": ["Com Externa"], "nota": [64.0]})
    r = lab_rating(sq, external=ext).set_index("nome")
    assert r.loc["Com Externa", "nota"] == 64 and r.loc["Com Externa", "pesos_aplicados"] == "externa 1,00"
    assert pd.isna(r.loc["Sem Nada", "nota"]) and r.loc["Sem Nada", "nota_base"] == "sem base"
    assert r.loc["Sem Nada", "pesos_aplicados"] == "sem base"
    assert r.loc["Manual", "nota"] == 77 and r.loc["Manual", "pesos_aplicados"] == "manual 1,00"


# ------------------------------------------------------------------ TIL-ID-100
def test_lab_rating_homonimo_na_fonte_externa_nao_empresta_nota():
    from src.squad.planner import lab_rating

    sq = pd.DataFrame({"nome": ["Vitor Hugo", "Kaio Jorge"], "papel": ["CB", "ST"], "valor_mercado_eur": [np.nan, np.nan]})
    ext = pd.DataFrame({"nome": ["Vitor Hugo", "Vítor Hugo", "Kaio Jorge"], "nota": [81.0, 55.0, 79.0]})
    r = lab_rating(sq, external=ext).set_index("nome")
    assert pd.isna(r.loc["Vitor Hugo", "nota"])                        # dois Vitor Hugo diferentes: ambíguo
    assert r.loc["Kaio Jorge", "nota"] == 79


def test_lab_rating_dois_homonimos_no_elenco_nao_recebem_a_mesma_nota_pelo_nucleo():
    from src.squad.planner import lab_rating

    sq = pd.DataFrame({"nome": ["Gabriel", "Gabriél"], "papel": ["CB", "ST"], "valor_mercado_eur": [np.nan, np.nan]})
    perf = pd.DataFrame({"nome": ["Gabriel"], "qualidade": [7.0]})
    r = lab_rating(sq, player_performance=perf).set_index("nome")
    assert r.loc["Gabriel", "nota"] == 70                              # nome exato liga
    assert pd.isna(r.loc["Gabriél", "nota"])                           # núcleo igual, mas há dois no elenco


# ------------------------------------------------------------------ TIL-DATA-102
def _pair(db, espn_value, primary_value=15, comp_espn="Brasileirão Série A", score_espn=(2, 1)):
    def m(mid, src, comp, sc):
        return {"match_id": mid, "home_team_name": "Flamengo", "away_team_name": "Palmeiras", "match_date": "2024-06-15",
                "home_score": sc[0], "away_score": sc[1], "competition_name": comp, "season_name": "2024", "status": "FT",
                "data_source": src, "data_level": DataLevel.BOXSCORE}
    db.upsert_matches([m(7_000_008_500, "brasileirao", "Brasileirão Série A", (2, 1)),
                       m(500_000_123, "espn", comp_espn, score_espn)])
    s = lambda v: {"team_name": "Flamengo", "stat_key": "shots_total", "stat_label": "Finalizações", "value": v}
    db.save_boxscore(7_000_008_500, {"team_stats": [s(primary_value)], "lineups": [], "timeline": []})
    db.save_boxscore(500_000_123, {"team_stats": [s(espn_value)], "lineups": [], "timeline": []})


def _div_rows(db):
    with db.connect() as c:
        return c.execute("SELECT stat_key, side, estado, valor, outras, resolvido_em FROM source_divergences").fetchall()


def test_divergencia_corrigida_fica_resolvida_com_data_e_historico(tmp_path):
    from src.data_hub.consolidate import divergence_history, record_divergences

    db = DataHubDB(tmp_path / "t.db")
    _pair(db, 19)
    assert record_divergences(db, 7_000_008_500, now="2024-06-16 10:00:00") == 1
    assert _div_rows(db)[0][2] == "atual"
    _pair(db, 15)                                                     # a ESPN corrigiu 19 → 15
    assert record_divergences(db, 7_000_008_500, now="2024-06-17 10:00:00") == 0
    row = _div_rows(db)[0]
    assert row[2] == "resolvida" and row[5] == "2024-06-17 10:00:00"
    assert row[3] == 15 and "espn 19" in row[4]                       # o registro antigo não foi apagado
    h = divergence_history(db, 7_000_008_500)
    assert h["evento"].tolist() == ["aberta", "resolvida"] and "espn 15" in h.iloc[-1]["outras"]
    _pair(db, 21)                                                     # voltou a divergir
    assert record_divergences(db, 7_000_008_500, now="2024-06-18 10:00:00") == 1
    assert _div_rows(db)[0][2] == "atual" and _div_rows(db)[0][5] is None
    assert divergence_history(db, 7_000_008_500)["evento"].tolist() == ["aberta", "resolvida", "reaberta"]


def test_sem_comparacao_nao_e_resolvida(tmp_path):
    from src.data_hub.consolidate import record_divergences

    db = DataHubDB(tmp_path / "t.db")
    _pair(db, 19)
    record_divergences(db, 7_000_008_500)
    record_divergences(db, 7_000_008_500, table=pd.DataFrame())       # a outra fonte sumiu
    assert _div_rows(db)[0][2] == "nao_comparavel"


def test_migracao_aditiva_de_tabela_antiga(tmp_path):
    from src.data_hub.consolidate import record_divergences

    db = DataHubDB(tmp_path / "t.db")
    with db.connect() as c:                                           # formato da rodada B7 (sem estado)
        c.execute("CREATE TABLE source_divergences (match_id INTEGER, stat_key TEXT, side TEXT, fonte_primaria TEXT, "
                  "valor REAL, outras TEXT, registrado_em TEXT DEFAULT (datetime('now')), "
                  "PRIMARY KEY (match_id, stat_key, side))")
        c.execute("INSERT INTO source_divergences (match_id, stat_key, side, fonte_primaria, valor, outras) "
                  "VALUES (1, 'corners', 'home', 'espn', 5, 'fdcouk 6')")
    _pair(db, 15)
    record_divergences(db, 7_000_008_500)
    with db.connect() as c:
        old = c.execute("SELECT estado, valor FROM source_divergences WHERE match_id = 1").fetchone()
    assert old == ("atual", 5)                                        # linha antiga preservada e marcada


def test_irmas_respeitam_placar_e_competicao(tmp_path):
    from src.data_hub.consolidate import siblings

    db = DataHubDB(tmp_path / "a.db")
    _pair(db, 19, comp_espn="Brazil Serie A")                         # mesmo jogo, nome da ESPN
    assert len(siblings(db, 7_000_008_500)) == 2
    db2 = DataHubDB(tmp_path / "b.db")
    _pair(db2, 19, comp_espn="Copa do Brasil")                        # outro confronto, outra competição
    assert len(siblings(db2, 7_000_008_500)) == 1
    db3 = DataHubDB(tmp_path / "c.db")
    _pair(db3, 19, score_espn=(0, 0))                                 # placar diferente = outra partida
    assert len(siblings(db3, 7_000_008_500)) == 1
    db4 = DataHubDB(tmp_path / "d.db")
    _pair(db4, 19, comp_espn="Brasileirão Sub-20")                    # base × principal
    assert len(siblings(db4, 7_000_008_500)) == 1


# ------------------------------------------------------------------ TIL-DATA-080/081
def _catalog():
    return pd.DataFrame({
        "match_id": [1, 2, 3, 4, 5, 6],
        "home_team_name": ["Brasil", "Brazil", "Cruzeiro", "Cruzeiro", "Cruzeiro", "Atlético-MG"],
        "away_team_name": ["Argentina", "Argentina", "Atlético-MG", "Atlético-MG", "Atlético-MG", "Cruzeiro"],
        "match_date": ["2026-06-10", "2026-06-11", "2026-03-01", "2026-03-01", "2026-03-20", "data quebrada"],
        "data_level": [DataLevel.RESULT, DataLevel.EVENTS, DataLevel.BOXSCORE, DataLevel.RESULT, DataLevel.BOXSCORE,
                       DataLevel.RESULT],
        "last_synced": ["2026-12-21T09:30:00+00:00", None, "2026-12-20 08:00:00", "lixo", None, None],
    })


def test_registros_x_partidas_unicas():
    from src.ui.pages.catalog import overview_kpis, unique_fixtures

    cat = _catalog()
    # Brasil×Argentina em 2 fontes (±1 dia, nome traduzido) = 1; clássico de 01/03 em 2 fontes = 1; o de 20/03 é
    # outra partida; a linha sem data válida não é juntada
    assert unique_fixtures(cat) == 4
    v = {r.key: r for _, _, r in overview_kpis(cat, with_events=0)}
    assert v["db_partidas"].value == 6 and v["db_partidas_unicas"].value == 4


def test_tres_datas_separadas_e_licenca_combinada():
    from src.ui.pages.catalog import overview_kpis

    k = overview_kpis(_catalog(), with_events=1, calculated_at="2026-12-22 03:00 UTC", backend="nucleo.db")
    v = {r.key: (shown, r) for label, shown, r in k}
    assert v["db_ultimo_jogo"][0] == "2026-06-11"                       # "data quebrada" descartada, não vira data
    assert v["db_ultima_ingestao"][0] == "2026-12-21 09:30 UTC"         # "lixo" descartado
    r = v["db_partidas"][1]
    assert r.ingestion_timestamp == "última gravação no banco 2026-12-21 09:30 UTC"   # não é a hora do cálculo
    assert "calculado em 2026-12-22 03:00 UTC" in r.method
    assert "fontes combinadas" in r.license and "LICENCAS" in r.license
    assert "nucleo.db" in r.source
    labels = [label for label, _, _ in k]
    assert "com eventos oficiais" not in labels and "fonte publica lances (nível EVENTS)" in labels
    assert "partidas com lances gravados" in labels


def test_catalogo_sem_gravacao_nao_inventa_ingestao():
    from src.ui.pages.catalog import overview_kpis

    cat = _catalog().drop(columns=["last_synced"])
    v = {r.key: (shown, r) for _, shown, r in overview_kpis(cat, with_events=0)}
    assert v["db_ultima_ingestao"][0] == "—" and v["db_ultima_ingestao"][1].value is None
    assert v["db_partidas"][1].ingestion_timestamp.startswith("desconhecida")
