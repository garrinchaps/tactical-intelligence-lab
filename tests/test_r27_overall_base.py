import numpy as np
import pandas as pd

from src.scout import overall as O
from src.scout import potential as POT
from src.scout.evaluation import prior_level


def test_nivel_das_ligas_com_endereco_e_arabia():
    assert prior_level("premier-league") == 1.0
    assert prior_level("super-lig") == prior_level("Süper Lig")
    assert prior_level("Arábia Saudita — Saudi Pro League") < prior_level("campeonato-brasileiro-serie-a")
    assert prior_level("Emirados — Pro League") < prior_level("Jupiler Pro League")


def _universe():
    rng = np.random.default_rng(1)
    n = 4000
    u = pd.DataFrame(dict(nome=[f"p{i}" for i in range(n)],
                          papel=rng.choice(["ST", "RW", "CM", "CB", "LB", "GK"], n), idade=rng.integers(18, 35, n),
                          _lvl=rng.choice([.4, .6, .8, 1.0], n), valor_mercado_eur=np.exp(rng.normal(14.5, 1.3, n)),
                          rating_12m=6.6 + rng.normal(0, .35, n), minutos_12m=rng.integers(300, 4000, n),
                          _perf_raw=50 + rng.normal(0, 15, n), _conf=.8, qualidade=60))
    stars = pd.DataFrame([
        dict(nome="Craque", papel="ST", idade=26, _lvl=1.0, valor_mercado_eur=180e6, rating_12m=7.6, minutos_12m=4000,
             _perf_raw=80, _conf=.8, qualidade=60),
        dict(nome="Veterano Arabia", papel="ST", idade=31, _lvl=.6, clube_liga="Arábia Saudita — Saudi Pro League",
             valor_mercado_eur=25e6, rating_12m=7.7, minutos_12m=3400, _perf_raw=78, _conf=.8, qualidade=60)])
    return pd.concat([u, stars], ignore_index=True)


def test_valor_de_mercado_separa_o_topo():
    out = O.finalize_overall(_universe(), calibrate_now=False, weights=O.DEFAULT_WEIGHTS)
    q = out.set_index("nome")["qualidade"]
    assert q["Craque"] > q["Veterano Arabia"]
    assert q["Craque"] >= 88


def test_selecao_de_base_da_piso_de_potencial_e_qualidade_estimada():
    u = pd.DataFrame([dict(nome="Garoto", papel="CM", idade=17, qualidade=np.nan, minutos_12m=0,
                           selecao_base_jogos=6, selecao_base_comp="Copa do Mundo Sub-17", selecao="Brazil U17",
                           selecao_base_pct=85.0)])
    q = O.youth_quality(u)
    assert 52 <= float(q["qualidade"].iloc[0]) <= 70
    f = POT.youth_floor(u)
    assert float(f.iloc[0]) >= 80          # titular frequente do Brasil Sub-17 e dos melhores na nota
    u2 = u.assign(selecao="Malta U17", selecao_base_jogos=1, selecao_base_pct=np.nan)
    assert float(POT.youth_floor(u2).iloc[0]) < 70   # 1 jogo por seleção pequena: piso baixo (sem faixa fixa)


def test_desenho_estimado_pela_escalacao_sem_lances(tmp_path):
    from src.analytics.tactical_identity import lineup_phases
    from src.data_hub.db import DataHubDB

    db = DataHubDB(tmp_path / "t.db")
    pos = ["GK", "LB", "CB", "CB", "RB", "DM", "DM", "LW", "AM", "RW", "ST"]
    with db.connect() as c:
        cols = [r[1] for r in c.execute("PRAGMA table_info(matches)").fetchall()]
        req = {r[1]: r for r in c.execute("PRAGMA table_info(matches)").fetchall() if r[3] and r[4] is None and not r[5]}
        row = {"match_id": 1, "match_date": "2026-11-20", "home_team_name": "Time A", "away_team_name": "Time B",
               "competition_name": "Liga X"}
        for k in req:
            row.setdefault(k, "x")
        c.execute(f"INSERT INTO matches ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})", list(row.values()))
        for i, p in enumerate(pos):
            c.execute("INSERT INTO match_lineups (match_id, team_name, player_name, position, is_starter, formation) "
                      "VALUES (1, 'Time A', ?, ?, 1, '4-2-3-1')", (f"J{i}", p))
    ph = lineup_phases(db, ["Time A"], {"perfil": {"posse_pct": 58, "cruzamentos": 20, "ppda_aprox": 8},
                                         "referencia": {"posse_pct": 50, "cruzamentos": 15, "ppda_aprox": 11}})
    assert ph and len(ph["com_bola"]["posicoes"]) == 11 and ph["estimado"]
    # com a bola o lateral fica mais alto do que sem a bola
    lb = next(n for n, (x, y) in ph["com_bola"]["posicoes"].items() if n == "J1")
    assert ph["com_bola"]["posicoes"][lb][0] > ph["sem_bola"]["posicoes"][lb][0]


def test_entrosamento_prefere_dupla_que_vence_junta():
    import numpy as np

    from src.squad.matchday import chemistry_refine

    rows = []
    for g in range(15):                       # A+B começam juntos e vencem; C joga com A nos outros e perde
        win = g < 12
        partner = "B" if win else "C"
        for pl in ("A", partner, "X"):
            rows.append(dict(match_id=g, data=f"2026-10-{g + 1:02d}", home_team_name="T", away_team_name="R",
                             team_name="T", home_score=2 if win else 0, away_score=0 if win else 2, jogador=pl, titular=1))
    lu = pd.DataFrame(rows)
    slots = [("CB", 24, 30), ("CB", 24, 50)]
    names = ["A", "C", "B"]
    val = np.array([7.0, 7.4, 7.0])
    score = np.array([[7.0, 7.4, 7.0], [7.0, 7.4, 7.0]])
    best, notes = chemistry_refine({0: 0, 1: 1}, score, val, slots, names, lu)
    assert {names[j] for j in best.values()} == {"A", "B"}
    assert any("entrosamento" in t for t in notes.values())


def test_liga_de_outro_pais_sai_dos_jogos_do_time(tmp_path):
    from src.data_hub.db import DataHubDB
    from src.data_hub.gender import foreign_competitions

    db = DataHubDB(tmp_path / "t.db")
    with db.connect() as c:
        req = [r[1] for r in c.execute("PRAGMA table_info(matches)").fetchall() if r[3] and r[4] is None and not r[5]]
        for i in range(15):
            comp = "Brasileirão Série A" if i < 12 else "Liga MX"
            row = {"match_id": 100 + i, "match_date": f"2026-10-{i + 1:02d}", "home_team_name": "Santos Teste",
                   "away_team_name": f"Rival {i}", "competition_name": comp}
            for k in req:
                row.setdefault(k, "x")
            c.execute(f"INSERT INTO matches ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})", list(row.values()))
    assert foreign_competitions(["Santos Teste"], db=db) == ["Liga MX"]


def test_nome_unico_de_liga():
    from src.scout.evaluation import canonical_league

    assert canonical_league("campeonato-brasileiro-serie-a") == canonical_league("Brasileirão Série A")


def test_treino_rotula_fatos_do_jogador_citado(tmp_path):
    import json

    from src.intelligence.lab_ai.selector import N_FEATURES
    from src.intelligence.lab_ai.trainer import build_dataset

    feats = [0.1] * N_FEATURES
    row = {"interaction_id": "x1", "question": "como jogou o Igor Gomes?",
           "facts": [{"key": "passes", "player": "Igor Gomes", "features": feats},
                     {"key": "passes", "player": "Bernard", "features": feats},
                     {"key": "posse", "player": None, "features": feats}]}
    shown = tmp_path / "shown.jsonl"
    shown.write_text(json.dumps(row) + "\n", encoding="utf-8")
    X, y, w, g, src = build_dataset(shown, tmp_path / "fb.jsonl")
    assert len(y) == 2 and sorted(y.tolist()) == [0.0, 1.0]


def test_so_o_primeiro_potencial_chega_a_95():
    from src.scout.overall import top_potential_ladder

    out = top_potential_ladder(pd.Series([103, 99, 98, 97, 96, 85]))
    assert (out == 95).sum() == 1 and out.iloc[-1] == 85


def test_sugestoes_por_perfil_respeitam_titular_e_verba():
    from src.ui.pages.scout import _profile_groups

    roster = pd.DataFrame({"papel": ["AM"], "qualidade": [79]})
    ranked = pd.DataFrame({
        "nome": ["Jovem", "Investe", "Pronto", "Fraco"], "papel_alvo": ["AM"] * 4,
        "idade": [19, 24, 28, 26], "qualidade": [70, 77, 82, 65], "potencial": [86, 84, 83, 66],
        "valor_mercado_eur": [3e6, 12e6, 22e6, .3e6], "score_scout": [70, 70, 70, 90]})
    g = {t: set(df["nome"]) for t, _, df in _profile_groups(ranked, roster, 20e6)}
    assert "Jovem" in g["🌱 Jovens promessas"] and "Investe" in g["📈 Para investir"]
    assert "Pronto" in g["⭐ Para chegar e jogar"]
    assert all("Fraco" not in v for v in g.values())


def test_gk_attribute_engine_affects_only_goalkeeper_performance_percentile():
    comps = pd.DataFrame({
        "_fam": ["GK"] * 10 + ["FB"] * 2,
        "P": [50.0] * 12,
    })
    engine = pd.DataFrame({
        "ovr2_bruto": list(np.linspace(40, 90, 10)) + [20.0, 80.0],
    })
    out = O._blend_goalkeeper_attribute_performance(comps, engine)

    assert out.loc[9, "P"] > out.loc[0, "P"]
    assert out.loc[10, "P"] == 50.0
    assert out.loc[11, "P"] == 50.0


def test_gk_overall_weights_do_not_let_distribution_dominate():
    from src.scout import rating_engine as RE

    weights = RE.POS_WEIGHTS["GK"]
    assert weights == {"GKS": .72, "GKD": .10, "GKE": .18}
    assert weights["GKS"] > weights["GKD"]


def test_veteran_regular_goalkeeper_market_reputation_is_heavily_discounted():
    comps = pd.DataFrame({
        "_fam": ["GK", "GK", "FB", "FB"],
        "_age": [46, 46, 30, 30],
        "_avail": [1.0, 1.0, 1.0, 1.0],
        "_m": [1.0, 1.0, 1.0, 1.0],
        "R": [10.0, 90.0, 10.0, 90.0],
        "_zR": [-2.0, 2.0, -2.0, 2.0],
        "P": [75.0] * 4,
        "T": [75.0] * 4,
        "L": [70.0] * 4,
        "_elig": [True] * 4,
    })
    z = O.zscore(comps, {"wR": .5, "wP": .2, "wT": .2, "wL": .1})
    # A low market valuation must move a high-minute 46-year-old goalkeeper less than an outfield player.
    assert abs(float(z.iloc[1] - z.iloc[0])) < abs(float(z.iloc[3] - z.iloc[2]))


def test_snapshot_loader_recalculates_old_cached_model_once(monkeypatch, tmp_path):
    from src.scout import snapshot as S

    current = tmp_path / "scout_universe_v22.pkl"
    previous = tmp_path / "scout_universe_v21.pkl"
    previous.touch()
    migrated = {"universe": pd.DataFrame({"nome": ["Otávio"]})}
    calls = []

    monkeypatch.setattr(S, "SNAP_PATH", current)
    monkeypatch.setattr(S, "OLD_SNAPS", [previous])
    monkeypatch.setattr(S, "_upgrade_old", lambda: calls.append("upgrade") or migrated)

    assert S.load() is migrated
    assert calls == ["upgrade"]


def test_overall_migration_can_recalculate_quality_without_changing_potential(monkeypatch):
    from src.scout import overall as O
    from src.scout import rating_engine as RE

    index = pd.RangeIndex(1)
    u = pd.DataFrame({
        "nome": ["Otávio"], "papel": ["GK"], "idade": [20],
        "qualidade": [64.0], "qualidade_base": [64.0], "potencial": [86.0],
        "minutos_12m": [3465], "minutos_temporada_anterior": [0],
        "fonte_qualidade": ["histórico"],
    }, index=index)
    comps = pd.DataFrame({
        "_fam": ["GK"], "_avail": [0.9], "R": [50.0], "P": [72.0],
        "T": [70.0], "L": [60.0], "_rep_val": [50.0], "_perf_adj": [72.0],
        "_rank_nota": [70.0], "_ext": [np.nan], "_rating_adj": [6.9], "_elig": [True], "_m": [1.0],
    }, index=index)

    monkeypatch.setattr(O, "components", lambda *_args, **_kwargs: comps.copy())
    monkeypatch.setattr(RE, "compute", lambda _players: pd.DataFrame(index=index))
    monkeypatch.setattr(O, "zscore", lambda _comps, _weights: pd.Series([0.5], index=index))
    monkeypatch.setattr(O, "standardize", lambda _z, _comps, _stats=None: (pd.Series([70.0], index=index), None))
    monkeypatch.setattr(O, "apply_correction", lambda scores, *_args: scores)
    monkeypatch.setattr(O, "ladder", lambda _scores, *_args: pd.Series([72.0], index=index))
    monkeypatch.setattr(O, "minutes_cap", lambda _players: pd.Series([100.0], index=index))
    monkeypatch.setattr(O, "brazil_bump", lambda _players, scores: scores)
    monkeypatch.setattr(O, "youth_quality", lambda players: players)
    monkeypatch.setattr(O, "_recompute_potential", lambda _players: (_ for _ in ()).throw(AssertionError("potential recalculated")))

    result = O.finalize_overall(
        u, calibrate_now=False, weights=O.DEFAULT_WEIGHTS, recompute_potential=False
    )

    assert result.loc[0, "qualidade"] == 72.0
    assert result.loc[0, "potencial"] == 86.0


def test_snapshot_migration_preserves_existing_potential_fields():
    from src.scout.snapshot import _preserve_existing_potential

    old = pd.DataFrame({
        "potencial": [86.0], "potencial_teto": [90.0],
        "potencial_revenda": [75.0], "precocidade": [82.0],
    })
    recalculated = pd.DataFrame({
        "potencial": [78.0], "potencial_teto": [83.0],
        "potencial_revenda": [61.0], "precocidade": [55.0],
        "qualidade": [72.0],
    })

    out = _preserve_existing_potential(old, recalculated)

    assert out.loc[0, "qualidade"] == 72.0
    assert out.loc[0, "potencial"] == 86.0
    assert out.loc[0, "potencial_teto"] == 90.0
    assert out.loc[0, "potencial_revenda"] == 75.0
    assert out.loc[0, "precocidade"] == 82.0
