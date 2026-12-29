"""Rodada 34 — a cobertura de cada número é da PARTIDA, não da fonte inteira.

Sondagem 51716064241 (base real, 1.549.232 atuações): a regra "a fonte publica a métrica se ela aparece em 20% das linhas"
* dava zero falso: 70% dos jogos da ESPN só têm a súmula, mas contavam como 0 passes, 0 desarmes, 0 xG;
* jogava fora o que existe: defesas e gols evitados (só goleiro tem: 6% e 3% das linhas), passes que quebram linhas (12%) e
  erros que viram gol (0,9%) nunca entravam — nenhum goleiro tinha nota.
Regra agora: se a fonte escreveu a métrica para alguém naquele jogo (linha e goleiro separados), ausente é zero; senão o jogo não
conta para ela."""

import numpy as np
import pandas as pd
import pytest

from src.scout import evaluation as EV

LINE = ["CB", "CB", "LB", "RB", "DM", "CM", "AM", "LW", "RW", "ST"]
FULL = {"goals": .1, "assists": .1, "xg": .1, "xa": .1, "shots": 1.0, "sot": .5, "chances": 1.0, "pass": 30.0, "pass_t": 40.0, "tkl": 2.0,
        "int": 1.0, "rec": 5.0, "clr": 2.0, "blk": .5, "aer": 1.0, "aer_t": 2.0, "duel_w": 4.0, "duel_l": 4.0, "crs": .5, "ft3": 4.0,
        "drb": 1.0, "drb_t": 2.0, "tob": 1.0, "drb_past": .5, "disp": .5, "fouled": 1.0, "lb": 2.0}
SUMMARY = ("goals", "assists", "shots", "sot")


def season(teams=6, rounds=10, seed=1, comp="Liga X", src="fotmob", only=None, extra=(), keeper=("saves", "prevented"), first=0):
    """Todos contra todos: 10 de linha + goleiro por time. `only`: {rodada: métricas publicadas}; `extra`: métricas além de FULL."""
    rng = np.random.default_rng(seed)
    rows = []
    for r in range(rounds):
        order = [(i + r) % teams for i in range(teams)]
        for k in range(teams // 2):
            pair = (order[k], order[-1 - k])
            pub = sorted(set((only or {}).get(r, tuple(FULL) + tuple(extra))))        # ordem fixa: a de um `set` muda a cada processo, e com ela o sorteio
            for t, o in (pair, pair[::-1]):
                for j in range(11):
                    gk = j == 10
                    x = {m: np.nan for m in EV.METRICS}
                    if gk:
                        x.update({"pass": float(rng.integers(15, 30)), "pass_t": 32.0} if "pass" in pub else {})
                        x.update({"saves": float(rng.integers(0, 7))} if "saves" in keeper else {})
                        x.update({"prevented": float(rng.normal(0, .5))} if "prevented" in keeper else {})
                    else:
                        x.update({m: float(rng.poisson(FULL.get(m, 1.0))) for m in pub})
                    rows.append({"match_id": first + r * 100 + k, "team_name": f"{comp} T{t}", "player_name": f"{comp} T{t} J{j}",
                                 "core": f"{comp} t{t} j{j}".lower(), "comp": comp, "season": "2026", "src": src, "minutes": 90.0,
                                 "rating": 7.0, "starter": 1.0, "team_poss": 50.0, "day": f"2026-{1 + r // 28:02d}-{1 + r % 28:02d}",
                                 "opponent": f"{comp} T{o}", "home": t == pair[0], "role": "GK" if gk else LINE[j], "result": "E", **x})
    return pd.DataFrame(rows)


def one(out, player):
    return out.set_index("player_name").loc[player]


def test_goleiro_tem_nota_quando_a_fonte_mede_gols_evitados():
    out = EV.evaluate(EV.aggregate(season(teams=10, rounds=9), {}))
    gk = out[out["family"] == "GK"]
    assert len(gk) == 10 and gk["desempenho_90"].notna().all() and (gk["saves_min_cob"] == 810).all()
    line = out[out["family"] != "GK"]
    assert line[["saves_p90", "prevented_p90"]].isna().all().all()            # número de goleiro não vira zero na linha
    assert gk["goals_p90"].isna().all()                                       # a fonte não escreve gols para goleiro: lacuna


def test_goleiro_sem_gols_evitados_medidos_continua_sem_nota():
    """Só defesas e passe dizem mais do time que do goleiro: sem o xG no alvo, lacuna em vez de nota."""
    out = EV.evaluate(EV.aggregate(season(teams=10, rounds=9, keeper=("saves",)), {}))
    gk = out[out["family"] == "GK"]
    assert gk["saves_p90"].notna().all() and gk["desempenho_90"].isna().all()
    assert out.loc[out["family"] != "GK", "desempenho_90"].notna().any()


def test_jogo_so_com_sumula_nao_vira_zero_passes():
    full = tuple(FULL)
    g = season(rounds=10, src="espn", only={r: SUMMARY for r in range(5, 10)} | {r: full for r in range(5)}, keeper=("saves",))
    only_full = EV.aggregate(g[g["match_id"] < 500], {})
    out = EV.aggregate(g, {})
    a, b = one(out, "Liga X T0 J5"), one(only_full, "Liga X T0 J5")
    assert a["minutes"] == 900 and a["pass_min_cob"] == a["tkl_min_cob"] == 450 and a["goals_min_cob"] == 900
    for m in ("pass_p90", "tkl_p90", "xg_p90", "chances_p90", "def_adj"):
        assert a[m] == pytest.approx(b[m]), m


def test_metrica_que_so_algumas_ligas_tem_vale_la_e_e_lacuna_no_resto():
    g = pd.concat([season(comp="Liga A", extra=("lbp",), seed=1), *[season(comp=f"Liga {c}", seed=2 + i, first=10_000 * (i + 1))
                                                                  for i, c in enumerate("BCDEFGH")]], ignore_index=True)
    assert g["lbp"].notna().mean() < .2                                       # abaixo do corte antigo
    out = EV.aggregate(g, {})
    line = out[out["family"] != "GK"]
    assert line.loc[line["comp"] == "Liga A", "lbp_p90"].notna().all() and line.loc[line["comp"] != "Liga A", "lbp_p90"].isna().all()


def test_erro_raro_ausente_e_zero_so_onde_a_fonte_publica_erros():
    a, b = season(comp="Liga A", seed=1), season(comp="Liga B", seed=2, first=10_000)
    i = a.index[a["player_name"] == "Liga A T0 J0"][0]
    a.loc[i, "err"] = 1.0                                                     # um erro na liga inteira
    out = EV.aggregate(pd.concat([a, b], ignore_index=True), {})
    assert one(out, "Liga A T0 J0")["err_p90"] == pytest.approx(.1) and one(out, "Liga A T1 J0")["err_p90"] == 0
    assert out.loc[out["comp"] == "Liga B", "err_p90"].isna().all()


def test_quem_nunca_cruzou_tem_zero_e_nao_lacuna():
    g = season()
    g.loc[g["player_name"] == "Liga X T0 J3", "crs"] = np.nan                 # a FotMob omite o zero
    p = one(EV.aggregate(g, {}), "Liga X T0 J3")
    assert p["crs_p90"] == 0 and p["crs_min_cob"] == 900


def test_recuperacao_nao_publicada_tira_o_jogo_da_conta_defensiva():
    """Desarme + interceptação sem as recuperações (a maior parte da soma) pareceria um jogador que defende pouco."""
    some = tuple(m for m in FULL if m != "rec")
    g = season(rounds=10, only={r: some for r in range(5, 10)} | {r: tuple(FULL) for r in range(5)})
    a, b = one(EV.aggregate(g, {}), "Liga X T1 J4"), one(EV.aggregate(g[g["match_id"] < 500], {}), "Liga X T1 J4")
    assert a["def_adj"] == pytest.approx(b["def_adj"])


def test_um_jogo_detalhado_em_vinte_nao_faz_a_nota():
    """O total aparece com os minutos em que foi medido; a taxa (e a nota) só com metade dos minutos do jogador medidos."""
    g = season(rounds=20, only={r: SUMMARY for r in range(1, 20)} | {0: tuple(FULL)})
    out = EV.evaluate(EV.aggregate(g, {}))
    p = one(out, "Liga X T0 J4")
    assert p["tkl_min_cob"] == 90 and pd.notna(p["tkl_tot"]) and pd.isna(p["desempenho_90"])
    assert p[["tkl_p90", "pass_pct", "duel_pct", "def_adj"]].isna().all() and pd.notna(p["goals_p90"])
    half = season(rounds=20, only={r: SUMMARY for r in range(10, 20)} | {r: tuple(FULL) for r in range(10)})
    assert EV.evaluate(EV.aggregate(half, {})).query("family == 'DM'")["metricas_usadas"].min() >= 6


def test_a_cobertura_de_um_jogo_nao_depende_dos_outros():
    g = season(rounds=8, only={r: SUMMARY for r in range(4, 8)} | {r: tuple(FULL) for r in range(4)})
    cols = [m for m in EV.METRICS if m not in EV.RARE]
    part = g[g["match_id"] < 300]
    pd.testing.assert_frame_equal(EV.coverage(g).loc[part.index, cols], EV.coverage(part)[cols])
