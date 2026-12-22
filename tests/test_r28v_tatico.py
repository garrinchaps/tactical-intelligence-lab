"""Rodada 28v — leitura tática (Mesa §20, Barcelona × Espanyol): TIL-VULN-089…096, TIL-DATA-097, TIL-MODEL-098,
TIL-PLAN-099 e TIL-UX-088. Tudo com bases temporárias (tmp_path) e dados sintéticos — nenhuma base real."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

FOTMOB = 12_000_000_000


def _db(tmp_path):
    from src.data_hub.db import DataHubDB
    from src.data_hub.sources.fotmob import FotmobProvider

    db = DataHubDB(tmp_path / "t.db")
    FotmobProvider(db, enabled=False).ensure_tables()
    return db


def _match(db, mid, home, away, date, comp="Liga", lineups=(), stats=(), team_stats=()):
    db.upsert_matches([{"match_id": mid, "source_match_id": str(mid), "competition_name": comp, "season_name": "2026",
                        "match_date": date, "home_team_name": home, "away_team_name": away, "home_score": 0,
                        "away_score": 1, "status": "FT", "data_source": "fotmob", "data_level": "BOXSCORE"}])
    db.save_boxscore(mid, {"team_stats": list(team_stats), "timeline": [],
                           "lineups": [{"team_name": t, "player_name": p, "shirt_number": "", "position": pos,
                                        "is_starter": 1, "formation": "4-4-2", "coach": ""} for t, p, pos in lineups],
                           "player_stats": [{"team_name": t, "player_name": p, "position": "", "minutes": s.get("minutes", 90),
                                             "rating": 6.5, "stats": s} for t, p, s in stats]})


@pytest.fixture
def ref_geral(monkeypatch, tmp_path):
    """Régua geral (atuações) sintética e isolada — nunca a de data/processed."""
    from src.analytics import rating_box as RB

    rng = np.random.default_rng(0)
    ref = pd.DataFrame({"funcao": ["zagueiro"] * 60 + ["lateral"] * 60,
                        "driblado90": np.r_[rng.uniform(0.1, 0.8, 60), rng.uniform(0.2, 0.9, 60)],
                        "desarmes_ganhos90": rng.uniform(1, 3, 120), "jogador": [f"p{i}" for i in range(120)],
                        "equipe": "X"})
    monkeypatch.setattr(RB, "reference", lambda path=None: ref)
    monkeypatch.setattr(RB, "REF_PATH", tmp_path / "rb.parquet")
    return ref


# ------------------------------------------------------------------ TIL-VULN-091 — cobertura por número
def test_091_numero_medido_em_3_de_8_jogos(tmp_path, ref_geral):
    from src.analytics import vulnerabilities as V

    db = _db(tmp_path)
    for i in range(8):
        st = {"minutes": 90, "matchstats.headers.tackles": 2}
        if i < 3:                                   # só 3 jogos com o número medido para o time
            st["dribbled_past"] = 4
        _match(db, FOTMOB + i, "Alvo", f"R{i}", f"2026-10-{i + 1:02d}", lineups=[("Alvo", "Zé Zagueiro", "CB")],
               stats=[("Alvo", "Zé Zagueiro", st)])
    P = V._player_season(db, V._recent_ids(db, ["Alvo"], 12), ["Alvo"])
    row = P.iloc[0].to_dict()
    cv = V.coverage(row, "dribbled_past")
    assert row["jogos"] == 8 and cv["jogos"] == 3 and cv["minutos"] == 270 and cv["parcial"]
    assert row["dribbled_past_90"] == pytest.approx(4.0)            # 12 em 270 min, não 12 em 720
    r = V.team_vulnerabilities(db, ["Alvo"], 12)
    f = next(a for a in r["achados"] if a["tipo"] == "driblado")
    assert "medido em 3 de 8 jogos" in f["base"] and "cobertura parcial" in f["base"]
    assert "8 jogos, 720 min" not in f["base"]


def test_091_jogo_medido_sem_o_numero_dele_conta_zero(tmp_path, ref_geral):
    """A FotMob omite o número que deu zero: se o companheiro tem a chave no jogo, ele tem 0 — e o jogo entra."""
    from src.analytics import vulnerabilities as V

    db = _db(tmp_path)
    for i in range(6):
        mine = {"minutes": 90, "dribbled_past": 3} if i < 2 else {"minutes": 90}
        _match(db, FOTMOB + i, "Alvo", f"R{i}", f"2026-10-{i + 1:02d}",
               lineups=[("Alvo", "Zé", "CB"), ("Alvo", "Colega", "CB")],
               stats=[("Alvo", "Zé", mine), ("Alvo", "Colega", {"minutes": 90, "dribbled_past": 1})])
    P = V._player_season(db, V._recent_ids(db, ["Alvo"], 12), ["Alvo"]).set_index("jogador")
    cv = V.coverage(P.loc["Zé"].to_dict(), "dribbled_past")
    assert cv["jogos"] == 6 and not cv["parcial"]
    assert P.loc["Zé"]["dribbled_past_90"] == pytest.approx(1.0)     # 6 em 540 min (antes: 6 em 180 = 3,0)


def test_091_sem_medicao_nao_vira_zero():
    from src.analytics.vulnerabilities import coverage, coverage_text

    assert coverage({"cob": {}, "jogos": 5}, "dribbled_past") == {}
    assert coverage_text({}) == "sem medição deste número"


# ------------------------------------------------------------------ TIL-VULN-092 — universo da régua
def test_092_regua_da_mesma_competicao_com_15_jogadores(tmp_path, ref_geral):
    from src.analytics import vulnerabilities as V

    db = _db(tmp_path)
    teams = [f"T{k}" for k in range(18)]
    mid = FOTMOB
    for rnd in range(3):                            # 18 outros times, 3 jogos cada, 1 zagueiro titular por time
        for k in range(0, 18, 2):
            a, b = teams[k], teams[(k + 1 + 2 * rnd) % 18]
            if a == b:
                b = teams[(k + 3) % 18]
            _match(db, mid, a, b, f"2026-09-{rnd * 9 + k // 2 + 1:02d}",
                   lineups=[(a, f"CB {a}", "CB"), (b, f"CB {b}", "CB")],
                   stats=[(a, f"CB {a}", {"minutes": 90, "dribbled_past": 0.3 + k / 40}),
                          (b, f"CB {b}", {"minutes": 90, "dribbled_past": 0.4})])
            mid += 1
    for i in range(6):
        _match(db, mid, "Alvo", teams[i], f"2026-10-{i + 1:02d}", lineups=[("Alvo", "Zé Alvo", "CB")],
               stats=[("Alvo", "Zé Alvo", {"minutes": 90, "dribbled_past": 3})])
        mid += 1
    r = V.team_vulnerabilities(db, ["Alvo"], 12)
    ctx = r["regua"]["contexto"]
    assert ctx["por_funcao"]["zagueiro"] >= 15 and ctx["competicoes"] == ["Liga"] and ctx["minutos_minimos"] == 270
    f = next(a for a in r["achados"] if a["tipo"] == "driblado")
    assert "de outros times de Liga" in f["regua"] and "régua geral" not in f["regua"]


def test_092_regua_geral_rotulada_quando_falta_amostra(tmp_path, ref_geral):
    from src.analytics import vulnerabilities as V

    db = _db(tmp_path)
    for i in range(5):
        _match(db, FOTMOB + i, "Alvo", f"R{i}", f"2026-10-{i + 1:02d}", lineups=[("Alvo", "Zé", "CB")],
               stats=[("Alvo", "Zé", {"minutes": 90, "dribbled_past": 3})])
    f = next(a for a in V.team_vulnerabilities(db, ["Alvo"], 12)["achados"] if a["tipo"] == "driblado")
    assert "régua geral" in f["regua"] and "atuações" in f["regua"] and "competições misturadas" in f["regua"]


def test_092_ficha_da_regua_geral(tmp_path):
    from src.analytics import rating_box as RB

    db = _db(tmp_path)
    for i in range(3):
        _match(db, FOTMOB + i, "A", "B", f"2026-08-0{i + 1}", comp="Liga X" if i else "Copa Y",
               lineups=[("A", "Zé", "CB")], stats=[("A", "Zé", {"minutes": 90, "dribbled_past": 1})])
    path = tmp_path / "rb.parquet"
    assert RB.build_reference(db, 10, path) == 3
    meta = RB.reference_meta(path)
    assert meta["data_inicio"] == "2026-08-01" and meta["data_fim"] == "2026-08-03"
    assert meta["competicoes"] == {"Liga X": 2, "Copa Y": 1} and meta["minutos_minimos"] == 30
    assert meta["unidade"].startswith("atuação") and meta["por_funcao"] == {"zagueiro": 3}


# ------------------------------------------------------------------ TIL-VULN-093 — identidade
def test_093_homonimos_do_mesmo_clube_ficam_separados(tmp_path):
    from src.analytics import vulnerabilities as V

    db = _db(tmp_path)
    for i in range(4):
        _match(db, FOTMOB + i, "Alvo", f"R{i}", f"2026-10-{i + 1:02d}",
               lineups=[("Alvo", "Gabriel", "CB")],
               stats=[("Alvo", "Gabriel", {"minutes": 90, "fotmob_id": 111 if i < 2 else 222, "dribbled_past": 1})])
        _match(db, FOTMOB + 100 + i, "Alvo", f"S{i}", f"2026-11-{i + 1:02d}",
               stats=[("Alvo", "Gabriel", {"minutes": 90, "fotmob_id": 111 if i % 2 else 222})])
    P = V._player_season(db, V._recent_ids(db, ["Alvo"], 20), ["Alvo"], min_games=1, min_minutes=1)
    assert sorted(P["pid"]) == ["fm:111", "fm:222"] and P["homonimo"].all()


def test_093_homonimos_de_times_diferentes_e_atleta_transferido(tmp_path):
    from src.analytics import vulnerabilities as V

    db = _db(tmp_path)
    for i in range(3):
        _match(db, FOTMOB + i, "Time A", "Time B", f"2026-10-{i + 1:02d}",
               stats=[("Time A", "Pedro", {"minutes": 90}), ("Time B", "Pedro", {"minutes": 90}),
                      ("Time A", "Lucas", {"minutes": 90, "fotmob_id": 9})])
        _match(db, FOTMOB + 10 + i, "Time C", "Time D", f"2026-11-{i + 1:02d}",
               stats=[("Time C", "Lucas", {"minutes": 90, "fotmob_id": 9})])          # o mesmo Lucas, outro clube
    ids = [FOTMOB + i for i in range(3)] + [FOTMOB + 10 + i for i in range(3)]
    P = V._player_season(db, ids, None, min_games=1, min_minutes=1)
    pedros = P[P["jogador"] == "Pedro"]
    assert len(pedros) == 2 and set(pedros["equipe"]) == {"Time A", "Time B"}      # nada de fundir pelo nome
    lucas = P[P["jogador"] == "Lucas"]
    assert len(lucas) == 1 and lucas.iloc[0]["jogos"] == 6                         # mesmo id = mesma pessoa


# ------------------------------------------------------------------ TIL-VULN-094 — chão × alto
def test_094_duelo_no_chao_so_com_o_numero_do_chao(tmp_path, ref_geral):
    from src.analytics import vulnerabilities as V

    db = _db(tmp_path)
    for i in range(5):
        _match(db, FOTMOB + i, "Alvo", f"R{i}", f"2026-10-{i + 1:02d}",
               lineups=[("Alvo", "Perde Alto", "CB"), ("Alvo", "Perde Chao", "CB"), ("Alvo", "So Total", "CB")],
               stats=[("Alvo", "Perde Alto", {"minutes": 90, "aerials_won": 1, "aerials_won_total": 4,
                                              "ground_duels_won": 5, "ground_duels_won_total": 7,
                                              "duel_won": 6, "duel_lost": 5}),
                      ("Alvo", "Perde Chao", {"minutes": 90, "aerials_won": 4, "aerials_won_total": 5,
                                              "ground_duels_won": 2, "ground_duels_won_total": 7,
                                              "duel_won": 6, "duel_lost": 6}),
                      ("Alvo", "So Total", {"minutes": 90, "duel_won": 2, "duel_lost": 6})])
    found = V.team_vulnerabilities(db, ["Alvo"], 12)["achados"]
    by = {(a["jogador"], a["tipo"]) for a in found}
    assert ("Perde Alto", "aereo") in by and not any(j == "Perde Alto" and t.startswith("duelo") for j, t in by)
    assert ("Perde Chao", "duelo_chao") in by and ("Perde Chao", "aereo") not in by
    tot = next(a for a in found if a["jogador"] == "So Total" and a["tipo"] == "duelo_total")
    assert "chão e alto somados" in tot["titulo"] and "perde muitos duelos no chão" not in tot["titulo"]
    assert "corpo a corpo" not in tot["explorar"]


def test_094_confronto_sem_numero_do_chao_nao_diz_no_chao():
    from src.squad import matchups as MU

    rng = np.random.default_rng(1)
    ref = MU._per90(pd.DataFrame({k: rng.integers(5, 40, 80) for k in
                                  ("drb", "drb_t", "drb_past", "aer", "aer_t", "duel_w", "duel_l", "crs", "cc", "xg", "xa",
                                   "tob", "fouled", "fouls", "int", "disp", "rec", "def", "tkl")}).assign(mins=900))
    att = {"player_name": "Nosso", "mins": 900, "jogos": 10, "duel_pct": 80.0, "drb_p90": 0.1}
    dfd = {"player_name": "Deles", "mins": 900, "jogos": 10, "duel_pct": 10.0, "drb_past_p90": 0.0}
    xi_a, xi_d = [{"papel": "ST", "jogador": "Nosso"}], [{"papel": "CB", "jogador": "Deles"}]
    out = MU.duel_findings(xi_a, xi_d, pd.DataFrame([att]), pd.DataFrame([dfd]), ref, "Nós", "Eles")
    d = [x for x in out if x["dimensao"] == "duelo"]
    assert d and d[0]["titulo"] == "Duelos (chão e alto somados)" and "no chão" not in d[0]["acao"].split("—")[0]
    # com o número do chão, o título é "Duelo no chão"
    ref2 = ref.assign(gd_pct=rng.uniform(30, 70, len(ref)))
    out2 = MU.duel_findings(xi_a, xi_d, pd.DataFrame([dict(att, gd_pct=85.0)]), pd.DataFrame([dict(dfd, gd_pct=20.0)]),
                            ref2, "Nós", "Eles")
    assert any(x["titulo"] == "Duelo no chão" for x in out2)


# ------------------------------------------------------------------ TIL-VULN-095/096 — contra-ataque e chutes de fora
def _shots_db(tmp_path, xg=0.12):
    db = _db(tmp_path)
    for i in range(5):
        mid = FOTMOB + i
        _match(db, mid, "Alvo", f"R{i}", f"2026-10-{i + 1:02d}", lineups=[("Alvo", "Zé", "CB")],
               stats=[("Alvo", "Zé", {"minutes": 90})])
        rows = [(mid, f"R{i}", "A", 30, 110, 40, xg, "AttemptSaved", "FastBreak", 1)] + \
               [(mid, f"R{i}", "B", 40, 90, 40, xg, "Miss", "RegularPlay", 0) for _ in range(3)]
        with db.connect() as c:
            c.executemany("INSERT INTO match_shots (match_id, team_name, player_name, minute, x, y, xg, outcome, situation, "
                          "on_target, own_goal, source) VALUES (?,?,?,?,?,?,?,?,?,?,0,'fotmob')", rows)
    return db


def test_095_contra_ataque_nao_afirma_linha_alta(tmp_path, ref_geral):
    from src.analytics import vulnerabilities as V
    from src.ui.vuln_view import card_html

    db = _shots_db(tmp_path)
    f = next(a for a in V.team_vulnerabilities(db, ["Alvo"], 12)["achados"] if a["tipo"] == "contra_ataque")
    txt = " ".join(str(f.get(k)) for k in ("titulo", "evidencia", "explorar", "leitura", "quando", "risco", "video"))
    assert "linha fica alta" not in txt and "sem cobertura" not in txt and "linha adiantada" not in txt
    assert "xG 0.60" in f["evidencia"] and "no alvo" in f["evidencia"] and "gols" in f["evidencia"]
    assert "quantos defensores" in f["video"]
    assert "a linha fica alta" not in card_html(1, f)


def test_096_chute_de_fora_nao_culpa_o_volante(tmp_path, ref_geral):
    from src.analytics import vulnerabilities as V

    db = _shots_db(tmp_path)
    f = next(a for a in V.team_vulnerabilities(db, ["Alvo"], 12)["achados"] if a["tipo"] == "chute_fora")
    assert "volante deles não encurta" not in f["explorar"] and "não encurta" not in (f["leitura"] or "")
    assert "por chute" in f["evidencia"] and "no alvo" in f["evidencia"] and "gols" in f["evidencia"]
    assert "OPÇÃO" in f["explorar"]


def test_095_sem_xg_na_fonte_e_nao_medido_nunca_zero(tmp_path, ref_geral):
    from src.analytics import vulnerabilities as V

    db = _shots_db(tmp_path, xg=None)
    f = next(a for a in V.team_vulnerabilities(db, ["Alvo"], 12)["achados"] if a["tipo"] == "contra_ataque")
    assert "xG não medido" in f["evidencia"] and "xG 0.00" not in f["evidencia"]


# ------------------------------------------------------------------ TIL-DATA-097 — mediana, não média
def test_097_referencia_e_mediana_sem_o_proprio_time(tmp_path):
    from src.analytics import team_report as TR

    db = _db(tmp_path)
    others = [f"O{k}" for k in range(8)]
    xg_of = {t: v for t, v in zip(others, [0.5, 0.6, 0.6, 0.7, 0.7, 0.8, 0.9, 4.0])}   # assimétrica: média ≠ mediana
    mid = FOTMOB

    def ts(team, xg):
        return [{"team_name": team, "stat_key": k, "value": v} for k, v in
                (("xg", xg), ("shots_total", 10), ("possession_pct", 50), ("corners", 4), ("fouls", 12), ("big_chances", 1))]
    for rnd in range(3):
        for k in range(0, 8, 2):
            a, b = others[k], others[(k + 1 + 2 * rnd) % 8]
            _match(db, mid, a, b, f"2026-09-{rnd * 4 + k // 2 + 1:02d}", team_stats=ts(a, xg_of[a]) + ts(b, xg_of[b]))
            mid += 1
    for i in range(6):
        _match(db, mid, "Alvo", others[i], f"2026-10-{i + 1:02d}", team_stats=ts("Alvo", 3.0) + ts(others[i], 1.0))
        mid += 1
    r = TR.strengths_weaknesses(db, ["Alvo"], 20, top=20)
    item = next(x for x in r["fortes"] if x["titulo"] == "Criação de chances")
    assert item["n_times"] == 8 and item["de"] == 9                   # o Alvo não está na própria referência
    med = float(np.median([np.mean([xg_of[t]] * 3 + [1.0] * (1 if others.index(t) < 6 else 0)) for t in others]))
    assert item["mediana"] == pytest.approx(med, abs=0.01)
    assert "mediana dos outros 8 times" in item["texto"] and "(média" not in item["texto"]
    assert r["referencia"]["n_times"] == 8 and r["referencia"]["data_inicio"] and r["recorte"]["data_inicio"]
    from src.ui.team_report_view import reference_note

    assert "mediana" in reference_note(r) and "8 outros times" in reference_note(r)


# ------------------------------------------------------------------ TIL-MODEL-098 — composição ≠ fragilidade
def _goal_db(tmp_path, fast_shots_per_game):
    db = _db(tmp_path)
    with db.connect() as c:                                              # base: 140 gols, 25% de contra-ataque
        rows = []
        for g in range(70):
            mid = FOTMOB + 5000 + g
            for t in ("X", "Y"):
                rows.append((mid, t, "Goal", "FastBreak" if (g + (t == "Y")) % 4 == 0 else "RegularPlay", 0.3))
                rows += [(mid, t, "Miss", "FastBreak", 0.1)] + [(mid, t, "Miss", "RegularPlay", 0.1)] * 9
        c.executemany("INSERT INTO match_shots (match_id, team_name, outcome, situation, xg, own_goal, source) "
                      "VALUES (?,?,?,?,?,0,'fotmob')", rows)
    for i in range(8):
        mid = FOTMOB + i
        _match(db, mid, "Alvo", f"R{i}", f"2026-10-{i + 1:02d}")
        rows = [(mid, f"R{i}", "Goal", "FastBreak", 0.4)]                # 8 gols sofridos, todos em contra-ataque
        rows += [(mid, f"R{i}", "Miss", "FastBreak", 0.1)] * fast_shots_per_game
        rows += [(mid, f"R{i}", "Miss", "RegularPlay", 0.1)] * 8
        with db.connect() as c:
            c.executemany("INSERT INTO match_shots (match_id, team_name, outcome, situation, xg, own_goal, source) "
                          "VALUES (?,?,?,?,?,0,'fotmob')", rows)
    return db


def test_098_composicao_dos_gols_sem_mais_chances_e_so_indicio(tmp_path, monkeypatch):
    from src.squad import matchups as MU

    MU._GOAL_BASE.clear()
    db = _goal_db(tmp_path, fast_shots_per_game=0)                       # 1 chute de contra-ataque por jogo (normal ~1,1)
    monkeypatch.chdir(tmp_path)                       # o cache em disco da base de gols vai para a pasta temporária
    out = MU.shot_findings(db, ["Nós"], ["Alvo"], "Nós", "Alvo")["forcar"]
    f = next(x for x in out if x["dimensao"] == "gols_sofridos_FastBreak")
    assert f["nivel"] == "indicio" and f["composicao"] and f["acao"].startswith("OBSERVAR")
    assert "composição" in f["titulo"].lower() and "chutes por jogo" in f["evidencia"]


def test_098_com_mais_chances_e_xg_cedidos_vira_claro(tmp_path, monkeypatch):
    from src.squad import matchups as MU

    MU._GOAL_BASE.clear()
    db = _goal_db(tmp_path, fast_shots_per_game=3)                       # 4 por jogo × normal ~1,1
    monkeypatch.chdir(tmp_path)
    f = next(x for x in MU.shot_findings(db, ["Nós"], ["Alvo"], "Nós", "Alvo")["forcar"]
             if x["dimensao"] == "gols_sofridos_FastBreak")
    assert f["nivel"] == "claro" and not f["composicao"] and f["acao"].startswith("FORÇAR")
    assert "xG" in f["evidencia"]


def test_098_composicao_nao_vira_ordem_no_plano():
    from src.squad.game_plan import plan_text

    mu = {"forcar": [{"titulo": "Gols sofridos: composição (jogo aéreo na área)", "atacante": "", "nivel": "indicio",
                      "acao": "OBSERVAR: muitos gols de cabeça", "composicao": True},
                     {"titulo": "Drible no 1×1", "atacante": "Raphinha", "defensor": "Hartman", "papel_atacante": "LW",
                      "dimensao": "drible", "acao": "FORÇAR: 1 contra 1", "nivel": "claro"}]}
    txt = plan_text("Barcelona", "Espanyol", mu, foot_of=lambda n: None)
    assert "OBSERVAR" not in txt and "muitos gols de cabeça" not in txt


# ------------------------------------------------------------------ TIL-PLAN-099 — hipóteses testáveis
def test_099_cada_sinal_tem_leitura_condicao_risco_video(tmp_path, ref_geral):
    from src.analytics import vulnerabilities as V
    from src.ui.vuln_view import card_html

    db = _shots_db(tmp_path)
    found = V.team_vulnerabilities(db, ["Alvo"], 12)["achados"]
    assert found
    for f in found:
        assert f["leitura"] and f["quando"] and f["risco"] and f["video"] and f["explorar"], f["tipo"]
        h = card_html(1, f)
        for k in ("Leitura:", "Ideia para o jogo (a testar):", "Quando usar:", "Risco:", "Vale conferir no vídeo:"):
            assert k in h


def test_099_recomendacao_some_sem_o_alvo_no_xi():
    from src.analytics.vulnerabilities import filter_by_lineup

    found = [{"jogador": "Hartman", "titulo": "Hartman é muito driblado", "plano_combinado": "2×1", "depende_de":
              ["Ponta Deles", "Hartman"]},
             {"jogador": "Ponta Deles", "titulo": "Ponta Deles quase não defende"},
             {"jogador": None, "titulo": "Cede finalizações em contra-ataque"}]
    keep, removed = filter_by_lineup(found, lineup=["Hartman", "Outro"], out=[])
    assert [f["titulo"] for f in removed] == ["Ponta Deles quase não defende"]
    assert keep[0]["plano_combinado"] is None and keep[1]["jogador"] is None       # o 2×1 caiu; o do time fica


def test_099_plano_diz_condicao_risco_e_video():
    from src.squad.game_plan import plan_text

    mu = {"forcar": [{"titulo": "Drible no 1×1", "atacante": "Raphinha", "defensor": "Hartman", "papel_atacante": "LW",
                      "dimensao": "drible", "acao": "FORÇAR: 1 contra 1", "nivel": "claro"}]}
    txt = plan_text("Barcelona", "Espanyol", mu, foot_of=lambda n: None)
    assert "**Condição:**" in txt and "Hartman" in txt.split("Condição")[1] and "**Risco:**" in txt
    assert "Conferir no vídeo" in txt and "hipóteses" in txt


# ------------------------------------------------------------------ TIL-VULN-090 — prioridade do sinal
def test_090_prioridade_nao_e_gravidade_e_confianca_separada():
    from src.ui.vuln_view import PRIORITY_NOTE, card_html

    f = {"titulo": "Hartman perde o jogo aéreo", "tipo": "aereo", "prioridade": 91, "gravidade": 91,
         "evidencia": "ganhou 24% dos duelos aéreos (4 de 17) — amostra limitada", "confianca": "baixa",
         "base": "medido nos 8 jogos dele (623 min) · 17 disputas pelo alto", "explorar": "testar a zona"}
    h = card_html(1, f)
    assert "prioridade do sinal 91" in h and "gravidade" not in h and "confiança baixa" in h
    assert "probabilidade" in PRIORITY_NOTE and "não é" in PRIORITY_NOTE.lower()


def test_090_ordem_pela_prioridade_entre_categorias():
    from src.analytics.vulnerabilities import by_player

    found = [{"titulo": "Cede finalizações em contra-ataque", "jogador": None, "prioridade": 60},
             {"titulo": "A é muito driblado", "jogador": "A", "pid": "fm:1", "prioridade": 92},
             {"titulo": "Cede muitos cruzamentos", "jogador": None, "prioridade": 75}]
    assert [c["prioridade"] for c in by_player(found)] == [92, 75, 60]


# ------------------------------------------------------------------ TIL-VULN-089 — uma ficha por jogador
def test_089_uma_ficha_por_jogador_sem_somar_prioridade():
    from src.analytics.vulnerabilities import by_player, personalize
    from src.ui.vuln_view import cards_html

    found = [{"titulo": "Hartman é muito driblado", "jogador": "Hartman", "pid": "fm:7", "papel": "CB", "tipo": "driblado",
              "prioridade": 92, "gravidade": 92, "explorar": "1×1", "evidencia": "1,34 driblado por 90", "base": "b1",
              "confianca": "média"},
             {"titulo": "Hartman perde o jogo aéreo", "jogador": "Hartman", "pid": "fm:7", "papel": "CB", "tipo": "aereo",
              "prioridade": 91, "gravidade": 91, "explorar": "bola alta", "evidencia": "4 de 17", "base": "b2",
              "confianca": "baixa"},
             {"titulo": "Hartman perde muitos duelos (chão e alto somados)", "jogador": "Hartman", "pid": "fm:7",
              "papel": "CB", "tipo": "duelo_total", "prioridade": 70, "gravidade": 70, "explorar": "disputas",
              "evidencia": "37% de 49", "base": "b3", "confianca": "alta"}]
    found = personalize(found)
    assert [f["prioridade"] for f in found] == [92, 91, 70]                 # antes: +6 por combinação
    assert not any("Ele também" in f["explorar"] for f in found)
    cards = by_player(found)
    assert len(cards) == 1 and cards[0]["prioridade"] == 92 and len(cards[0]["evidencias"]) == 3
    assert cards[0]["titulo"] == "Hartman (zagueiro)" and "contam como um alvo" in cards[0]["convergencia"]
    h = cards_html(cards)
    assert h.count("Ideia para o jogo") == 1 and h.count("Hartman (zagueiro)") == 1
    for base in ("b1", "b2", "b3"):
        assert base in h                                                   # amostra de CADA evidência
    assert "confiança baixa" in h and "confiança alta" in h


def test_089_homonimos_nao_viram_a_mesma_ficha():
    from src.analytics.vulnerabilities import by_player

    found = [{"titulo": "Gabriel é muito driblado", "jogador": "Gabriel", "pid": "fm:1", "prioridade": 80},
             {"titulo": "Gabriel desarma pouco", "jogador": "Gabriel", "pid": "fm:2", "prioridade": 70}]
    assert len(by_player(found)) == 2


# ------------------------------------------------------------------ TIL-UX-088 — campo compacto + grade
class _FakeCol:
    def __init__(self, log, name):
        self.log, self.name = log, name

    def __enter__(self):
        self.log.append(("entra", self.name))
        return self

    def __exit__(self, *a):
        self.log.append(("sai", self.name))


class _FakeSt:
    def __init__(self):
        self.log, self.n = [], 0

    def columns(self, spec):
        k = spec if isinstance(spec, int) else len(spec)
        self.n += 1
        return [_FakeCol(self.log, f"c{self.n}.{i}") for i in range(k)]

    def markdown(self, txt, unsafe_allow_html=False):
        self.log.append(("md", txt))

    def caption(self, txt):
        self.log.append(("cap", txt))

    def info(self, txt):
        self.log.append(("info", txt))

    def container(self, border=False):
        return _FakeCol(self.log, "box")


@pytest.mark.parametrize("n", [1, 3, 6, 8])
def test_088_cartoes_fora_da_coluna_do_campo(n):
    from src.ui import matchday_view as MV

    cards = [{"titulo": f"Confronto {i}", "nivel": "claro", "atacante": f"A{i}", "defensor": f"D{i}",
              "evidencia": "texto longo " * 30, "acao": "FORÇAR: x", "base": "b"} for i in range(n)]
    fake = _FakeSt()
    MV.render_win_block(fake, "Barcelona", "Espanyol", [], [], "4-3-3", "4-4-2", {}, {"forcar": cards, "estilo": []},
                        plan_md="plano", buttons=None)
    stack, where = [], []
    for kind, val in fake.log:
        if kind == "entra":
            stack.append(val)
        elif kind == "sai":
            stack.pop()
        elif kind == "md" and "ESCANCARADO" not in val and "CONFRONTO" in val.upper() and "border-left" in val:
            where.append(stack[0] if stack else "topo")
    assert len(where) == min(n, 6)
    assert all(not w.startswith("c1.") for w in where)                  # nenhum cartão ao lado do campo
    rows = MV.grid_rows(min(n, 6), MV.per_row_for(min(n, 6)))
    assert sum(len(r) for r in rows) == min(n, 6) and all(len(r) <= 3 for r in rows)


def test_088_grade_html_responsiva():
    from src.ui.vuln_view import cards_html, grid_html

    h = cards_html([{"titulo": f"T{i}", "prioridade": 50, "evidencia": "e", "base": "b", "explorar": "x"} for i in range(8)])
    assert "display:grid" in h and "minmax(min(100%," in h and h.count("prioridade do sinal") == 8
    assert grid_html([]).startswith('<div style="display:grid')
