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
from src.data_hub.db import DataHubDB
from src.data_hub import same_match as SM
from src.scout import engine as E
db = DataHubDB(); got = {}
real = SM.groups
def spy(d):
    out = real(d)
    if len(d) > got.get("n", 0): got.update(n=len(d), d=d.assign(game=out[0]))
    return out
SM.groups = spy
E.load_player_history(db, days=1825)
d = got.get("d", pd.DataFrame())
with db.connect() as c:
    m = pd.read_sql_query("SELECT match_id, match_date, data_source, competition_name, home_team_name h, away_team_name a, home_score hs, away_score s FROM matches", c)
    print("## Partidas não ligadas e com três registros")
    want = m[(m["h"].str.contains("Brusque", na=False) & m["a"].str.contains("Athletico", na=False) & m["match_date"].astype(str).str.startswith("2025-05"))
             | (m["a"].str.contains("Brusque", na=False) & m["h"].str.contains("Athletico", na=False) & m["match_date"].astype(str).str.startswith("2025-05"))
             | (m["h"].str.contains("Breidablik|Breiðablik", na=False) & m["a"].str.contains("Shamrock", na=False) & m["match_date"].astype(str).str.startswith("2025-12"))]
    print(want.to_string(index=False))
    for r in want.itertuples():
        for t in ("match_player_stats", "match_lineups"):
            q = pd.read_sql_query(f"SELECT team_name, COUNT(*) n, MIN(player_name) primeiro{', SUM(minutes > 0) com_min' if t == 'match_player_stats' else ''} FROM {t} WHERE match_id = ? GROUP BY 1", c, params=(int(r.match_id),))
            print(r.data_source, r.match_id, t, q.to_dict("records"))
if len(d):
    k = d[d["match_id"].isin(want["match_id"])]
    for (t, mid), g in k.groupby(["team", "match_id"]):
        print(mid, t, len(g), sorted(g["core"])[:16])
    info = m.set_index("match_id")
    n = d.drop_duplicates("match_id").groupby("game")["match_id"].agg(list)
    three = n[n.map(len) > 2]
    print("grupos com 3+ registros:", len(three))
    for ids in three:
        print("---"); print(info.loc[ids].to_string())
    red = SM.links(d, refused=3); red = red[red["regra"] < 0]
    ids = sorted(d["match_id"].unique()); sc = info
    keep = []
    for r in red.itertuples():
        a, b = sc.loc[ids[r.mi]], sc.loc[ids[r.mj]]
        if a["data_source"] != b["data_source"] and str(a["match_date"])[:10] == str(b["match_date"])[:10]: keep.append((r.n, ids[r.mi], ids[r.mj]))
    print("pares do mesmo dia em fontes diferentes recusados com 3+ atletas em comum:", len(keep))
    for n_, a, b in sorted(keep, reverse=True)[:15]:
        A, B = sc.loc[a], sc.loc[b]
        print(n_, "|", A["match_date"][:10], A["competition_name"], A["h"], A["hs"], "x", A["s"], A["a"], "||", B["competition_name"], B["h"], B["hs"], "x", B["s"], B["a"])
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
