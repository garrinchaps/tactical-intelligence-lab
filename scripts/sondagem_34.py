"""TEMPORÁRIO (não entra no PR): quantas linhas cada etapa da montagem do Scout junta e que exceções ela engole, no código de `app_ref`.
Só contagens, tipo do erro e linha do código; valores das mensagens são mascarados."""
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
CHILD = r'''
import sys, warnings, logging, os, json
sys.path.insert(0, "."); print("base de jogos definida:", bool(os.getenv("TACTICAL_DB_PATH")))
warnings.simplefilter("ignore"); logging.disable(logging.WARNING)
import pandas as pd
from collections import Counter
from src.data_hub.db import DataHubDB
from src.scout import engine as E, snapshot as S
db = DataHubDB(); u = S.build_universe(db)["universe"]
print("## Liga perdida")
txt = lambda c: u[c].map(E._safe_str) if c in u else pd.Series("", index=u.index)
u = u.assign(_cl=txt("clube"), _li=txt("clube_liga"), _cp=txt("competicao_principal"), _ct=txt("competicao_principal_time"))
m = pd.to_numeric(u["minutos_12m"], errors="coerce").fillna(0)
print("linhas", len(u), "· com 450+ min", int((m >= 450).sum()), "· destas sem liga", int(((m >= 450) & u["_li"].eq("")).sum()), "· sem liga e com competição nos Rankings", int(((m >= 450) & u["_li"].eq("") & u["_cp"].ne("")).sum()))
x = u[(m >= 450) & u["_li"].eq("") & u["_cl"].ne("")]
g = x.groupby("_cl").agg(n=("nome", "size"), comp=("_cp", lambda s: Counter(s).most_common(2)), time=("_ct", lambda s: Counter(s).most_common(2))).sort_values("n", ascending=False, kind="stable")
print("clubes sem liga, por atletas com 450+ min:"); print(g.head(40).to_string())
core = {c: E.team_core(c) for c in set(u["_cl"]) | set(u["_ct"]) if c}
like = E._for_the_club(u, "competicao_principal_time")
y = u[~like & (m >= 450)].groupby(["_cl", "_ct"]).size().sort_values(ascending=False)
print("nomes diferentes (clube no Scout, time nos Rankings), 5 ou mais atletas:", int((y >= 5).sum())); print(y[y >= 4].head(60).to_string())
cur = E.current_season_leagues(u)
def last(raw):
    try: r = json.loads(raw)
    except Exception: return []
    return Counter((d.get("team_name"), d.get("competition_name")) for d in r if isinstance(d, dict)).most_common(4)
for w in ("Atlético-GO", "Athletic Club MG", "Athletic", "Millwall"):
    r = u[u["_cl"].eq(w)]
    print("---", w, "· linhas", len(r), "· ligas", Counter(r["_li"]).most_common(4), "· temporada atual:", cur.get(E.team_core(w)), "· jogados:", E._LAST_PLAYED.get(E.team_core(w)))
    for q in r.sort_values("minutos_12m", ascending=False, kind="stable").head(3).itertuples():
        print("   ", q.nome, "|", q._li if hasattr(q, "_li") else "", "| últimos:", last(getattr(q, "ultimos_jogos", None)))
with db.connect() as c:
    t = pd.read_sql_query("SELECT data_source f, home_team_name t, competition_name comp, COUNT(*) n, MAX(match_date) u FROM matches WHERE match_date >= '2026-01-01' AND (home_team_name LIKE '%Goianiense%' OR home_team_name LIKE 'Atl%tico%GO%' OR home_team_name LIKE 'Athletic%' OR home_team_name LIKE 'Millwall%') GROUP BY 1, 2, 3 ORDER BY 2, 1", c)
print(t.to_string(index=False))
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
