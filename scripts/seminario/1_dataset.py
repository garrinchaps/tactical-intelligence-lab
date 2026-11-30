"""Seminário IA (CEFET-MG 2026/2) — reprodução do experimento. Saídas em data/processed/seminario (não versionado)."""
import json, os, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data/processed/seminario"; OUT.mkdir(parents=True, exist_ok=True)
os.environ["TACTICAL_DB_PATH"] = str(OUT / "copa2022_tmp.db")   # banco temporário: não toca no banco do app
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)
import httpx, pandas as pd
from src.data_hub.db import DataHubDB
from src.data_hub.sources.statsbomb import StatsBombProvider
from src.machine_learning.danger_dataset import build_dataset
from src.evaluation import protocol as P

db = DataHubDB(); sb = StatsBombProvider(db)
ms = httpx.get("https://raw.githubusercontent.com/statsbomb/open-data/master/data/matches/43/106.json", timeout=60).json()
ids = sorted(int(m["match_id"]) for m in ms)
print(len(ids), "partidas", flush=True)
cache = OUT / "danger_full.csv.gz"
if cache.exists():
    data = pd.read_csv(cache)
else:
    t = time.time()
    data = build_dataset(ids, sb.load_events, sb.load_360, progress=lambda m: print(m, flush=True))
    data.to_csv(cache, index=False, compression="gzip")
    print("dataset", data.shape, round(time.time() - t), "s", flush=True)
print("dataset pronto:", cache)
