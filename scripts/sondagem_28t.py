"""Rodada 28t — sonda a base REAL do site (GitHub Actions) para TIL-001/002/010/023 da Mesa.

    cd app && python ../tool/scripts/sondagem_28t.py

Só imprime contagens, nomes de times/competições, fontes e métricas AGREGADAS do backtest — nenhum dado em volume.
  A. TIL-001  Cruzeiro × Brasileirão 2026: partidas por fonte, placar ausente, datas, duplicatas, jogos por time.
  B. TIL-002  Cruzeiro: total de jogos por fonte e por temporada (o "1.009 jogos em 10 fontes").
  C. TIL-023  posse média de Barcelona/Real Sociedad por janela (5/10/40 jogos) e por competição.
  D. TIL-010  backtest temporal fora da amostra das probabilidades do pré-jogo (força só com jogos ANTERIORES).
"""
from __future__ import annotations

import logging
import math
import os
import sys
import time

sys.path.insert(0, os.getcwd())

import numpy as np
import pandas as pd


def q(conn, sql, params=()):
    try:
        return [tuple(r) for r in conn.execute(sql, params).fetchall()]
    except Exception as exc:                          # noqa: BLE001
        return [("ERRO", type(exc).__name__, str(exc)[:120])]


def show(title, rows, limit=60):
    print(f"\n### {title}")
    for r in rows[:limit]:
        print("  ", r)
    if len(rows) > limit:
        print(f"   … +{len(rows) - limit}")


TOP = {"Premier League": "%Premier League%", "LaLiga": "La Liga", "Serie A (ITA)": "Serie A",
       "Bundesliga": "Bundesliga", "Ligue 1": "Ligue 1", "Brasileirão": "%Brasileir%"}


def backtest(db, n_per_league: int = 450, seed: int = 7) -> None:
    from src.analytics import score_probs as SP

    rng = np.random.default_rng(seed)
    rows = []
    t0 = time.time()
    with db.connect() as c:
        for lab, pat in TOP.items():
            op = "LIKE" if "%" in pat else "="
            cand = q(c, f"SELECT match_id, match_date, home_team_name, away_team_name, home_score, away_score, "
                        f"competition_name FROM matches WHERE competition_name {op} ? AND match_date BETWEEN "
                        f"'2025-08-01' AND '2026-12-10' AND home_score IS NOT NULL AND away_score IS NOT NULL", (pat,))
            cand = [r for r in cand if r and r[0] != "ERRO"]
            # uma linha por jogo (mesma data + mesmos times de duas fontes)
            seen, uniq = set(), []
            for r in cand:
                k = (str(r[1])[:10], r[2], r[3])
                if k not in seen:
                    seen.add(k)
                    uniq.append(r)
            pick = [uniq[i] for i in rng.permutation(len(uniq))[:n_per_league]]
            print(f"  {lab}: {len(uniq)} jogos encerrados na janela · amostra {len(pick)}", flush=True)
            for mid, d, h, a, hs, as_, comp in pick:
                hS = SP.team_strength(db, [h], n=40, before=str(d)[:10])
                aS = SP.team_strength(db, [a], n=40, before=str(d)[:10])
                if not hS.get("jogos") or not aS.get("jogos"):
                    continue
                lam = SP.expected_goals(hS, aS)
                rows.append({"liga": lab, "lh": lam["mandante"], "la": lam["visitante"], "hs": int(hs), "as": int(as_),
                             "nh": hS.get("jogos_efetivos"), "na": aS.get("jogos_efetivos"),
                             "xg_h": hS.get("com_xg", 0), "xg_a": aS.get("com_xg", 0)})
    print(f"  backtest: {len(rows)} jogos com força dos dois times em {time.time() - t0:.0f} s", flush=True)
    if not rows:
        return
    df = pd.DataFrame(rows)
    res = np.where(df["hs"] > df["as"], 0, np.where(df["hs"] == df["as"], 1, 2))
    base = 1.35

    def evaluate(k: float, rho: float = SP.RHO, adv: float = 1.0) -> dict:
        P, over = [], []
        for lh, la in zip(df["lh"], df["la"]):
            lh2, la2 = base * (lh / base) ** k * adv, base * (la / base) ** k / adv
            m = SP.score_matrix(lh2, la2, rho=rho)
            o = SP.outcome(m)
            P.append([o["mandante"], o["empate"], o["visitante"]])
            tot = np.add.outer(np.arange(m.shape[0]), np.arange(m.shape[1]))
            over.append(float(m[tot >= 3].sum()))
        P = np.clip(np.array(P), 1e-9, 1)
        Y = np.eye(3)[res]
        brier = float(((P - Y) ** 2).sum(axis=1).mean())
        ll = float(-np.log(P[np.arange(len(P)), res]).mean())
        o_y = ((df["hs"] + df["as"]) >= 3).to_numpy()
        ob = float(((np.array(over) - o_y) ** 2).mean())
        ext = P.max(axis=1) >= .7
        return {"k": k, "brier_1x2": round(brier, 4), "logloss_1x2": round(ll, 4), "brier_over25": round(ob, 4),
                "prev_max>=70%": int(ext.sum()),
                "media_prevista_quando>=70%": (round(float(P[ext].max(axis=1).mean()), 3) if ext.any() else None),
                "acerto_quando>=70%": (round(float((P[ext].argmax(axis=1) == res[ext]).mean()), 3) if ext.any() else None),
                "P": P, "over": np.array(over)}

    freq = np.bincount(res, minlength=3) / len(res)
    Y = np.eye(3)[res]
    print(f"\n### D. TIL-010 — backtest fora da amostra ({len(df)} jogos; força só com jogos anteriores à data)")
    print(f"  resultado real: mandante {freq[0]:.1%} · empate {freq[1]:.1%} · visitante {freq[2]:.1%}")
    print(f"  gols reais por jogo {(df['hs'] + df['as']).mean():.2f} · previstos (modelo atual) {(df['lh'] + df['la']).mean():.2f}")
    print(f"  over 2,5 real {((df['hs'] + df['as']) >= 3).mean():.1%}")
    print(f"  base ingênua (sempre as frequências acima): brier {float(((freq - Y) ** 2).sum(axis=1).mean()):.4f} · "
          f"logloss {float(-np.log(freq[res]).mean()):.4f}")
    cur = None
    for k in (1.0, .85, .7, .55):
        r = evaluate(k)
        cur = cur or r
        print("  " + " · ".join(f"{kk} {v}" for kk, v in r.items() if kk not in ("P", "over")))
    # calibração do modelo atual (k = 1): mandante em faixas
    P = cur["P"]
    bins = pd.cut(P[:, 0], [0, .2, .35, .5, .65, .8, 1.0])
    cal = pd.DataFrame({"faixa": bins, "prev": P[:, 0], "real": (res == 0).astype(float)}).groupby("faixa", observed=True) \
        .agg(jogos=("prev", "size"), previsto=("prev", "mean"), real=("real", "mean"))
    print("\n  calibração (vitória do mandante, modelo atual):")
    print(cal.round(3).to_string())
    ob = pd.cut(cur["over"], [0, .4, .5, .6, .7, .8, 1.0])
    o_y = ((df["hs"] + df["as"]) >= 3).astype(float).to_numpy()
    calo = pd.DataFrame({"faixa": ob, "prev": cur["over"], "real": o_y}).groupby("faixa", observed=True) \
        .agg(jogos=("prev", "size"), previsto=("prev", "mean"), real=("real", "mean"))
    print("\n  calibração (mais de 2,5 gols, modelo atual):")
    print(calo.round(3).to_string())
    by = df.assign(prev=df["lh"] + df["la"], real=df["hs"] + df["as"]).groupby("liga")[["prev", "real"]].mean().round(2)
    print("\n  gols por jogo por liga (previsto × real):")
    print(by.to_string())


def main() -> int:
    logging.disable(logging.WARNING)
    from src.tools import baixar_nucleo as B

    B.ensure_site()
    from src.data_hub.db import DataHubDB

    db = DataHubDB()
    with db.connect() as c:
        show("A1. Cruzeiro — jogos de 2026 por competição/temporada/fonte/nível (todas as grafias com 'Cruzeiro')",
             q(c, "SELECT competition_name, season_name, data_source, data_level, count(*), sum(home_score IS NULL), "
                  "min(match_date), max(match_date) FROM matches WHERE (home_team_name LIKE '%Cruzeiro%' OR "
                  "away_team_name LIKE '%Cruzeiro%') AND match_date >= '2026-01-01' GROUP BY 1,2,3,4 ORDER BY 5 DESC"))
        show("A2. Brasileirão 2026 (todas as grafias): jogos distintos por data+times, com/sem placar",
             q(c, "SELECT competition_name, season_name, count(*), count(DISTINCT substr(match_date,1,10)||home_team_name||"
                  "away_team_name), sum(home_score IS NULL), min(match_date), max(match_date) FROM matches WHERE "
                  "(competition_name LIKE '%Brasileir%' OR competition_name LIKE '%Brazil%Serie A%' OR competition_name "
                  "LIKE 'Serie A' AND season_name LIKE '2026%') AND match_date >= '2026-01-01' GROUP BY 1,2 ORDER BY 3 DESC"))
        show("A3. Brasileirão Série A 2026 — jogos ENCERRADOS por time (mandante+visitante, 1 por data+times)",
             q(c, "WITH u AS (SELECT DISTINCT substr(match_date,1,10) d, home_team_name h, away_team_name a FROM matches "
                  "WHERE competition_name IN ('Brasileirão Série A','Brazilian Serie A','Brazil Serie A','Campeonato "
                  "Brasileiro Série A') AND match_date >= '2026-01-01' AND home_score IS NOT NULL) "
                  "SELECT t, count(*) FROM (SELECT h t FROM u UNION ALL SELECT a FROM u) GROUP BY t ORDER BY 2 DESC"))
        show("A4. Brasileirão Série A 2026 — jogos SEM placar ou no futuro (adiados/marcados)",
             q(c, "SELECT match_date, home_team_name, away_team_name, data_source FROM matches WHERE competition_name IN "
                  "('Brasileirão Série A','Brazilian Serie A','Brazil Serie A','Campeonato Brasileiro Série A') AND "
                  "match_date >= '2026-01-01' AND home_score IS NULL ORDER BY match_date"))
        show("A5. nomes de competição com 'Brasil'/'Brazil' em 2026 (para achar a grafia certa)",
             q(c, "SELECT competition_name, count(*) FROM matches WHERE match_date >= '2026-01-01' AND (competition_name "
                  "LIKE '%Brasil%' OR competition_name LIKE '%Brazil%') GROUP BY 1 ORDER BY 2 DESC"))
        show("B1. TIL-002 Cruzeiro — total de jogos por fonte (todas as temporadas)",
             q(c, "SELECT data_source, count(*), min(match_date), max(match_date) FROM matches WHERE home_team_name LIKE "
                  "'%Cruzeiro%' OR away_team_name LIKE '%Cruzeiro%' GROUP BY 1 ORDER BY 2 DESC"))
        show("B2. TIL-002 Cruzeiro — jogos por ano (todas as fontes / distintos por data+times)",
             q(c, "SELECT substr(match_date,1,4), count(*), count(DISTINCT substr(match_date,1,10)||home_team_name||"
                  "away_team_name) FROM matches WHERE home_team_name LIKE '%Cruzeiro%' OR away_team_name LIKE "
                  "'%Cruzeiro%' GROUP BY 1 ORDER BY 1 DESC", ()), 40)
        show("B3. nomes de time com 'Cruzeiro'", q(c, "SELECT DISTINCT home_team_name FROM matches WHERE home_team_name "
                                                     "LIKE '%Cruzeiro%'"))
        for team in ("Barcelona", "Real Sociedad"):
            rows = q(c, "SELECT m.match_date, m.competition_name, m.home_team_name = ? AS casa, s.value FROM matches m "
                        "JOIN match_team_stats s ON s.match_id = m.match_id AND s.team_name = ? AND s.stat_key = "
                        "'possession_pct' WHERE (m.home_team_name = ? OR m.away_team_name = ?) AND m.match_date >= "
                        "'2025-07-01' ORDER BY m.match_date DESC", (team, team, team, team))
            rows = [r for r in rows if r and r[0] != "ERRO"]
            vals = [float(r[3]) for r in rows if r[3] is not None]
            if vals:
                def avg(n):
                    v = vals[:n]
                    return round(sum(v) / len(v), 1) if v else None
                comps = {}
                for r in rows:
                    comps.setdefault(r[1], []).append(float(r[3]))
                show(f"C. TIL-023 posse média de {team}",
                     [("últimos 5", avg(5)), ("últimos 10", avg(10)), ("últimos 40", avg(40)), ("todos desde 07/2025", avg(10 ** 6), len(vals))]
                     + [(k, round(sum(v) / len(v), 1), len(v)) for k, v in comps.items()])
    standings_probe()
    backtest(db)
    return 0


def standings_probe() -> None:
    """TIL-001: a MESMA conta da tela da competição (Brasileirão Série A 2026)."""
    import warnings

    warnings.filterwarnings("ignore")
    from src.data_hub.comp_names import harmonize_seasons, same_competition
    from src.ui.context import cached_catalog
    from src.ui.pages.competition import league_dedupe, standings
    from src.ui.pages.search_all import one_per_game

    cat = cached_catalog(include_score_only=True)
    names = same_competition(cat["competition_name"].dropna().unique(), "Brasileirão Série A")
    allm = cat[cat["competition_name"].isin(names)].copy()
    allm["season_name"] = harmonize_seasons(allm)
    sea = allm[allm["season_name"].astype(str) == "2026"]
    show("A6. nomes unificados como Brasileirão Série A", [(n,) for n in names])
    print(f"\n### A7. 2026: {len(sea)} linhas no catálogo · fontes {sea['data_source'].value_counts().to_dict()}")
    one = one_per_game(sea)
    ded = league_dedupe(one)
    print(f"  depois de one_per_game: {len(one)} jogos ('Jogos na temporada' da tela) · depois de league_dedupe: {len(ded)}")
    tab = standings(ded)
    show("A8. tabela calculada (time, J, P)", [(r.time, r.J, r.P) for r in tab.itertuples()], 40)
    cz = one[(one["home_team_name"].str.contains("Cruzeiro")) | (one["away_team_name"].str.contains("Cruzeiro"))]
    print(f"  Cruzeiro em one_per_game: {len(cz)} · por fonte {cz['data_source'].value_counts().to_dict()}")
    short = [r.time for r in tab.itertuples() if r.J < 38]
    for t in short[:4]:
        tt = ded[(ded["home_team_name"] == t) | (ded["away_team_name"] == t)]
        print(f"  {t}: {len(tt)} jogos na tabela · nomes dos adversários com 1 jogo só: "
              f"{sorted(set(tt['home_team_name']) | set(tt['away_team_name']))[:30]}")


if __name__ == "__main__":
    raise SystemExit(main())
