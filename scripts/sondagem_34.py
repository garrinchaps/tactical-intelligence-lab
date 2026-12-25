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
import numpy as np, pandas as pd
from collections import Counter
from src.data_hub.db import DataHubDB
from src.data_hub import same_match as SM, gender as G
from src.data_hub.comp_names import comp_key, _fold
from src.data_lake.ids import team_core
from src.scout import engine as E, snapshot as S, overall as O
db = DataHubDB(); got = {}
real = SM.groups
def spy(d):
    r = real(d)
    if "comp" in d and len(d) > got.get("n", 0): got["n"] = len(d); got["m"] = d.assign(game=r[0]).drop_duplicates("match_id")[["match_id", "game", "day", "home_score", "away_score", "comp", "season"]].copy()
    return r
SM.groups = spy
band = O.league_band
def spy2(u, comps, s, *a, **k):
    out = band(u, comps, s, *a, **k)
    if "band" not in got and len(u) > 5000:
        c = comps.copy(); c["_zR" if "_zR" in c else "R"] = np.nan
        got["band"] = (u, out, band(u, c, s, *a, **k), comps)
    return out
O.league_band = spy2
u, cov = None, None
r = S.build_universe(db); u = r["universe"]
SM.groups = real; O.league_band = band
print("## Partidas e competições no histórico do Scout (5 anos, masculino, sem base)")
m = got["m"].reset_index(drop=True)
with db.connect() as c:
    c.execute("CREATE TEMP TABLE _i (id INTEGER PRIMARY KEY)"); c.executemany("INSERT INTO _i VALUES (?)", [(int(i),) for i in m["match_id"]])
    t = pd.read_sql_query("SELECT match_id, home_team_name h, away_team_name a, COALESCE(data_source,'') src FROM matches WHERE match_id IN (SELECT id FROM _i)", c)
m = m.merge(t, on="match_id", how="left"); m["hc"], m["ac"] = m["h"].map(team_core), m["a"].map(team_core); m["ck"] = m["comp"].map(comp_key)
n = m.groupby("game")["match_id"].transform("size")
print("registros:", len(m), m["src"].value_counts().to_dict(), "| partidas reais:", m["game"].nunique(), "| em 2+ registros:", m.loc[n > 1, "game"].nunique(), "| registros por partida:", m.groupby("game").size().value_counts().to_dict())
g = m[n > 1].sort_values(["game", "match_id"]); k = g.groupby("game")
print("fontes das repetidas:", dict(Counter(k["src"].agg(lambda v: "+".join(sorted(v))))))
sc = g.assign(s=[tuple(sorted((x, y))) if pd.notna(x) and pd.notna(y) else None for x, y in zip(g["home_score"], g["away_score"])])
dif = sc.dropna(subset=["s"]).groupby("game")["s"].nunique()
both = lambda q: len(set(q["hc"]) | set(q["ac"]))
teams = k.apply(both); names2 = k.apply(lambda q: len({frozenset(x) for x in zip(q["hc"], q["ac"])}))
print("ligadas com placar diferente:", int((dif > 1).sum()), "· com data a um dia:", int(k["day"].nunique().gt(1).sum()), "· com clube escrito de outro jeito:", int((names2 > 1).sum()),
      "· com os QUATRO nomes diferentes:", int((teams >= 4).sum()), "· com competição de nome canônico diferente:", int(k["ck"].nunique().gt(1).sum()))
show = lambda ids, k=12: print("\n".join(" | ".join(f"{x.day} {x.h} {x.home_score}x{x.away_score} {x.a} [{x.comp}; {x.src}]" for x in g[g["game"] == i].itertuples()) for i in list(ids)[:k]))
print("placar diferente:"); show(dif[dif > 1].index); print("quatro nomes diferentes:"); show(teams[teams >= 4].index)
ck = k["ck"].agg(lambda v: " × ".join(sorted(set(v)))); print("competições diferentes ligadas:", Counter(ck[ck.str.contains(" × ")]).most_common(25))
x = m.merge(m, on=["day", "hc", "ac"]); x = x[(x["match_id_x"] < x["match_id_y"]) & (x["game_x"] != x["game_y"])]
same = x["home_score_x"].eq(x["home_score_y"]) & x["away_score_x"].eq(x["away_score_y"])
print("\nmesmo dia e mesmos clubes, NÃO ligadas:", len(x), "· com placar igual:", int(same.sum()), "· mesma competição:", int(x["ck_x"].eq(x["ck_y"]).sum()))
print("\n".join(f"{a} {b} {c}x{d} {e} [{f}; {i}] / {j}x{l} [{o}; {p}]" for a, b, c, d, e, f, i, j, l, o, p in x[["day", "h_x", "home_score_x", "away_score_x", "a_x", "comp_x", "src_x", "home_score_y", "away_score_y", "comp_y", "src_y"]].head(20).itertuples(index=False)))
l = pd.concat([m[["game", "day", "hc", "h", "comp", "src"]].rename(columns={"hc": "t", "h": "nm"}), m[["game", "day", "ac", "a", "comp", "src"]].rename(columns={"ac": "t", "a": "nm"})]).drop_duplicates(["game", "t"])
two = l[l.duplicated(["day", "t"], keep=False) & l["t"].ne("")]
print("mesmo time em duas partidas reais no mesmo dia:", two.drop_duplicates(["day", "t"]).shape[0], "· por fontes:", Counter(two.groupby(["day", "t"])["src"].agg(lambda v: "+".join(sorted(v)))).most_common(6))
print("exemplos:", "; ".join(f"{d} {t}: {' / '.join(q['nm'] + ' [' + q['comp'].astype(str) + ']')}" for (d, t), q in list(two.groupby(["day", "t"]))[:25]))
W = r"wom[ae]n|femin|fémin|frauen|femen|nwsl|\bwsl\b|liga f\b|damallsv|toppserien|vrouwen|kvinde|kobiet|ladies|\(w\)"
cc = m.groupby("comp").size(); f = {c: _fold(c) for c in cc.index.astype(str)}
import re
print("competições no histórico:", len(cc), "· com palavra de futebol feminino:", {c: int(cc[c]) for c in cc.index if re.search(W, str(c), re.I) or re.search(W, f[str(c)])}, "· de base:", {c: int(cc[c]) for c in cc.index if G.is_youth_competition(c) or re.search(r"\bu ?-?\d\d\b|sub ?-?\d\d|primavera|juvenil|reserve", str(c), re.I)})
fam = pd.Series(list(f)).groupby(pd.Series([comp_key(c) for c in f])).agg(list); print("nomes unificados:", int((fam.map(len) > 1).sum()), "famílias")
print("\n## Degrau do valor de mercado no piso da liga")
a, o, w, comps = got["band"]; q0, q1, q2 = (pd.to_numeric(d["qualidade"], errors="coerce") for d in (a, o, w))
known = comps["_zR"].notna() if "_zR" in comps else comps["R"].notna()
if "_R_estimada" in comps: known &= ~comps["_R_estimada"].fillna(False).astype(bool)
mi = pd.to_numeric(a["minutos_12m"], errors="coerce").fillna(0)
d = (q2 - q1)[known]; up, down = d[d > 0], d[d < 0]
print("com nota:", int(q1.notna().sum()), "· valor conhecido:", int((known & q1.notna()).sum()), "· piso usado hoje (sem valor):", int((q1 > q0).sum()), "· teto usado hoje (sem valor, pouco jogo):", int((q1 < q0).sum()))
print("com valor conhecido, se a regra os alcançasse: subiriam", len(up), "mediana", up.median(), "p90", up.quantile(.9), "· 5+:", int((up >= 5).sum()), "· 10+:", int((up >= 10).sum()), "· desceriam", len(down), "mediana", down.median())
L = a["clube_liga"].map(E._safe_str); print("ligas onde mais subiriam 5+:", Counter(L[up[up >= 5].index]).most_common(12))
nv = ~known & q1.notna() & mi.ge(900); kv = known & q1.notna() & mi.ge(900)
print("titulares (900+ min): sem valor", int(nv.sum()), "nota mediana", q1[nv].median(), "· com valor", int(kv.sum()), "nota mediana", q1[kv].median())
print("\n## Contrato e empréstimo"); ln = E.active_loans(db); print("empréstimos em andamento publicados:", len(ln))
ob = u["contrato_obs"].map(E._safe_str) if "contrato_obs" in u else pd.Series(dtype=str)
print("linhas:", len(u), "· com fim de contrato:", int(u["fim_contrato"].notna().sum()) if "fim_contrato" in u else None, "·", dict(Counter(ob.map(lambda v: "emprestado: contrato com o dono" if v.startswith("emprestado") else "mudou de clube: data antiga separada" if v.startswith("a data") else "venceu e seguiu jogando: data antiga separada" if v else "—"))))
print("montagem:", r.get("montagem") or (r.get("meta") or {}).get("montagem"))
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
