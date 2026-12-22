"""Rodada 28v — pré-jogo, previsão e carga (TIL-FUT-066…075, TIL-MODEL-085, TIL-FIX-101).

Bases temporárias (tmp_path): nenhum teste abre a base real."""
import ast
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.analytics import score_probs as SP
from src.squad import load as L

SQUAD_SRC = Path("src/ui/pages/squad.py").read_text(encoding="utf-8")


def _func_src(name: str) -> str:
    tree = ast.parse(SQUAD_SRC)
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return ast.get_source_segment(SQUAD_SRC, node)
    raise AssertionError(name)


class _DB:
    def __init__(self, path):
        self.path = path

    def connect(self):
        return sqlite3.connect(self.path)


def _load_db(tmp_path, games, stats):
    """games: (match_id, data, home, away, competição); stats: (match_id, time, jogador, minutos)."""
    p = tmp_path / "carga.db"
    c = sqlite3.connect(p)
    c.execute("CREATE TABLE matches (match_id INT, match_date TEXT, home_team_name TEXT, away_team_name TEXT, "
              "home_score INT, away_score INT, competition_name TEXT)")
    c.execute("CREATE TABLE match_player_stats (match_id INT, team_name TEXT, player_name TEXT, minutes INT)")
    c.executemany("INSERT INTO matches VALUES (?,?,?,?,1,0,?)", games)
    c.executemany("INSERT INTO match_player_stats VALUES (?,?,?,?)", stats)
    c.commit()
    c.close()
    return _DB(p)


# ====================================================================== TIL-FUT-066 — carga referenciada ao kickoff
def test_066_referencia_e_o_dia_do_kickoff_em_brasilia():
    assert L.reference_day("2026-12-27T00:30Z") == pd.Timestamp("2026-12-26")      # 21:30 do dia 26 em Brasília
    assert L.reference_day("2026-12-27") == pd.Timestamp("2026-12-27")
    assert L.reference_day("") is None and L.reference_day(None) is None


def test_066_duas_datas_de_kickoff_dao_janelas_e_descanso_distintos():
    g = pd.DataFrame({"data": ["2026-12-20", "2026-12-17", "2026-12-14"], "minutos": [90, 90, 90]})
    amanha = L.player_load(g, "2026-12-23")
    semana = L.player_load(g, "2026-12-29")
    assert amanha["descanso_dias"] == 3 and semana["descanso_dias"] == 9
    assert amanha["min_7d"] == 180 and semana["min_7d"] == 0
    assert amanha["referencia"] != semana["referencia"]


def test_066_player_table_nao_troca_a_referencia_pela_data_do_elenco(tmp_path, monkeypatch):
    """Bug achado na r28v: com elenco ESPN/FotMob, `player_table` reaproveitava o nome `ref_day` para a data do
    elenco e a carga saía calculada nessa data — não no kickoff pedido."""
    from src.data_hub.db import DataHubDB
    from src.squad import matchday as M

    ros = pd.DataFrame({"name": ["Fulano"], "position": ["Midfielder"], "lesao": [""], "birth": [None],
                        "fetched_at": ["2026-12-01"], "fonte": ["ESPN"]})
    monkeypatch.setattr(M, "roster", lambda db, names: ros)
    seen = {}

    def fake_loads(db, names, ref_day, roles=None, canon=None, days=21):
        seen["ref"] = ref_day
        return {}
    monkeypatch.setattr(L, "team_loads", fake_loads)
    M.player_table(DataHubDB(tmp_path / "x.db"), ["Clube"], ref_day="2026-12-27T00:30Z")
    assert str(seen["ref"]) == "2026-12-27T00:30Z"


def test_066_a_cadeia_da_tela_passa_o_kickoff_e_entra_na_chave_do_cache():
    md = _func_src("_matchday")
    assert "ref_day" in md.split(")")[0] and "ref_day=ref_day" in md          # parâmetro = chave do cache
    nx = _func_src("_next_match_tab")
    assert "ref_day=" in nx
    assert "_load_panel(a[\"jogadores\"], b[\"jogadores\"]" in SQUAD_SRC
    lp = _func_src("_load_panel")
    assert "ref" in lp and "carga_referencia" in SQUAD_SRC


def test_066_jogo_hipotetico_e_carga_ate_hoje():
    assert "até hoje" in L.reference_label("2026-12-22", from_kickoff=False)
    assert "véspera do jogo" in L.reference_label("2026-12-27", from_kickoff=True)


# ======================================================================= TIL-FUT-067 — minutos ausentes = inconclusivo
def test_067_minuto_desconhecido_nao_vira_normal():
    g = pd.DataFrame({"data": ["2026-12-15", "2026-12-12"], "minutos": [90, None]})
    r = L.player_load(g, "2026-12-18")
    assert r["nivel"] == "inconclusivo" and r["piso"] == "normal" and r["parcial"]
    assert r["cobertura"] == {"jogos_14d": 2, "com_minutos": 1, "sem_minutos": 1, "fora_da_sumula": 0}
    assert L.LEVEL_ICON["inconclusivo"] != L.LEVEL_ICON["normal"]


def test_067_piso_que_ja_prova_carga_alta_continua_alta():
    g = pd.DataFrame({"data": ["2026-12-16", "2026-12-14", "2026-12-11", "2026-12-08"], "minutos": [90, 90, 90, None]})
    r = L.player_load(g, "2026-12-18")
    assert r["nivel"] == "alta" and r["parcial"]


def test_067_jogo_mais_recente_sem_minutos_deixa_o_descanso_desconhecido():
    g = pd.DataFrame({"data": ["2026-12-16", "2026-12-08"], "minutos": [None, 90]})
    r = L.player_load(g, "2026-12-18")
    assert r["descanso_dias"] is None and r["descanso_max_dias"] == 10 and r["nivel"] == "inconclusivo"


def test_067_fora_da_sumula_e_zero_mas_jogo_sem_numeros_e_desconhecido(tmp_path):
    db = _load_db(tmp_path,
                  [(1, "2026-12-15", "Clube", "A", "Liga"), (2, "2026-12-12", "B", "Clube", "Liga"),
                   (3, "2026-12-09", "Clube", "C", "Copa")],                         # jogo 3: só o placar
                  [(1, "Clube", "Titular", 90), (1, "Clube", "Outro", 90), (2, "Clube", "Outro", 90)])
    r = L.team_loads(db, ["Clube"], "2026-12-18")
    t = r["Titular"]
    assert t["cobertura"]["fora_da_sumula"] == 1 and t["cobertura"]["sem_minutos"] == 1
    assert t["nivel"] == "inconclusivo"                                            # o jogo 3 pode ter tido minutos dele
    assert "não aparece na súmula" in t["porque"]


# ============================================================================ TIL-FUT-068 — escopo declarado
def test_068_escopo_da_carga_e_declarado():
    g = pd.DataFrame({"data": ["2026-12-15"], "minutos": [90]})
    assert "deste clube" in L.player_load(g, "2026-12-18")["escopo"]
    assert "deste clube" in L.LIMITS and "seleção" in L.LIMITS


# ============================================================= TIL-FUT-069 / TIL-FIX-101 — partida canônica
def test_069_mesma_partida_em_tres_fontes_conta_uma_vez(tmp_path):
    db = _load_db(tmp_path,
                  [(10, "2026-12-15", "Cruzeiro", "Palmeiras", "Brasileirão"),
                   (500_000_010, "2026-12-15", "Cruzeiro EC", "SE Palmeiras", "Brazil Serie A"),
                   (12_000_000_010, "2026-12-16", "Cruzeiro", "Palmeiras", "Série A")],     # fuso: dia seguinte
                  [(10, "Cruzeiro", "Matheus", 90), (500_000_010, "Cruzeiro EC", "Matheus", 88),
                   (12_000_000_010, "Cruzeiro", "Matheus", None)])
    r = L.team_loads(db, ["Cruzeiro", "Cruzeiro EC"], "2026-12-18")
    assert r["Matheus"]["min_7d"] == 90 and r["Matheus"]["jogos_7d"] == 1 and not r["Matheus"]["parcial"]


def test_069_dois_jogos_distintos_no_mesmo_dia_contam_dois(tmp_path):
    db = _load_db(tmp_path,
                  [(1, "2026-12-15", "Clube", "A", "Torneio de verão"), (2, "2026-12-15", "B", "Clube", "Torneio de verão")],
                  [(1, "Clube", "Fulano", 45), (2, "Clube", "Fulano", 45)])
    r = L.team_loads(db, ["Clube"], "2026-12-18")
    assert r["Fulano"]["min_7d"] == 90 and r["Fulano"]["jogos_7d"] == 2


def test_069_feminino_e_base_nunca_se_juntam_ao_principal():
    rows = pd.DataFrame({"data": ["2026-12-15T19:00Z", "2026-12-15T19:00Z", "2026-12-15T19:00Z", "2026-12-15T22:00Z"],
                         "home": ["Palmeiras", "Palmeiras", "Palmeiras Sub-20", "Palmeiras"],
                         "away": ["Corinthians", "Corinthians", "Corinthians Sub-20", "Corinthians"],
                         "competition": ["Brasileirão", "Brasileirão Feminino", "Brasileirão Sub-20", "Brazil Serie A"]})
    c = L.fixture_clusters(rows)
    assert c.iloc[0] == c.iloc[3]                         # mesma partida em duas fontes
    assert len({c.iloc[0], c.iloc[1], c.iloc[2]}) == 3     # principal × feminino × sub-20


def test_069_mando_invertido_e_outra_partida():
    rows = pd.DataFrame({"data": ["2026-12-15", "2026-12-16"], "home": ["A", "B"], "away": ["B", "A"],
                         "competition": ["Copa", "Copa"]})
    c = L.fixture_clusters(rows)
    assert c.iloc[0] != c.iloc[1]


def _fixtures_db(tmp_path, rows):
    from src.data_hub.db import DataHubDB
    from src.data_hub.sources.espn import EspnProvider

    db = DataHubDB(tmp_path / "f.db")

    class _S:
        pass
    s = _S()
    s.db = db
    EspnProvider.save_fixtures(s, [dict({"home_id": 0, "away_id": 0, "status": "S", "venue": ""}, **r) for r in rows])
    return db


def test_fix101_calendario_mantem_dois_jogos_no_mesmo_dia(tmp_path):
    from src.squad.matchday import next_fixtures

    db = _fixtures_db(tmp_path, [
        {"match_id": 500_000_001, "league": "bra.1", "competition": "Brasileirão", "kickoff": "2099-11-19T00:30Z",
         "home": "Cruzeiro", "away": "Palmeiras"},
        {"match_id": 12_000_000_001, "league": "fotmob:268", "competition": "Série A", "kickoff": "2099-11-18T21:30:00Z",
         "home": "Cruzeiro", "away": "Palmeiras"},                                    # mesma partida, outro fuso
        {"match_id": 500_000_002, "league": "bra.copa", "competition": "Copa do Brasil", "kickoff": "2099-11-19T20:00Z",
         "home": "Atlético-MG", "away": "Cruzeiro"}])                                 # outro jogo no mesmo dia (UTC)
    fx = next_fixtures(db, ["Cruzeiro"])
    assert sorted(fx["match_id"]) == [500_000_001, 500_000_002]                       # ESPN fica com a cópia


# ==================================================== TIL-FUT-070 / TIL-MODEL-085 — fase, não nome da competição
def test_070_champions_sem_fase_conhecida_nao_vira_mata_mata():
    s = SP.stage_info("UEFA Champions League")
    assert s["tipo"] == "indefinido" and s["confianca"] == "baixa" and "nome" in s["metodo"]


def test_070_liga_por_pontos_e_copa_pelo_nome_com_confianca_baixa():
    assert SP.stage_info("Brasileirão Série A")["tipo"] == "pontos"
    cup = SP.stage_info("FA Cup")
    assert cup["tipo"] == "unico" and cup["confianca"] == "baixa"


def test_070_campo_de_fase_da_fonte_manda():
    assert SP.stage_info("UEFA Champions League", {"stage": "League Phase"})["tipo"] == "pontos"
    v = SP.stage_info("UEFA Champions League", {"stage": "Round of 16", "leg": 2})
    assert v["tipo"] == "volta" and v["confianca"] == "alta"
    assert SP.stage_info("Copa do Brasil", {"round": "Final", "leg": 1})["tipo"] == "ida"
    assert SP.stage_info("Copa Libertadores", {"stage": "Final"})["tipo"] == "final"
    assert SP.stage_info("Amistoso — Florida Cup", {"stage": "Friendly"})["tipo"] == "pontos"


def test_070_ida_achada_perto_vira_volta_mas_reencontro_de_grupo_nao(tmp_path):
    p = tmp_path / "m.db"
    c = sqlite3.connect(p)
    c.execute("CREATE TABLE matches (match_date TEXT, home_team_name TEXT, away_team_name TEXT, home_score INT, "
              "away_score INT, competition_name TEXT)")
    c.execute("INSERT INTO matches VALUES ('2026-04-08','B','A',1,0,'Copa Libertadores')")
    c.commit()
    c.close()
    db = _DB(p)
    assert SP.guess_kind(db, ["A"], ["B"], "Copa Libertadores", "2026-04-15") == "volta"     # 7 dias
    assert SP.guess_kind(db, ["A"], ["B"], "Copa Libertadores", "2026-05-27") == "indefinido"  # 49 dias: grupo?


# ==================================================================== TIL-FUT-071 — sem ida verificada, sem classificação
@pytest.fixture
def _fixed_strength(monkeypatch):
    t = {"jogos": 30, "jogos_efetivos": 20.0, "ataque": 1.5, "defesa": 1.1, "com_xg": 30, "competicoes": ["X"],
         "ultimo_jogo": "2026-12-14", "primeiro_jogo": "2026-06-01"}
    monkeypatch.setattr(SP, "team_strength", lambda db, names, n=40, before=None: dict(t))
    monkeypatch.setattr(SP, "first_leg", lambda *a, **k: None)


def test_071_volta_sem_ida_nao_assume_zero_a_zero(_fixed_strength):
    r = SP.predict(None, "A", "B", ["A"], ["B"], "Copa X", "2026-12-20", kind="volta")
    assert r["ok"] and not r.get("classificacao") and r["ida_status"] == "não encontrada"
    assert r["resultado"]["mandante"] > 0                                  # o 1X2 dos 90 min continua


def test_071_ida_informada_pelo_usuario_entra_rotulada(_fixed_strength):
    r = SP.predict(None, "A", "B", ["A"], ["B"], "Copa X", "2026-12-20", kind="volta", first_leg_manual=(0, 2))
    assert r["classificacao"] and r["ida"]["origem"] == "informado pelo usuário"
    assert r["classificacao"]["visitante"] > r["classificacao"]["mandante"]   # perdeu a ida por 2


def test_071_fase_indefinida_mostra_so_o_resultado(_fixed_strength):
    r = SP.predict(None, "A", "B", ["A"], ["B"], "UEFA Champions League", "2026-12-20", kind="auto")
    assert r["tipo"] == "indefinido" and not r.get("classificacao") and r["fase"]["confianca"] == "baixa"


def test_071_ida_com_placar_divergente_entre_fontes_nao_e_verificada(tmp_path):
    p = tmp_path / "m.db"
    c = sqlite3.connect(p)
    c.execute("CREATE TABLE matches (match_date TEXT, home_team_name TEXT, away_team_name TEXT, home_score INT, "
              "away_score INT, competition_name TEXT)")
    c.executemany("INSERT INTO matches VALUES (?,?,?,?,?,?)", [("2026-04-08", "B", "A", 1, 0, "Copa X"),
                                                               ("2026-04-09", "B", "A", 2, 0, "Copa X")])
    c.commit()
    c.close()
    leg = SP.first_leg(_DB(p), ["A"], ["B"], "Copa X", "2026-04-15")
    assert leg and leg["divergente"] and leg["fontes"] == 2


# ======================================================================== TIL-FUT-072 — ida além do LIMIT 20
def test_072_ida_achada_com_mais_de_20_candidatas_antes(tmp_path):
    p = tmp_path / "m.db"
    c = sqlite3.connect(p)
    c.execute("CREATE TABLE matches (match_date TEXT, home_team_name TEXT, away_team_name TEXT, home_score INT, "
              "away_score INT, competition_name TEXT)")
    c.execute("INSERT INTO matches VALUES ('2026-04-01','B','A',3,1,'Copa X')")
    c.executemany("INSERT INTO matches VALUES (?,?,?,?,?,?)",
                  [(f"2026-04-{d:02d}", "B", "A", 0, 0, f"Amistoso {i}") for i, d in enumerate(range(2, 14)) for _ in (0, 1)])
    c.commit()
    c.close()
    leg = SP.first_leg(_DB(p), ["A"], ["B"], "Copa X", "2026-04-15")
    assert leg and leg["data"] == "2026-04-01" and leg["gols_mandante_hoje"] == 1


# ============================================================================== TIL-FUT-073 — heatmap 0–7
def test_073_heatmap_cobre_a_matriz_inteira():
    assert "[:6, :6]" not in SQUAD_SRC
    pr = _func_src("_probabilities")
    assert "range(m.shape[1])" in pr and "8+" in pr
    m = SP.score_matrix(3.5, 3.0)
    assert m.shape == (SP.MAX_GOALS + 1, SP.MAX_GOALS + 1)
    assert SP.score_matrix(3.5, 3.0)[6:, :].sum() > .01                    # 6–7 gols têm massa: precisa aparecer


# ========================================================================== TIL-FUT-074 — mando em três estados
def test_074_mando_em_tres_estados(tmp_path):
    db = _fixtures_db(tmp_path, [
        {"match_id": 1, "league": "x", "competition": "Liga", "kickoff": "2099-01-01T20:00Z", "home": "A", "away": "Z",
         "venue": "Estádio A"},
        {"match_id": 2, "league": "x", "competition": "Liga", "kickoff": "2099-01-08T20:00Z", "home": "A", "away": "Y",
         "venue": "Estádio A"}])
    casa = SP.venue_state(db, {"home": "A", "away": "B", "venue": "Estádio A"}, ["A"])
    assert casa["estado"] == "casa_confirmada"
    assert SP.venue_state(db, {"home": "A", "away": "B", "neutral": True}, ["A"])["estado"] == "neutro_confirmado"
    assert SP.venue_state(db, {"home": "A", "away": "B", "venue": ""}, ["A"])["estado"] == "nao_identificado"
    fora = SP.venue_state(db, {"home": "A", "away": "B", "venue": "Maracanã"}, ["A"])
    assert fora["estado"] == "nao_identificado" and "neutro" in fora["metodo"]
    assert SP.venue_state(None, None, [])["estado"] == "nao_identificado"


def test_074_final_nao_vira_campo_neutro_sozinha():
    pr = _func_src("_probabilities")
    assert 'value=kind == "final"' not in pr and "_venue_cached(" in pr and "SP.venue_state(" in SQUAD_SRC


# ===================================================================== TIL-FUT-075 — data de corte da previsão
def test_075_forca_traz_o_ultimo_jogo_usado(monkeypatch):
    from src.analytics import team_history as TH

    m = pd.DataFrame({"match_id": [1, 2]})
    v = pd.DataFrame({"home_team_name": ["A", "B"], "home_score": [2, 1], "away_score": [0, 1], "f_xg": [1.8, np.nan],
                      "c_xg": [.4, np.nan], "match_date": ["2026-12-14", "2026-11-30"], "competition_name": ["L", "L"]})
    monkeypatch.setattr(TH, "_matches", lambda db, names, n=20, before=None: m)
    monkeypatch.setattr(TH, "_vectors", lambda db, mm, names: v)
    s = SP.team_strength(None, ["A"])
    assert s["ultimo_jogo"] == "2026-12-14" and s["primeiro_jogo"] == "2026-11-30" and s["com_xg"] == 1
    assert "ultimo_jogo" in _func_src("_probabilities")


# ============================================================================== descoberta nova (r28v)
def test_drop_played_com_formatos_de_horario_misturados(tmp_path):
    """Com '…T20:00Z' na 1ª linha, o pandas lia '…T20:00:00Z' como NaT e o jogo PASSADO continuava no calendário."""
    from src.squad.matchday import drop_played

    db_file = tmp_path / "t.db"
    c = sqlite3.connect(db_file)
    c.execute("CREATE TABLE matches (match_date TEXT, home_team_name TEXT, away_team_name TEXT, home_score INT)")
    c.commit()
    c.close()
    fx = pd.DataFrame({"kickoff": ["2099-01-01T20:00Z", "2020-01-01T20:00:00Z"], "home": ["A", "C"], "away": ["B", "D"]})
    out = drop_played(_DB(db_file), fx)
    assert list(out["kickoff"]) == ["2099-01-01T20:00Z"]


def test_revisao_rival_com_outra_grafia_vira_um_jogo(tmp_path):
    # revisão 28v: "FC Cologne" (ESPN) × "1. FC Köln" (FotMob) é o mesmo rival pelos apelidos aprendidos
    from src.data_hub import team_alias
    from src.squad.matchday import next_fixtures

    db = _fixtures_db(tmp_path, [
        {"match_id": 500_000_011, "league": "ger.1", "competition": "Bundesliga", "kickoff": "2099-11-19T19:30Z",
         "home": "FC Cologne", "away": "Bayern Munich"},
        {"match_id": 12_000_000_011, "league": "fotmob:54", "competition": "Bundesliga", "kickoff": "2099-11-19T19:30:00Z",
         "home": "1. FC Köln", "away": "Bayern Munich"}])
    with db.connect() as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS team_aliases (name TEXT, other TEXT)")
        conn.execute("INSERT INTO team_aliases VALUES ('FC Cologne', '1. FC Köln')")
        conn.commit()
    team_alias._GROUPS.pop(str(db.db_path), None)
    fx = next_fixtures(db, ["Bayern Munich"])
    assert list(fx["match_id"]) == [500_000_011]
