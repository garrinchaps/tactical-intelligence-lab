"""Rodada 29 — AUDITORIA ADVERSARIAL (Agente 13). Cada teste reproduz uma falha real achada na integração da rodada
29 e falha no código anterior à correção. Dados sintéticos."""
import numpy as np
import pandas as pd

from src.recruitment import alternatives as Al
from src.recruitment import decide as Dc
from tests.test_r29_recrutamento import METRIC_COLS, _eval, _profile, _universe


def _bad_striker(u):
    i = u.index[u["papel"] == "ST"][3]
    for m in METRIC_COLS:                     # números ruins em tudo
        u.loc[i, m] = 0.01 if not m.startswith(("dribbled", "dispossessed", "errors")) else 5.0
    u.loc[i, ["nome", "pid", "qualidade", "valor_mercado_eur"]] = ["Ruim", "ruim", 75.0, 3e6]
    return i


def _row(u, mins, **kw):
    i = u.index[u["nome"] == "Ruim"][0]
    u.loc[i, "minutos_12m"] = float(mins)
    rk = _eval(u, _profile(**kw))["ranking"]
    return rk[rk["nome"] == "Ruim"].iloc[0]


def test_menos_minutos_nao_melhoram_qualidade_nem_encaixe_de_quem_vai_mal():
    """Antes: com números ruins, 3.000 → 150 min levava Qualidade 56 → 66 e Tática 50 → 70 (encolhimento para 50
    premiava quem jogou pouco) e o índice subia de 59 para 72."""
    u = _universe()
    _bad_striker(u)
    for obj in ("agora", "desenvolvimento"):
        a = [_row(u, m, objetivo=obj) for m in (3000, 900, 300, 150)]
        dim_a = [r["dim_A"] for r in a]
        dim_b = [r["dim_B"] for r in a]
        assert all(x >= y - 1e-9 for x, y in zip(dim_a, dim_a[1:])), dim_a
        assert all(x >= y - 1e-9 for x, y in zip(dim_b, dim_b[1:])), dim_b


def test_veterano_com_150_minutos_nao_e_recomendavel_por_confianca_do_potencial():
    """Antes: no objetivo desenvolvimento o potencial de quem tem 28+ anos tinha confiança 100% sem olhar minutos —
    150 min ficavam na faixa 'recomendável'."""
    u = _universe()
    i = _bad_striker(u)
    u.loc[i, "idade"] = 30.0
    r = _row(u, 150, objetivo="desenvolvimento")
    assert r["faixa"] != "recomendavel"
    assert r["conf_C"] < .5


def test_idade_desconhecida_com_filtro_de_idade_gera_aviso():
    u = _universe()
    j = u.index[u["papel"] == "ST"][4]
    u.loc[j, ["idade", "nome", "pid", "qualidade"]] = [np.nan, "SemIdade", "si", 85.0]
    rk = _eval(u, _profile(idade_max=23.0, objetivo="desenvolvimento"))["ranking"]
    row = rk[rk["nome"] == "SemIdade"].iloc[0]
    assert any("idade desconhecida" in a for a in row["avisos"])


def test_mesma_pessoa_com_pid_diferente_e_mesmo_id_fotmob_aparece_uma_vez():
    u = _universe()
    k = u.index[u["papel"] == "ST"][5]
    u["fotmob_id"] = np.nan
    u.loc[k, ["fotmob_id", "qualidade"]] = [999.0, 88.0]
    dup = u.loc[[k]].copy()
    dup["pid"] = "tm:5"
    u = pd.concat([u, dup], ignore_index=True)
    rk = _eval(u, _profile())["ranking"]
    assert (rk["nome"] == u.loc[k, "nome"]).sum() == 1
    assert Dc.person_key({"pid": "fm999"}) == Dc.person_key({"fotmob_id": 999.0, "pid": "x"})


def test_alternativa_mais_barata_so_entre_recomendaveis():
    base = {"pontos": {}, "dim_A": 70, "dim_B": 70, "dim_C": 70, "dim_D": 70}
    rk = pd.DataFrame([
        {**base, "nome": "Alvo", "pessoa": "a", "indice": 70.0, "faixa": "recomendavel", "preco": {"preco_base_eur": 1e7}},
        {**base, "nome": "Fraco", "pessoa": "b", "indice": 69.0, "faixa": "baixa_confianca", "preco": {"preco_base_eur": 1e6}},
    ])
    assert Al.alternatives(rk, "a")["mais_barato"] is None
    rk.loc[1, "faixa"] = "recomendavel"
    rk.loc[1, "indice"] = 72.0
    mb = Al.alternatives(rk, "a")["mais_barato"]
    assert mb and "MAIOR" in mb["porque"]


# ───────────────────────────── backtest ─────────────────────────────
def test_backtest_minutos_depois_desconhecidos_quando_o_time_sai_da_base(monkeypatch):
    """Antes: quem sumia da base depois do corte virava 0 min ('não jogou'), mesmo quando o TIME dele também sumiu
    (liga fora da cobertura) — ausência de dado virava zero na métrica 'sem sobrevivência'."""
    from src.validation import backtest as B

    cut = "2024-07-01"
    st = pd.DataFrame({"core": ["a", "b"], "player_name": ["A", "B"], "comp": ["L", "L"], "family": ["ST", "ST"],
                       "team_name": ["Time Coberto", "Time Sumido"], "ultimo_time": ["Time Coberto", "Time Sumido"],
                       "modelo": [60.0, 50.0], "desempenho_90": [60.0, 50.0], "minutos": [2000, 2000], "jogos": [25, 25],
                       "nota_anterior": [7.0, 6.8]})
    games = pd.DataFrame({"core": ["a", "b"], "day": ["2024-01-10", "2024-01-10"], "team_name": ["Time Coberto",
                          "Time Sumido"], "minutes": [90, 90], "player_name": ["A", "B"], "match_id": [1, 2]})
    # rodada 34: "o time jogou e ele não" exige jogos COM números por jogador (o colega "c" em 12 partidas); um placar
    # solto não diz quem entrou em campo
    games = pd.concat([games, pd.DataFrame({"core": "c", "day": [f"2024-09-{d:02d}" for d in range(1, 13)], "minutes": 90,
                                            "team_name": "Time Coberto", "player_name": "C", "match_id": range(3, 15)})])
    matches = pd.DataFrame({"day": ["2024-01-10", "2024-01-10", "2024-09-01"], "comp": ["L", "L", "L"],
                            "home_team_name": ["Time Coberto", "Time Sumido", "Time Coberto"],
                            "away_team_name": ["X", "Y", "Z"]})
    monkeypatch.setattr(B, "outcome_after", lambda *a, **k: pd.DataFrame({"core": ["c"], "minutos_depois": [1080.0],
                                                                        "nota": [7.0], "producao": [50.0]}))
    out = B.cutoff_rows(games, matches, cut, B.config(), state=st)
    df = out["linhas"].set_index("core")
    assert df.loc["a", "minutos_depois"] == 0            # o time jogou e ele não: 0 é fato
    assert pd.isna(df.loc["b", "minutos_depois"])        # o time sumiu da base: desconhecido, nunca zero
    assert out["contagens"]["sem_cobertura_depois"] == 1


def test_backtest_contratacoes_pelos_jogos_declaram_vies_de_sobrevivencia():
    from src.validation import backtest as B

    g = pd.DataFrame({"core": ["a"] * 6, "player_name": ["A"] * 6, "team_name": ["T1"] * 3 + ["T2"] * 3,
                      "day": ["2024-01-01", "2024-01-08", "2024-01-15", "2024-02-01", "2024-02-08", "2024-02-15"],
                      "minutes": [90] * 6, "rating": [7.0] * 6, "match_id": range(6)})
    m = pd.DataFrame({"day": g["day"], "comp": "L", "home_team_name": g["team_name"], "away_team_name": "X"})
    res = B.transfers_backtest(g, m, B.config(), transfers=pd.DataFrame(), n_boot=10,
                               span={"inicio": "2020-01-01", "fim": "2030-01-01"})
    assert "SOBREVIVÊNCIA" in res["regra"] and "inclui quem jogou pouco ou nada" not in res["regra"]


# ───────────────────────────── vitrine ─────────────────────────────
def test_vitrine_nao_conta_exemplos_simulados_como_base_real(tmp_path):
    """Antes: o arquivo público somava 7 partidas 'simulated' (exemplos internos) no total de registros."""
    import json
    import sqlite3

    from src.tools import vitrine_publica as VP

    p = tmp_path / "b.db"
    with sqlite3.connect(p) as c:
        c.execute("create table matches (match_id integer primary key, competition_name text, season_name text, "
                  "match_date text, home_team_name text, away_team_name text, home_score integer, away_score integer, "
                  "data_level text, data_source text)")
        c.executemany("insert into matches values (?,?,?,?,?,?,?,?,?,?)", [
            (1, "Copa Aberta", "2026", "2026-11-28", "A", "B", 3, 1, "RESULT", "openfootball"),
            (2, "Copa Aberta", "2026", "2026-11-27", "Sim A", "Sim B", 2, 2, "SIMULATED", "simulated"),
            (3, "Copa Aberta", "2026", "2026-11-26", "Up A", "Up B", 1, 1, "UPLOAD", "upload")])
    data = VP.build(p, today="2026-12-22")
    cov = data["cobertura"]
    assert cov["total_registros"] == 1
    assert {r["fonte"] for r in cov["por_fonte"]} == {"openfootball"}
    assert all("simulated" not in r["fontes"] for r in cov["por_competicao"])
    # 2ª barreira na leitura (arquivo antigo/editado à mão)
    raw = {**data, "cobertura": {**cov, "por_fonte": cov["por_fonte"] + [{"fonte": "simulated", "registros": 7}]}}
    assert {r["fonte"] for r in VP.sanitize(raw)["cobertura"]["por_fonte"]} == {"openfootball"}
    pub = json.loads(open("public/vitrine_publica.json", encoding="utf-8").read())
    assert all(r["fonte"] not in ("simulated", "upload") for r in pub["cobertura"]["por_fonte"])
    assert pub["cobertura"]["total_registros"] == sum(pub["cobertura"][k] for k in ("com_lances", "com_estatisticas",
                                                                                   "so_placar"))


# ───────────────────────────── perfil do rival ─────────────────────────────
def test_reacao_do_rival_ignora_partidas_simuladas(tmp_path):
    """Antes: 'como reage quando sai atrás' contava partidas de exemplo (SIMULATED) como jogos reais do rival."""
    import sqlite3

    from src.analytics import opponent_profile as OP

    class _DB:
        def connect(self):
            return sqlite3.connect(p)

    p = tmp_path / "r.db"
    c = sqlite3.connect(p)
    c.execute("CREATE TABLE matches (match_id INT, match_date TEXT, home_team_name TEXT, away_team_name TEXT, "
              "home_score INT, away_score INT, competition_name TEXT, data_level TEXT, data_source TEXT)")
    c.execute("CREATE TABLE match_timeline (match_id INT, minute INT, extra_minute INT, team_name TEXT, "
              "player_name TEXT, related_player TEXT, event_type TEXT, detail TEXT)")
    c.executemany("INSERT INTO matches VALUES (?,?,?,?,?,?,?,?,?)", [
        (1, "2026-12-10", "Rival", "A", 2, 1, "Liga", "BOXSCORE", "espn"),
        (2, "2026-12-03", "Rival", "B", 0, 1, "Liga", "SIMULATED", "simulated")])
    c.executemany("INSERT INTO match_timeline VALUES (?,?,?,?,?,?,?,?)", [
        (1, 20, None, "A", "x", None, "Goal", "Normal Goal"), (1, 60, None, "Rival", "y", None, "Goal", ""),
        (1, 85, None, "Rival", "z", None, "Goal", ""), (2, 70, None, "B", "w", None, "Goal", "Normal Goal")])
    c.commit()
    c.close()
    r = OP.behind_from_db(_DB(), ["Rival"], 20)
    assert r["jogos"] == 1 and r["ficou_atras"] == 1 and r["perdeu"] == 0


def test_corte_da_pre_selecao_e_contado():
    from src.recruitment.profile import SearchProfile

    u = _universe()
    pool, stats = Dc.candidate_pool(u, SearchProfile(clube="Comprador FC", posicao="ST"), limit=10)
    assert len(pool) == 10 and stats["fora_pre_selecao"] > 0


def test_backtest_homonimo_decidido_so_pelo_passado(monkeypatch):
    """Falha aberta da auditoria r29: homônimos eram decididos com jogos DEPOIS do corte (seleção com o futuro).
    Agora: ambíguo antes do corte = homônimo (fora); ambíguo só depois = 'alvo_ambiguo_depois' (contado à parte)."""
    from src.validation import backtest as B

    cut = "2024-07-01"
    st = pd.DataFrame({"core": ["p", "f", "ok"], "player_name": ["P", "F", "OK"], "comp": ["L"] * 3,
                       "family": ["ST"] * 3, "team_name": ["Alfa", "Beta", "Gama"],
                       "ultimo_time": ["Alfa", "Beta", "Gama"], "modelo": [60.0, 55.0, 50.0],
                       "desempenho_90": [60.0, 55.0, 50.0], "minutos": [2000] * 3, "jogos": [25] * 3,
                       "nota_anterior": [7.0, 6.9, 6.8]})
    games = pd.DataFrame({
        "core": ["p", "p", "f", "f", "f", "ok", "ok"],
        "day": ["2024-01-10", "2024-01-11", "2024-01-10", "2024-09-01", "2024-09-02", "2024-01-10", "2024-09-01"],
        "team_name": ["Alfa", "Delta", "Beta", "Beta", "Epsilon", "Gama", "Gama"],
        "minutes": [90] * 7, "player_name": ["P", "P", "F", "F", "F", "OK", "OK"], "match_id": list(range(7)),
        "comp": ["L"] * 7, "family": ["ST"] * 7})
    matches = pd.DataFrame({"day": ["2024-01-10", "2024-09-01"], "comp": ["L", "L"],
                            "home_team_name": ["Alfa", "Beta"], "away_team_name": ["Gama", "Gama"],
                            "home_score": [1, 0], "away_score": [0, 0], "match_id": [100, 101]})
    monkeypatch.setattr(B, "outcome_after", lambda *a, **k: pd.DataFrame({"core": ["ok"], "minutos_depois": [900]}))
    out = B.cutoff_rows(games, matches, cut, B.config(), state=st)
    c = out["contagens"]
    assert c["homonimos_fora"] == 1                       # 'p': ambíguo ANTES do corte
    assert c["alvo_ambiguo_depois"] == 1                  # 'f': ambíguo só depois — motivo próprio, contado
    assert set(out["linhas"]["core"]) == {"ok"}
