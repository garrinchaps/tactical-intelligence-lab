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
from src.data_lake.ids import player_core
from src.scout import engine as E, evaluation as EV, snapshot as S
db = DataHubDB()
print("## Minutos sem nota")
EV.save(EV.build(db))
keep = {}
def spy(name):
    orig = getattr(E, name)
    def f(*a, **k):
        r = orig(*a, **k); keep[name] = (a, r); return r
    setattr(E, name, f)
for n in ("fill_homonyms_from_club", "add_quality_scores", "load_player_history", "match_market_to_history"):
    spy(n)
u = S.build_universe(db)["universe"]
b = keep["fill_homonyms_from_club"][1]
src = b["fonte_clube_observado"].astype(str).eq("jogos do próprio clube (homônimo separado pelo clube)")
k = b["_core"].astype(str) + "|" + b["clube"].map(E._safe_str).map(E.team_core)
own = set(k[pd.to_numeric(b["minutos_12m"], errors="coerce").gt(0) & ~src])
print("linhas que receberam minutos pelo clube:", int(src.sum()), "· com o clube e o nome de outra linha com minutos:", int((src & k.isin(own)).sum()))
cols = [c for c in ("nome", "clube", "idade", "papel", "minutos_12m", "transfermarkt_id", "fotmob_id") if c in b]
print(b.loc[src, cols].sort_values("nome").to_string(index=False))
q = keep["add_quality_scores"][0][0]
def measured(r):
    role = str(r["papel"]); sp = E.ROLE_METRICS.get(role, E.ROLE_METRICS.get(E._role_family(role), []))
    return sum(pd.notna(pd.to_numeric(r.get(m), errors="coerce")) for m, _, _ in sp)
m, r = pd.to_numeric(u["minutos_12m"], errors="coerce"), pd.to_numeric(u["qualidade"], errors="coerce")
no = u[(m > 0) & r.isna() & ~u["papel"].map(E._safe_str).isin(["", "nan", "None"])].copy()
no["metricas"] = [measured(x) for _, x in no.iterrows()]
faixa = lambda x: pd.cut(pd.to_numeric(x, errors="coerce"), [0, 90, 270, 450, 900, 99999], labels=["1-90", "91-270", "271-450", "451-900", "901+"])
print("com minutos:", int((m > 0).sum()), "· com minutos e função, sem nota:", len(no))
print(pd.crosstab(faixa(no["minutos_12m"]), no["metricas"].clip(upper=3)).to_string())
print("== 271+ minutos sem nota"); print(no[pd.to_numeric(no["minutos_12m"]) > 270][[c for c in ("nome", "clube", "clube_liga", "papel", "jogos_12m", "minutos_12m", "rating_12m", "metricas", "fonte_clube_observado", "pid") if c in no]].sort_values("minutos_12m", ascending=False).head(40).to_string(index=False))
comps = Counter()
for t in no["ultimos_jogos"]:
    try: g = json.loads(t) if isinstance(t, str) else (t or [])
    except Exception: g = []
    comps.update({str(x.get("competicao") or x.get("competition") or x.get("competition_name") or "?") for x in g})
print("competições de quem ficou sem nota:", comps.most_common(18))
with db.connect() as c:
    t = pd.read_sql_query("""SELECT m.competition_name comp, COUNT(*) n, AVG(p.stats_json LIKE '%"interceptions"%') inter, AVG(p.stats_json LIKE '%accurate_passes%' OR p.stats_json LIKE '%"passes%') passes,
        AVG(p.rating IS NOT NULL) nota, AVG(p.stats_json LIKE '%chances_created%') chances FROM match_player_stats p JOIN matches m ON m.match_id = p.match_id
        WHERE m.match_date >= '2025-12-25' AND COALESCE(p.minutes, 0) > 0 AND m.data_source = 'fotmob' GROUP BY 1 HAVING n > 200 ORDER BY inter LIMIT 25""", c)
print(t.round(2).to_string(index=False))
mk, h = keep["match_market_to_history"][0][0], keep["load_player_history"][1]
for name, club in (("riquelme", "vasco"), ("pedro rangel", "sport"), ("lucas lohan", "vitoria"), ("jose rodriguez", "necaxa"), ("emilio rodriguez", "necaxa"), ("miku fedor", "rayo")):
    w = name.split()[0]
    x = mk[mk["_core"].astype(str).str.contains(w, regex=False) & mk["clube"].map(lambda c: club in E.team_core(E._safe_str(c)) or club in str(c).lower())]
    print("---", name, "· cadastro"); print(x[[c for c in ("nome", "clube", "nascimento", "funcao", "ultima_temporada", "transfermarkt_id") if c in x]].head(8).to_string(index=False))
    y = h[h["core"].astype(str).str.contains(w, regex=False) & h["ultimo_time"].map(lambda c: club in E.team_core(E._safe_str(c)) or club in str(c).lower())]
    print("histórico"); print(y[[c for c in ("core", "ultimo_time", "posicao_observada", "minutos_12m", "nascimento_fm", "grafias") if c in y]].head(8).to_string(index=False))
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
