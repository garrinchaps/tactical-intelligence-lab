"""Rodada 29 — carga em 5 camadas, pós-jogo e perfil do adversário (Agente 03+04+08)."""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import pytest

from src.analytics import opponent_profile as OP
from src.analytics import postmatch as PM
from src.squad import load as L

REF = "2026-12-18"


def _games(dates, mins, comps=None):
    d = {"data": dates, "minutos": mins}
    if comps:
        d["competicao"] = comps
    return pd.DataFrame(d)


# ------------------------------------------------------------------------------------------------ carga
def test_goleiro_270_min_nao_gera_o_mesmo_alerta_que_ponta():
    g = _games(["2026-12-16", "2026-12-14", "2026-12-11"], [90, 90, 90])
    gk = L.readiness(L.player_load(g, REF, "GK"), "GK")
    rw = L.readiness(L.player_load(g, REF, "RW"), "RW")
    assert rw["fadiga"]["nivel"] == "sinal" and rw["alerta"] == L.ALERT_TEXT
    assert gk["fadiga"]["nivel"] == "sem sinal" and gk["alerta"] == ""
    assert gk["setor"] == "goleiro" and rw["setor"] == "ataque"
    assert gk["regra"]["min_7d"] > rw["regra"]["min_7d"]


def test_todos_os_setores_tem_regra():
    for role, sec in (("GK", "goleiro"), ("CB", "zaga"), ("LB", "laterais"), ("RWB", "laterais"), ("CM", "meio"),
                      ("DM", "meio"), ("ST", "ataque"), ("LW", "ataque")):
        assert L.sector(role) == sec and sec in L.FATIGUE_RULES


def test_minutos_faltando_inconclusivo():
    g = _games(["2026-12-15", "2026-12-12"], [None, None])
    r = L.readiness(L.player_load(g, REF, "CM"), "CM")
    assert r["incerteza"]["nivel"] == "inconclusivo" and r["fadiga"]["nivel"] == "inconclusivo"
    g2 = pd.DataFrame({"data": ["2026-12-16", "2026-12-08"], "minutos": [None, 90],
                       "estado": ["sem_minutos", "jogou"]})
    r2 = L.readiness(L.player_load(g2, REF, "CM"), "CM")
    assert r2["incerteza"]["nivel"] in ("alta", "inconclusivo")
    assert r2["fadiga"]["nivel"] == "inconclusivo"                       # piso não vira "sem sinal"


def test_exposicao_28_dias_prorrogacao_e_competicoes():
    g = _games(["2026-12-16", "2026-12-12", "2026-12-01", "2026-11-25"], [120, 90, 90, 90],
               ["Copa do Brasil", "Brasileirão", "Brasileirão", "Libertadores"])
    lo = L.player_load(g, REF, "CB")
    assert lo["min_28d"] == 390 and lo["jogos_28d"] == 4 and lo["prorrogacoes_28d"] == 1
    assert len(lo["competicoes_28d"]) == 3
    r = L.readiness(lo, "CB")
    assert "prorrogação" in r["exposicao"]["texto"] and "competições diferentes" in r["exposicao"]["texto"]
    assert "ESTIMATIVA" in r["recuperacao"]["texto"]


def test_descanso_curto_dispara_na_linha_mas_nao_no_goleiro():
    g = _games(["2026-12-16"], [90])                                  # 2 dias de descanso depois de 90 min
    assert L.readiness(L.player_load(g, REF, "LB"), "LB")["fadiga"]["nivel"] == "sinal"
    assert L.readiness(L.player_load(g, REF, "GK"), "GK")["fadiga"]["nivel"] == "sem sinal"


def test_disponibilidade_so_o_publicado():
    g = _games(["2026-12-10"], [90])
    assert "lesão muscular" in L.readiness(L.player_load(g, REF, "ST"), "ST", "lesão muscular")["disponibilidade"]["texto"]
    assert L.readiness(L.player_load(g, REF, "ST"), "ST")["disponibilidade"]["nivel"] == "nada publicado"


def test_nenhum_texto_promete_lesao():
    scen = [(["2026-12-16", "2026-12-14", "2026-12-11"], [90, 90, 90]), (["2026-12-16"], [90]),
            (["2026-12-15"], [None]), (["2026-12-01"], [90]), ([], [])]
    texts = [L.LIMITS, L.READINESS_LIMITS, L.ALERT_TEXT]
    for dates, mins in scen:
        for role in ("GK", "CB", "LB", "CM", "RW", ""):
            r = L.readiness(L.player_load(_games(dates, mins), REF, role), role, "dúvida")
            texts += [r[k]["texto"] for k in ("exposicao", "fadiga", "recuperacao", "disponibilidade", "incerteza")]
            texts += [r["alerta"], r["premissa"]]
    low = " ".join(texts).lower()
    for bad in ("vai se lesionar", "lesão certa", "vai machucar", "lesão iminente"):
        assert bad not in low
    with pytest.raises(ValueError):
        L.safe_text("ele vai se lesionar")


def test_readiness_rows_tabela():
    lo = L.player_load(_games(["2026-12-16", "2026-12-14", "2026-12-11"], [90, 90, 90]), REF, "RW")
    df = pd.DataFrame({"nome": ["A", "B"], "prontidao": [L.readiness(lo, "RW"), L.readiness(lo, "GK")]})
    t = L.readiness_rows(df)
    assert list(t["Jogador"]) == ["A", "B"] and "Fadiga potencial" in t


# ---------------------------------------------------------------------------------------------- pós-jogo
THIS = {"f_xg": 0.6, "c_xg": 2.1, "f_shots_total": 8, "c_shots_total": 17, "f_shots_on_target": 2,
        "c_shots_on_target": 7, "c_big_chances": 4, "f_possession_pct": 62, "f_crosses_total": 25,
        "c_passes_total": 300, "f_tackles_won": 10, "f_interceptions": 5, "f_fouls": 10}


def _hist(n=6, start="2026-11-01", match_id0=100):
    d0 = pd.Timestamp(start)
    return pd.DataFrame([{"match_id": match_id0 + i, "match_date": (d0 + pd.Timedelta(days=5 * i)).strftime("%Y-%m-%d"),
                          "home_team_name": "Nós", "away_team_name": f"Rival {i}", "f_xg": 1.4, "c_xg": 1.0,
                          "f_shots_total": 13, "c_shots_total": 10, "f_shots_on_target": 5, "c_shots_on_target": 3,
                          "f_crosses_total": 12, "f_possession_pct": 55, "c_big_chances": 1}
                         for i in range(n)])


def test_comparacao_usa_so_jogos_anteriores():
    h = _hist(10)                                    # 01/11 … 16/12
    h = pd.concat([h, pd.DataFrame([{"match_id": 999, "match_date": "2026-11-21", "home_team_name": "Nós",
                                     "away_team_name": "Adversário FC", "f_xg": 9}])], ignore_index=True)
    prev = PM.previous_only(h, match_id=500, match_date="2026-11-22", opponent_names=["Adversário FC"])
    d = pd.to_datetime(prev["match_date"])
    assert (d < pd.Timestamp("2026-11-22")).all() and len(prev) == 5
    assert 999 not in set(prev["match_id"])          # a cópia do mesmo jogo (outra fonte, ±1 dia) sai
    assert 500 not in set(prev["match_id"])
    assert d.is_monotonic_decreasing


def test_plano_ausente_e_dito():
    pm = PM.build(THIS, _hist(5), "Nós", "BOXSCORE", 0, 2, None, None)
    assert pm["plano"]["tem_plano"] is False
    assert "Não há plano de jogo registrado" in pm["plano"]["itens"][0]["texto"]


def test_boxscore_nao_fala_de_coordenadas():
    pm = PM.build(THIS, _hist(5), "Nós", "BOXSCORE", 0, 2, None, None)
    claims = " ".join(PM.all_claims(pm)).lower()
    for w in PM.SPATIAL_WORDS:
        assert w not in claims, w
    assert any("sem lances" in t.lower() for t in pm["limites"])
    assert pm["reacao"] == []


def test_rotulos_e_numeros_em_cada_afirmacao():
    pm = PM.build(THIS, _hist(5), "Nós", "BOXSCORE", 0, 2, None, None)
    for k in ("funcionou", "falhou", "ajustes", "individual"):
        for x in pm[k]:
            assert x["rotulo"] in (PM.FATO, PM.PADRAO, PM.INTERP)
    assert any("xG" in x["texto"] for x in pm["falhou"])
    assert any("porque:" in x["texto"] for x in pm["ajustes"])         # ajuste ligado à evidência
    assert pm["ultimos"]["jogos"] == 5 and pm["ultimos"]["linhas"]


def test_individual_sem_nota_nao_inventa():
    its = PM.individual(None, "Nós")
    assert len(its) == 1 and "não traz nota" in its[0]["texto"]
    r = pd.DataFrame({"jogador": ["A", "B", "C", "D", "E"], "equipe": ["Nós"] * 4 + ["Eles"],
                      "nota": [7.5, 6.1, None, 5.2, 9.0], "minutos": [90, 90, 90, 20, 90]})
    its = PM.individual(r, "Nós")
    txt = " ".join(x["texto"] for x in its)
    assert "A" in txt and "E —" not in txt and "D —" not in txt and "C —" not in txt


def test_plano_registrado_e_comparado(tmp_path):
    p = str(tmp_path / "planos.jsonl")
    day = date.today() + timedelta(days=3)
    assert PM.register_plan("Nós", "Eles", f"{day:%Y-%m-%d}T22:00Z", "Atacar com cruzamentos e pressão alta", p)
    assert not PM.register_plan("Nós", "Eles", f"{day:%Y-%m-%d}T22:00Z", "Atacar com cruzamentos e pressão alta", p)
    assert not PM.register_plan("Nós", "Eles", "2020-01-01T22:00Z", "plano velho", p)      # jogo passado: não grava
    plan = PM.find_plan(["Nós"], ["Eles"], f"{day:%Y-%m-%d}", p)
    assert plan is not None
    pm = PM.build(THIS, _hist(5), "Nós", "BOXSCORE", 0, 2, None, plan)
    txt = " ".join(x["texto"] for x in pm["plano"]["itens"])
    assert pm["plano"]["tem_plano"] and "cruzamentos" in txt and "executado" in txt
    assert PM.find_plan(["Nós"], ["Outro"], f"{day:%Y-%m-%d}", p) is None


def test_events_vector_e_reacao():
    ev = pd.DataFrame({"period": [1] * 6, "minute": [5, 10, 20, 30, 40, 50], "second": [0] * 6,
                       "team_name": ["Nós", "Nós", "Eles", "Nós", "Eles", "Nós"],
                       "type_name": ["Pass", "Shot", "Shot", "Pass", "Pass", "Shot"],
                       "shot_outcome_name": [None, "Goal", "Saved", None, None, "Off T"],
                       "shot_statsbomb_xg": [None, 0.4, 0.1, None, None, 0.05],
                       "x": [50, 110, 100, 60, 40, 90], "y": [40, 40, 40, 30, 30, 40]})
    v = PM.events_vector(ev, "Nós")
    assert v["f_shots_total"] == 2 and v["f_xg"] == 0.45 and v["f_shots_on_target"] == 1
    assert v["c_shots_total"] == 1 and v["f_possession_pct"] == pytest.approx(66.7, 0.1)
    pm = PM.build(v, pd.DataFrame(), "Nós", "EVENTS", 1, 0, None, None, ev)
    assert pm["reacao"] and pm["ultimos"]["jogos"] == 0


# ---------------------------------------------------------------------------------- perfil do adversário
def test_reacao_quando_esta_atras():
    m = pd.DataFrame([
        {"match_id": 1, "home_team_name": "Rival", "away_team_name": "A", "home_score": 2, "away_score": 1},   # virou
        {"match_id": 2, "home_team_name": "B", "away_team_name": "Rival", "home_score": 2, "away_score": 0},   # perdeu
        {"match_id": 3, "home_team_name": "Rival", "away_team_name": "C", "home_score": 1, "away_score": 0},   # nunca atrás
        {"match_id": 4, "home_team_name": "Rival", "away_team_name": "D", "home_score": 1, "away_score": 1},   # incompleto
    ])
    g = pd.DataFrame([
        {"match_id": 1, "minute": 10, "team_name": "A", "own_goal": False},
        {"match_id": 1, "minute": 50, "team_name": "Rival", "own_goal": False},
        {"match_id": 1, "minute": 80, "team_name": "Rival", "own_goal": False},
        {"match_id": 2, "minute": 30, "team_name": "B", "own_goal": False},
        {"match_id": 2, "minute": 60, "team_name": "B", "own_goal": False},
        {"match_id": 3, "minute": 5, "team_name": "C", "own_goal": True},          # gol contra do C = gol do Rival
        {"match_id": 4, "minute": 5, "team_name": "Rival", "own_goal": False},
    ])
    r = OP.behind_reaction(m, g, ["Rival"])
    assert r["jogos_com_linha_do_tempo"] == 3 and r["incompletos"] == 1
    assert r["ficou_atras"] == 2 and r["virou"] == 1 and r["perdeu"] == 1
    assert r["gols_marcados_atras"] == 1 and r["minutos_ate_empatar"] == [40.0]
    a = OP.behind_text(r, "Rival")
    assert a["estado"] == "respondido" and "Ficou atrás em 2 de 3" in a["texto"] and "Amostra pequena" in a["texto"]


def test_cinco_perguntas_com_lacunas_ditas():
    ans = OP.build_answers("Rival", {}, {}, [], {})
    assert [a["pergunta"] for a in ans] == OP.QUESTIONS
    assert all(a["estado"] == "lacuna" for a in ans)
    ident = {"estatisticas": {"jogos": 10, "perfil": {"posse_pct": 58, "pct_bolas_longas": 9, "ppda_aprox": 8.2,
                                                      "xg_contra": 1.3},
                              "referencia": {"posse_pct": 50, "ppda_aprox": 10.0}, "estilo": ["propõe o jogo"]}}
    ans = OP.build_answers("Rival", ident, {"padroes": [{"problema": "cede chutes", "jogos_acima": 5, "jogos": 8}]},
                           [{"nome": "Fulano", "papel": "ST", "gols": 4, "assistencias": None}], {})
    st = {a["pergunta"]: a for a in ans}
    assert st["Como constrói"]["estado"] == "respondido" and "58%" in st["Como constrói"]["texto"]
    assert "APROXIMADO" in st["Onde pressiona"]["texto"]
    assert "só com lances" in st["Que espaços concede"]["texto"]
    assert "sem registro de assistência" in st["Jogadores mais importantes"]["texto"].replace("assistência(s)", "assistência")
    assert st["Como reage quando está atrás"]["estado"] == "lacuna"


class _DB:
    def __init__(self, p):
        self.p = p

    def connect(self):
        import sqlite3

        return sqlite3.connect(self.p)


def test_reacao_pelo_banco_conta_a_mesma_partida_uma_vez(tmp_path):
    import sqlite3

    p = tmp_path / "r.db"
    c = sqlite3.connect(p)
    c.execute("CREATE TABLE matches (match_id INT, match_date TEXT, home_team_name TEXT, away_team_name TEXT, "
              "home_score INT, away_score INT, competition_name TEXT)")
    c.execute("CREATE TABLE match_timeline (match_id INT, minute INT, extra_minute INT, team_name TEXT, "
              "player_name TEXT, related_player TEXT, event_type TEXT, detail TEXT)")
    c.executemany("INSERT INTO matches VALUES (?,?,?,?,?,?,?)", [
        (1, "2026-12-10", "Rival", "A", 2, 1, "Liga"), (500000001, "2026-12-10", "Rival", "A", 2, 1, "Liga"),
        (2, "2026-12-03", "B", "Rival", 1, 0, "Liga")])
    c.executemany("INSERT INTO match_timeline VALUES (?,?,?,?,?,?,?,?)", [
        (1, 20, None, "A", "x", None, "Goal", "Normal Goal"), (1, 60, None, "Rival", "y", None, "Goal - Header", ""),
        (1, 85, None, "Rival", "z", None, "Penalty - Scored", ""), (1, 88, None, "Rival", "g", None, "Goal Kick", ""),
        (2, 70, None, "B", "w", None, "Goal", "Normal Goal")])
    c.commit()
    c.close()
    r = OP.behind_from_db(_DB(p), ["Rival"], 20)
    assert r["jogos"] == 2 and r["ficou_atras"] == 2 and r["virou"] == 1 and r["perdeu"] == 1   # tiro de meta não é gol


def test_team_loads_leva_a_competicao(tmp_path):
    import sqlite3

    p = tmp_path / "c.db"
    c = sqlite3.connect(p)
    c.execute("CREATE TABLE matches (match_id INT, match_date TEXT, home_team_name TEXT, away_team_name TEXT, "
              "home_score INT, away_score INT, competition_name TEXT)")
    c.execute("CREATE TABLE match_player_stats (match_id INT, team_name TEXT, player_name TEXT, minutes INT)")
    c.executemany("INSERT INTO matches VALUES (?,?,?,?,1,0,?)", [(1, "2026-12-15", "Clube", "A", "Liga"),
                                                                (2, "2026-11-25", "B", "Clube", "Copa")])
    c.executemany("INSERT INTO match_player_stats VALUES (?,?,?,?)", [(1, "Clube", "Fulano", 90), (2, "Clube", "Fulano", 120)])
    c.commit()
    c.close()
    r = L.team_loads(_DB(p), ["Clube"], REF)["Fulano"]
    assert r["jogos_28d"] == 2 and r["prorrogacoes_28d"] == 1 and set(r["competicoes_28d"]) == {"Liga", "Copa"}
