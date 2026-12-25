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
db = DataHubDB()
print("## Dois nomes no mesmo jogo")
with db.connect() as c:
    p = pd.read_sql_query("""SELECT m.data_source f, p.match_id mid, p.team_name t, p.player_name n, COALESCE(p.position, '') pos, p.minutes mi, m.match_date d, m.competition_name comp,
        EXISTS(SELECT 1 FROM match_lineups l WHERE l.match_id = p.match_id AND l.team_name = p.team_name AND l.player_name = p.player_name) na
        FROM match_player_stats p JOIN matches m ON m.match_id = p.match_id WHERE m.data_source IN ('espn', 'fotmob') AND m.match_date >= '2023-12-01'""", c)
    lu = pd.read_sql_query("SELECT l.match_id mid, l.team_name t, l.player_name n, l.is_starter st, l.shirt_number sh FROM match_lineups l JOIN matches m ON m.match_id = l.match_id WHERE m.data_source = 'espn' AND m.match_date >= '2023-12-01'", c)
    nl = lu.groupby(["mid", "t"]).agg(tit=("st", "sum"), tot=("n", "size"), camisa=("sh", lambda s: int((s.fillna("") != "").sum())))
    print("escalações ESPN:", len(nl), "· com 11 titulares:", int((nl["tit"] == 11).sum()), "· com número da camisa em todos:", int((nl["camisa"] == nl["tot"]).sum()))
    for f, q in p.groupby("f"):
        q = q[pd.to_numeric(q["mi"], errors="coerce").fillna(0) > 0]
        print(f, "atuações com minutos:", len(q), "· nome fora da escalação:", int((q["na"] == 0).sum()))
    q = p[(p["f"] == "espn") & (pd.to_numeric(p["mi"], errors="coerce").fillna(0) > 0)].join(nl, on=["mid", "t"])
    x = q[(q["na"] == 0) & (q["tit"] == 11)]
    print("ESPN, escalação completa e nome fora dela:", len(x), "atuações ·", x.groupby(["t", "n"]).ngroups, "nomes ·", x["mid"].nunique(), "jogos · posição vazia:", int((x["pos"] == "").sum()))
    tm = q.groupby(["mid", "t"])["mi"].sum(); print("times por jogo com mais de 11 jogos inteiros de minutos (>1.000, sem prorrogação <1.300):", int(((tm > 1000) & (tm < 1080)).sum()), "·", int(((tm >= 1080) & (tm < 1210)).sum()), "de", len(tm))
    g = x.groupby(["t", "n"]).agg(j=("mid", "nunique"), mi=("mi", "sum"), de=("d", "min"), ate=("d", "max")).sort_values("j", ascending=False, kind="stable")
    print(g.head(60).to_string())
    # quem da escalação tem os mesmos minutos e está sem os números detalhados
    ex = x.sort_values(["d", "mid"]).drop_duplicates(["t", "n"], keep="last").head(12)
    for r in ex.itertuples():
        w = pd.read_sql_query("SELECT player_name n, position pos, minutes mi, LENGTH(stats_json) tam, SUBSTR(stats_json, 1, 160) js FROM match_player_stats WHERE match_id = ? AND team_name = ? AND ABS(COALESCE(minutes, -9) - ?) <= 2", c, params=[int(r.mid), r.t, float(r.mi)])
        print("---", r.d, r.t, r.n, r.mi); print(w.to_string(index=False))
keep = {}
orig = E.fill_homonyms_from_club
def spy(d, u, *a, **k):
    r = orig(d, u, *a, **k); keep["a"], keep["b"] = u, r; return r
E.fill_homonyms_from_club = spy
u = S.build_universe(db)["universe"]
a, b = keep["a"], keep["b"]
src = b["fonte_clube_observado"].astype(str).eq("jogos do próprio clube (homônimo separado pelo clube)")
print("linhas que receberam minutos pelo clube:", int(src.sum()))
k = b["_core"].astype(str) + "|" + b["clube"].map(E._safe_str).map(E.team_core)
m = pd.to_numeric(a["minutos_12m"], errors="coerce").fillna(0)
own = set(k[(m > 0)]); dono = src & k.isin(own); dois = src & k.duplicated(keep=False) & ~k.isin(own)
print("o clube e o nome já são de outra linha com minutos:", int(dono.sum()), "· duas linhas sem minutos recebem os mesmos jogos:", int(dois.sum()))
cols = [c for c in ("nome", "clube", "idade", "nacionalidade", "papel", "minutos_12m", "historico_ambiguo", "transfermarkt_id", "fotmob_id") if c in b]
for t, s_ in (("já de outra linha", dono), ("duas recebem", dois), ("só dela", src & ~dono & ~dois)):
    kk = k[s_].drop_duplicates().head(12); print("==", t); print(b[k.isin(kk) & b["nome"].notna()].assign(k=k).sort_values(["k", "minutos_12m"], kind="stable")[cols].head(26).to_string(index=False))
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
