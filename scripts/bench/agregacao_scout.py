"""TIL-013: benchmark reproduzível da agregação do Scout (dados sintéticos, 120 mil atuações). Uso:
    python scripts/bench/agregacao_scout.py [saida.pkl]   # imprime tempo, pico de memória e avisos de fragmentação"""
import sys, time, warnings, pickle, tracemalloc
import numpy as np, pandas as pd
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[2]))
from src.scout.evaluation import METRICS, aggregate
rng = np.random.default_rng(7)
N, P = 120_000, 12_000
rows = {m: np.where(rng.random(N) < .7, rng.poisson(2, N).astype(float), np.nan) for m in METRICS}
pl = rng.integers(0, P, N)
g = pd.DataFrame(rows)
g["core"] = ["p%d" % i for i in pl]; g["comp"] = ["L%d" % (i % 30) for i in pl]; g["season"] = "2026"
g["team_name"] = ["T%d" % (i % 600) for i in pl]; g["player_name"] = g["core"]
g["match_id"] = rng.integers(0, 18_000, N); g["minutes"] = rng.integers(1, 91, N).astype(float)
g["rating"] = np.where(rng.random(N) < .8, rng.normal(6.8, .6, N), np.nan); g["team_poss"] = rng.uniform(30, 70, N)
g["starter"] = (rng.random(N) < .6).astype(float); g["day"] = pd.to_datetime("2026-01-01") + pd.to_timedelta(rng.integers(0, 330, N), "D")
g["day"] = g["day"].dt.strftime("%Y-%m-%d"); g["role"] = rng.choice(["ST", "CB", "CM", "GK", "LB"], N)
g["opponent"] = "X"; g["home_team_name"] = g["team_name"]; g["away_team_name"] = "X"; g["home_score"] = 1; g["away_score"] = 0
g["src"] = rng.choice(["fotmob", "espn"], N); g["home"] = rng.random(N) < .5; g["result"] = "V"
with warnings.catch_warnings(record=True) as w:
    warnings.simplefilter("always")
    tracemalloc.start(); t = time.perf_counter()
    out = aggregate(g, strength={})
    dt = time.perf_counter() - t; peak = tracemalloc.get_traced_memory()[1] / 1e6
perf = [x for x in w if "fragmented" in str(x.message)]
print(f"linhas {len(out)} · {dt:.2f} s · pico {peak:.0f} MB · avisos de fragmentação {len(perf)}")
if len(sys.argv) > 1:
    pickle.dump(out, open(sys.argv[1], "wb"))
