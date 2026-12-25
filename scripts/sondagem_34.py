"""TEMPORÁRIO (não entra no PR): quantas linhas cada etapa da montagem do Scout junta e que exceções ela engole, no código de `app_ref`.
Só contagens, tipo do erro e linha do código; valores das mensagens são mascarados."""
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
CHILD = r'''
import sys, warnings, logging, os
sys.path.insert(0, "."); print("base de jogos definida:", bool(os.getenv("TACTICAL_DB_PATH")))
warnings.simplefilter("ignore"); logging.disable(logging.WARNING)
import pandas as pd
from collections import Counter
from src.data_hub.db import DataHubDB
from src.data_hub import gender as G
from src.scout import engine as E, snapshot as S
db = DataHubDB(); got = {}
real = E.load_player_history
def spy(*a, **k):
    h = real(*a, **k)
    if len(h) > got.get("n", 0): got["n"], got["h"] = len(h), h
    return h
E.load_player_history = spy
if hasattr(S, "load_player_history"): S.load_player_history = spy
r = S.build_universe(db); u = r["universe"]; h = got.get("h", pd.DataFrame())
with db.connect() as c:
    comps = [x for (x,) in c.execute("SELECT DISTINCT competition_name FROM matches") if G.is_women_competition(x)]
    ph = ",".join("?" * len(comps))
    w = pd.read_sql_query(f"SELECT p.player_name n, p.team_name t, CAST(json_extract(p.stats_json, '$.fotmob_id') AS INTEGER) f, SUM(p.minutes) mi FROM matches m JOIN match_player_stats p ON p.match_id = m.match_id WHERE m.competition_name IN ({ph}) AND p.minutes > 0 GROUP BY 1, 2, 3", c, params=comps)
    ids = [int(i) for i in w["f"].dropna().unique()]
    men = set()
    c.execute("CREATE TEMP TABLE _w (m INTEGER PRIMARY KEY)"); c.executemany(f"INSERT OR IGNORE INTO _w SELECT match_id FROM matches WHERE competition_name = ?", [(x,) for x in comps])
fm = {f"fm{i}" for i in ids}
print("## Jogadoras no Scout masculino")
print("competições femininas na base:", len(comps), "· jogadoras com id:", len(ids), "· nomes:", w["n"].nunique())
hp = h["pid"].astype(str) if "pid" in h else pd.Series(dtype=str)
print("histórico: linhas", len(h), "· de jogadoras", int(hp.isin(fm).sum()))
up = u["pid"].astype(str); x = u[up.isin(fm)]
q = pd.to_numeric(x["qualidade"], errors="coerce")
print("mercado: linhas", len(u), "· de jogadoras", len(x), "· com nota", int(q.notna().sum()), "· nota mediana", q.median(), "· com cadastro (nome igual ao de um jogador)", int(x["transfermarkt_id"].notna().sum()) if "transfermarkt_id" in x else None)
print("clubes:", Counter(x["clube"].map(E._safe_str)).most_common(8))
cols = [k for k in ("nome", "clube", "papel", "qualidade", "minutos_12m") if k in x]
print(x.assign(q=q).sort_values("q", ascending=False, kind="stable")[cols].head(10).to_string(index=False))
'''


def main() -> int:
    sys.path[:0] = [str(HERE.parents[1]), str(HERE.parent)]
    import _base_real as BR

    i = BR.prepare("cheia")
    BR.check_app_base(i)
    print(BR.banner(i), flush=True)
    Path("_etapas.py").write_text(CHILD, encoding="utf-8")
    return subprocess.run([sys.executable, "_etapas.py"], env={**os.environ, "PYTHONPATH": "."}).returncode


if __name__ == "__main__":
    raise SystemExit(main())
